"""从配柜入口核实选型、库存、整柜展开图和接线表来自同一组实物接点。"""
from unittest import TestCase
from io import BytesIO

from openpyxl import load_workbook

from configurator import configure
from hardware import inventory,candidates
from production import _Index,_bom,_wiring

REQUEST='单相 220 V，6 路输入、4 路输出，每路输出 80 mA，启停按钮，2 盏指示灯'
S7='6ES7214-1AG40-0XB0'


class AutoPanelTest(TestCase):
    def check_routes(self,result):
        p=result['p']
        view=result['analysis']['overview']
        items={i['id']:i for i in view['items'] if i['mode']!='face'}
        positions={}
        for d in p['devices']:
            item=items[d['id']]
            for pin in d['pins']:
                positions[pin['id']]=(item['x']+pin['x'],item['y']+pin['y'])
        self.assertEqual(len(p['bridges']),len(view['bridges']))
        used=set()
        for w in p['wires']:
            path=view['routes'][w['id']]
            for side,point in [('from',path[0]),('to',path[-1])]:
                pin=w[side]
                self.assertNotIn(pin,used)
                used.add(pin)
                x,y=positions[pin]
                self.assertAlmostEqual(x,point['x'],places=3)
                self.assertAlmostEqual(y,point['y'],places=3)
        return used

    def test_stock_changes_topology(self):
        r=configure(REQUEST,'西门子 '+S7+' 1台\nNDR-120-24 ×1\n3044076 12\nDR-15-24 1\n0801733 1\nNDR-120-24B')
        used=self.check_routes(r)
        p=r['p']
        devices={d['tag']:d for d in p['devices']}
        self.assertEqual(devices['A1']['order'],S7)
        self.assertTrue(all(pin['id'] in used for pin in devices['G1']['pins']))
        rows={row['order']:row for row in r['procurement']['rows']}
        self.assertEqual((rows['3044076']['demand'],rows['3044076']['shortage']),(48,36))
        self.assertEqual(rows['NDR-120-24B']['status'],'待匹配')
        self.assertEqual(rows['DR-15-24']['status'],'不适用')
        self.assertEqual(rows['0801733']['shortage'],0)
        self.assertIn('R3',rows['0801733']['note'])
        opta=configure(REQUEST,'AFX00003 1\nAFX00005 1')
        self.check_routes(opta)
        self.assertEqual([d['order'] for d in opta['p']['devices'] if d['tag'] in ('A1','A2')],['AFX00003','AFX00005'])
        self.assertNotEqual(p['panel'],opta['p']['panel'])
        self.assertNotEqual(len(p['wires']),len(opta['p']['wires']))

    def test_point_counts_and_space(self):
        r=configure('24 V 32 路输入 8 路干接点输出','AFX00001\nAFX00005')
        self.check_routes(r)
        self.assertEqual(len([d for d in r['p']['devices'] if d['tag'].startswith('XI.')]),64)
        r=configure('12DI 8DO，安装板450x600','AFX00003')
        self.assertEqual(r['criteria']['cpu'],S7)
        self.assertIn('空间',r['verdicts'][0]['reason'])
        for req in ['Opta 回读 DI 30，DO 8','Opta 回读，AFX00005','音圈，增加 4 路输入',
                    '220V 配电 6 路，每路输出 100 mA，指定 DR-15-24']:
            with self.subTest(req=req),self.assertRaises(ValueError):configure(req)

    def test_distribution_and_export(self):
        r=configure('24V 直流分配 6 路，每路输出 100 mA','3044076 6')
        self.check_routes(r)
        p=r['p']
        self.assertFalse(r['criteria']['cpu'])
        self.assertEqual(sum(t['role']=='现场接口' for d in p['devices'] for t in d['pins']),12)
        p['wires'][0]['outerDiameter']=2.3
        idx=_Index(p,r['analysis'])
        for make in (_wiring,_bom):
            buf=BytesIO()
            make(idx).save(buf)
            book=load_workbook(buf,read_only=True)
            if make==_wiring:
                rows=list(book['接线表'].values)
                self.assertEqual(len(rows)-2,len(p['wires']))
                self.assertEqual(rows[2][rows[1].index('绝缘外径(mm)')],2.3)
                self.assertEqual([a[-1] for a in rows[2:]],[w['id'] for w in p['wires']])
            else:
                self.assertTrue({'采购缺口','厂家资料','硬件适用性'}<=set(book.sheetnames))

    def test_exact_model(self):
        self.assertEqual(inventory('明纬 HDR-60-24 2台')[0][0]['code'],'HDR-60-24')
        self.assertFalse(inventory('NDR-120-24B 1')[1])
        self.assertFalse(any(x['exact'] for x in candidates('NDR-120-24B')))
        self.assertTrue(any(x['code']==S7 and x['exact'] for x in candidates('6ES7 214-1AG40-0XB0')))
