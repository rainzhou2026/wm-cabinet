"""按实际器件库离线回归双轴选型、回路与下料。"""
from pathlib import Path
from unittest import TestCase, SkipTest
from unittest.mock import patch

import circuits
import engine
import hardware
import production
import servo_panel
from server import Storage


class DualTest(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.db=Storage(Path(__file__).resolve().parents[1]/'workspace')
        data=servo_panel.recipe('双轴伺服')
        cls.req=data['example']
        with cls.db.registry.bind():
            if not all(hardware.identity(c) for c in servo_panel.required(data)):
                raise SkipTest('本机尚未安装双轴柜原厂档案')

    def test_reopen_reuse_and_anchors(self):
        with patch('oem_store.fetch',side_effect=AssertionError('重复下载同型号')):
            result=self.db.action('new',{'sample':'dual'})
        p,a=result['p'],result['analysis']
        self.assertTrue(all(r['reused'] for r in result['manuals']))
        self.assertEqual(len(a['issues']),14)
        self.assertTrue(all(i.get('site') and i['level']=='待核实' for i in a['issues']))
        self.assertTrue(all(row['status']=='保留' for row in a['template']))
        self.assertEqual(len(a['audit']['devices']),len(p['devices'])-4)
        slots={i['id']:i for i in a['overview']['items'] if i['mode']=='part'}
        pins={t['id']:(d,t) for d in p['devices'] for t in d['pins']}
        self.assertEqual(len(a['audit']['wires']),len(p['wires']))
        self.assertEqual(len({w[k] for w in p['wires'] for k in ('from','to')}),2*len(p['wires']))
        for w in p['wires']:
            pts=a['overview']['routes'][w['id']]
            for k,end in (('from',pts[0]),('to',pts[-1])):
                d,t=pins[w[k]]
                s=slots[d['id']]
                for dim,size in [('x','w'),('y','h')]:
                    self.assertAlmostEqual(end[dim],s[dim]+t[dim]*s[size]/d[size],places=3)
        idx=production._Index(p,a)
        self.assertEqual(set(idx.bundles),{'U1-CN1','U2-CN1'})
        for bundle in idx.bundles.values():
            self.assertEqual(len(bundle['wires']),10)
            self.assertTrue(all(not idx.can_cut(idx.wires[k]) for k in bundle['wires']))
            cuts=[a['routes'][k]['cut'] for k in bundle['wires']]
            self.assertTrue(max(cuts)<=bundle['cut']<max(cuts)+10)
        rows={r['order']:r for r in result['procurement']['rows']}
        for code,qty in [('S6-C8',2),('2966265',3),('2966171',5),('S6-L-M107-3.0',2),('S6-L-P124-3.0',2)]:
            self.assertEqual(rows[code]['demand'],qty)

    def test_power_per_axis(self):
        for text,watts in [('Y 400W，X 200W',[200,400]),('X轴、Y轴各200 W',[200,200]),('两台各0.4kW',[400,400])]:
            with self.subTest(text=text),self.db.registry.bind():
                p=servo_panel.build('双轴伺服，'+text)[0]
                self.assertEqual([ax['watts'] for ax in p['criteria']['axes']],watts)
                self.assertFalse([i for i in engine.analyze(p)['issues'] if i['level']=='冲突'])
                orders={d['tag']:d['order'] for d in p['devices']}
                for n,w in enumerate(watts,1):
                    self.assertEqual(orders['QF'+str(n+1)],'A9F74204' if w==200 else 'A9F74206')
                    self.assertEqual(orders['U'+str(n)],'SV660PS1R6I' if w==200 else '01050202')
        for text in ('双轴伺服，X轴400W SV660PS1R6I','双轴伺服，750W','双轴伺服，X轴200W，X轴400W'):
            with self.subTest(text=text),self.db.registry.bind(),self.assertRaises(ValueError):
                servo_panel.build(text)

    def test_crossed_axes_and_rebound_template(self):
        for left,right in [('U1:CN1:41','U2:CN1:41'),('M1:U','M2:U'),('KA2:12','KA7:14')]:
            with self.subTest(left=left),self.db.registry.bind():
                p=servo_panel.build(self.req)[0]
                pins={d['tag']+':'+t['no']:t['id'] for d in p['devices'] for t in d['pins']}
                swap={pins[left]:pins[right],pins[right]:pins[left]}
                for w in p['wires']:
                    for k in ('from','to'):
                        w[k]=swap.get(w[k],w[k])
                a=engine.analyze(circuits.bind(p))
                self.assertTrue(any(i['level']=='冲突' and '双轴接线端点' in i['reason'] for i in a['issues']))
