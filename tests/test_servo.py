"""使用已入库的本机档案离线校验整柜，空数据目录不请求网络。"""
from collections import Counter
from pathlib import Path
from unittest import TestCase, SkipTest

from configurator import configure
import hardware
from oem_store import Registry
import servo_panel


class ServoTest(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.db=Registry(Path(__file__).resolve().parents[1]/'workspace')
        cls.data=servo_panel.recipe()
        with cls.db.bind():
            if not all(hardware.identity(k) for k in servo_panel.required(cls.data)):
                raise SkipTest('本机未安装该配方的完整原厂档案')

    def test_endpoints_and_stock(self):
        with self.db.bind():
            result=configure(self.data['example'],'SV660PS2R8I 1\n6ES7212-1AE40-0XB0 1\n2966171 1\nA9F74206 1')
        p,a=result['p'],result['analysis']
        self.assertFalse([i for i in a['issues'] if i['level']=='冲突'])
        self.assertEqual({row['order'] for row in result['procurement']['rows'] if row['used']},
                         {'01050202','6ES7212-1AE40-0XB0','2966171','A9F74206'})
        self.assertEqual(len(result['manuals']),31)
        self.assertTrue(all(m.get('reused') and not m['online'] and m['doc'].startswith('https://') for m in result['manuals']))
        self.assertEqual(len(p['wires']),len(a['overview']['routes']))
        self.assertEqual(len(p['wires']),len(a['template']))
        self.assertTrue(all(row['status']=='保留' for row in a['template']))
        orders=Counter(b['order'] for b in p['bridges'])
        for row in result['procurement']['rows']:
            if row['order'] in orders:self.assertEqual(row['demand'],orders[row['order']])
        slots={s['id']:s for s in a['overview']['items'] if s['mode']=='part'}
        pins={t['id']:(d,t) for d in p['devices'] for t in d['pins']}
        for wire in p['wires']:
            path=a['overview']['routes'][wire['id']]
            for k,end in [('from',path[0]),('to',path[-1])]:
                d,t=pins[wire[k]]
                slot=slots[d['id']]
                if d['tag']=='A1':self.assertGreaterEqual(wire['area'],.3)
                if d['tag']=='KM1':self.assertGreaterEqual(wire['area'],1)
                for axis,size in [('x','w'),('y','h')]:
                    self.assertAlmostEqual(end[axis],slot[axis]+t[axis]/d[size]*slot[size],places=3)

    def test_other_requirements(self):
        for name in ('三轴伺服','750W伺服','伺服24VDC进线','伺服带STO','伺服 A9F74220','伺服 6ES7214-1AG40-0XB0'):
            with self.subTest(name=name),self.db.bind(),self.assertRaises(ValueError):configure(name)

    def test_reuse_and_automatic_checks(self):
        from manual_audit import approved
        from engine import analyze
        from production import _Index
        with self.db.bind():
            p=servo_panel.build(self.data['example'])[0]
            refs=approved()
            a=analyze(p)
            audit=a['audit']
            self.assertEqual([len(audit[k]) for k in ('models','devices','boundaries','wires','patterns','accessories')],
                             [22,97,4,92,25,7])
            self.assertEqual(sum(len(item['slots']) for item in audit['patterns'].values()),342)
            self.assertEqual(len(a['issues']),9)
            self.assertTrue(all(i.get('site') and i['level']=='待核实' for i in a['issues']))
            self.assertFalse(any(w['confirmed'] for w in p['wires']))
            idx=_Index(p,a)
            self.assertEqual(sum(map(idx.can_cut,p['wires'])),64)
            other=configure('220V 6DI 4DO 启停按钮 2盏指示灯','6ES7212-1AE40-0XB0 1\nHDR-60-24 1')
            self.assertIs(approved(),refs)
            self.assertFalse(any(i['level']=='冲突' for i in other['analysis']['issues']))
            hdr=next(d for d in other['p']['devices'] if d['order']=='HDR-60-24')
            pins={t['id'] for t in hdr['pins']}
            self.assertEqual({w['area'] for w in other['p']['wires'] if pins.intersection((w['from'],w['to']))},{1.31,2.08})

    def test_specs_override_manual_checks(self):
        from engine import analyze
        with self.db.bind():
            p=servo_panel.build(self.data['example'])[0]
            devices={d['tag']:d for d in p['devices']}
            wires={w['no']:w for w in p['wires']}
            devices['U1']['holes'][1]['y']-=4
            devices['U1']['confirmed']=True
            devices['A1']['pins'][0]['role']='错误定义'
            devices['R5']['rotation']=180
            wires['W019'].update(area=.5,confirmed=True)
            next(e for e in p['extras'] if e['order']=='3201364')['qty']=9
            a=analyze(p)
            conflicts={i['id'] for i in a['issues'] if i['level']=='冲突'}
            self.assertTrue({p['id'],wires['W019']['id'],*(devices[k]['id'] for k in ('U1','A1','R5'))}<=conflicts)
            self.assertNotIn(wires['W019']['id'],a['audit']['wires'])
            self.assertNotIn('3201364',a['audit']['accessories'])

    def test_whole_cable_and_site_measurements(self):
        from engine import analyze
        from production import _Index
        with self.db.bind():
            p=servo_panel.build(self.data['example'])[0]
            a=analyze(p)
            c=[w for w in p['wires'] if w['cable']=='CB1']
            self.assertEqual(len(c),4)
            p['siteChecks']={s['key']:dict(token=s['token'],note='模拟测量',
                value={'cable':1800,'thickness':2}.get(s['kind'])) for s in a['audit']['sites']}
            for w in p['wires']:
                if w['cable'] in ('CB1','CB2'):w['fieldLength']=1800
            a=analyze(p)
            self.assertEqual(a['issues'],[])
            self.assertEqual(sum(map(_Index(p,a).can_cut,p['wires'])),87)
            self.assertTrue(all(a['routes'][w['id']]['cut'] is None for w in c))
            p['entry']['y']-=1
            # 改出线口也会改变动力线中 PE 芯的实际路径。
            self.assertEqual({i['site'] for i in analyze(p)['issues']},{'length-CB1','length-CB2','bond'})
            p['siteChecks']['door']['value']=8
            for w in c:w['fieldLength']=2600
            self.assertEqual({i['site'] for i in analyze(p)['issues'] if i['level']=='冲突'},{'length-CB1','door'})
            c[0]['via']=[next(d['id'] for d in p['devices'] if d['tag']=='D12')]
            self.assertTrue(any('各芯路径不一致' in i['reason'] for i in analyze(p)['issues']))
