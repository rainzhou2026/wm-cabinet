"""任务单 T01–T04、T09、T10 和版本保护。表格与原生交接另有专项测试。"""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from engine import Network, analyze
from library import blank, device, duct, sample
from server import Storage


class DuctNetworkTest(unittest.TestCase):
    def setUp(self):
        self.p=blank()
        self.p['devices']=[duct('D1',60,40,280,40),duct('D2',20,40,40,240),duct('D3',60,240,280,40)]
        self.top,self.side,self.bottom=self.p['devices']
        self.ids=[d['id'] for d in self.p['devices']]

    def section(self,via=(),lock=(),channel=None):
        return Network(self.p).section('panel',(250,60),(250,260),via,lock,channel=channel)

    def test_flush_tee_and_rotated_duct(self):
        for rotation,w,h in [(0,40,240),(90,240,40)]:
            self.side.update(rotation=rotation,w=w,h=h)
            points,path,length=self.section(via=[self.side['id']],lock=self.ids)
            self.assertEqual(path,self.ids)
            self.assertEqual(length,620)
            self.assertTrue(all(u['x']==v['x'] or u['y']==v['y'] for u,v in zip(points,points[1:])))
            self.assertEqual(self.section()[2],length)

    def test_real_gap_corner_disabled_face_channel_and_lock(self):
        for change in [dict(x=19.9),dict(y=80),dict(disabled=True),dict(face='door'),dict(channel='power')]:
            with self.subTest(change=change):
                self.p['devices'][1]={**self.side,**change}
                with self.assertRaisesRegex(ValueError,'安装板线槽不连通 · D1 → D3'):
                    self.section(channel='control')
        self.p['devices'][1]=self.side
        with self.assertRaisesRegex(ValueError,'锁定路径'):
            self.section(lock=[self.ids[0],self.ids[2]])
        self.side['disabled']=True
        with self.assertRaisesRegex(ValueError,'必经线槽.*D2'):
            self.section(via=[self.ids[1]])

    def test_disconnected_waypoint_names_the_failing_leg(self):
        island=duct('D4',100,360,200,40)
        self.p['devices'].append(island)
        with self.assertRaisesRegex(ValueError,'D2 → D4'):
            self.section(via=[self.ids[1],island['id']])

    def test_parallel_side_contact_does_not_link(self):
        self.p['devices']=[self.top,duct('D4',60,80,280,40)]
        with self.assertRaisesRegex(ValueError,'D1 → D4'):
            self.section()
        self.p['devices']=[self.top,duct('D4',340,50,220,40)]
        _,path,length=Network(self.p).section('panel',(250,60),(450,70),[],[])
        self.assertEqual(len(path),2)
        self.assertEqual(length,210)


class DoubleDoorTest(unittest.TestCase):
    def setUp(self):
        self.p=p=blank()
        p['door'].update(mode='double',split=400,w=900,h=800)
        p['hinge'].update(y=300,length=270,rightY=300,rightLength=350)
        left=device('lamp','H1','左灯',80,200,40,40,42,[('1',20,40,'控制')],'door')
        right=device('lamp','H2','右灯',780,200,40,40,42,[('1',20,40,'控制')],'door')
        p['devices']=[left,right,duct('DL',0,280,400,40,'door'),
                      duct('DR',400,280,500,40,'door'),duct('D0',0,280,600,40)]
        self.w=w=sample()['wires'][3]
        w['from']=left['pins'][0]['id']
        w['to']=right['pins'][0]['id']
        p['wires']=[w]

    def test_both_hinges_counted_once_and_no_shortcut(self):
        w=self.w
        r=analyze(self.p)['routes'][w['id']]
        self.assertEqual((r['type'],r['length'],r['cut']),('过门线',160+270+600+350+160,1730))
        self.assertEqual([pt['x'] for pt in r['points'] if pt['face']=='panel'],[0,600])
        self.assertEqual((r['points'][0]['leaf'],r['points'][-1]['leaf']),('left','right'))
        w['from'],w['to']=w['to'],w['from']
        w.update(locked=True,lockPath=r['path'][::-1])
        self.assertEqual(Network(self.p).route(w)['length'],1540)
        self.p['devices'][-1]['disabled']=True
        self.assertIsNone(Network(self.p).route(w)['cut'])

    def test_right_door_to_panel_and_split_validation(self):
        left=self.p['devices'][0]
        left.update(face='panel',x=80)
        r=Network(self.p).route(self.w)
        self.assertEqual(r['length'],60+500+350+160)
        self.assertEqual(r['points'][-1]['leaf'],'right')
        self.w['via']=[self.p['devices'][2]['id']]
        self.assertIn('必经点',Network(self.p).route(self.w)['reason'])
        self.p['door']['split']=900
        with self.assertRaisesRegex(ValueError,'左门宽'):
            analyze(self.p)

    def test_seam_and_centered_collision(self):
        self.p['door']['split']=None
        self.assertIn('DR 跨越双开门中缝',Network(self.p).route(self.w)['reason'])
        self.p['door']['split']=400
        left,right=self.p['devices'][:2]
        left.update(x=380)
        a=analyze(self.p)
        self.assertIsNone(a['routes'][self.w['id']]['length'])
        self.assertTrue(any('中缝' in i['reason'] for i in a['issues']))
        self.p['door']['split']=None
        left.update(face='panel',x=100,y=150,d=180)
        right.update(x=250,y=200,d=100)
        self.assertTrue(any('关闭干涉' in i['reason'] for i in analyze(self.p)['issues']))
        right.update(x=100)
        self.assertFalse(any('关闭干涉' in i['reason'] for i in analyze(self.p)['issues']))


class WorkbenchTest(unittest.TestCase):
    def setUp(self):
        self.doc=sample()
        self.devices={d['tag']:d for d in self.doc['devices']}
        self.wires={w['no']:w for w in self.doc['wires']}
        self.door=self.wires['W017']

    def route(self):
        return analyze(self.doc)['routes'][self.door['id']]

    def test_reopen_and_fork(self):
        with TemporaryDirectory() as tmp:
            store=Storage(Path(tmp))
            p=self.doc
            stamp=store.save(p)
            old=deepcopy(p)
            p.update(revision='R02',parent='R01')
            self.devices['H1']['x']+=100
            store.save(p)
            self.assertEqual(store.load(p['id'],'R01')[0],old)
            self.assertEqual(store.load(p['id'],'R02')[0],p)
            changed=analyze(p,old)['changes']
            self.assertEqual({r['id'] for r in changed},{self.devices['H1']['id'],self.door['id']})
            self.assertEqual(self.route()['cut'],1110)
            old['title']='覆盖已派生版本'
            with self.assertRaises(ValueError):store.save(old,stamp)

    def test_cut_and_loop(self):
        self.assertEqual((self.route()['length'],self.route()['cut']),(820,1010))
        self.door['included']=True
        self.assertEqual(self.route()['cut'],860)
        self.door.update(included=False,slack=None)
        self.assertIsNone(self.route()['cut'])

    def test_break_and_restore(self):
        self.door.update(locked=True,lockPath=self.route()['path'])
        self.devices['D7']['disabled']=True
        self.assertIn('D7',self.route()['reason'])
        self.assertEqual(self.route()['path'],[])
        self.assertIsNone(self.route()['cut'])
        self.devices['D7']['disabled']=False
        self.assertEqual(self.route()['cut'],1010)
        self.door['extraA']=None
        self.assertIsNone(self.route()['cut'])

    def test_field_length(self):
        w=self.wires['W018']
        self.assertIsNone(analyze(self.doc)['routes'][w['id']]['length'])
        w.update(fieldLength=1200,extraB=30)
        r=analyze(self.doc)['routes'][w['id']]
        self.assertGreater(r['length'],1200)
        self.assertEqual(r['cut'],r['length']+50)

    def test_door_interference(self):
        lamp=self.devices['H1']
        lamp.update(x=300,y=150,d=156)
        conflicts=lambda:[i for i in analyze(self.doc)['issues'] if '干涉' in i['reason']]
        self.assertIn('U1',conflicts()[0]['reason'])
        self.assertIn('H1',conflicts()[0]['reason'])
        lamp['y']=350
        self.assertFalse(conflicts())

    def test_duplicate_and_orphan(self):
        self.door['no']='W001'
        self.assertEqual(2,len([i for i in analyze(self.doc)['issues'] if '线号重复' in i['reason']]))
        self.door['no']='W017'
        self.assertFalse(any(i['level']=='冲突' for i in analyze(self.doc)['issues']))
        self.devices['H1']['pins'].pop(0)
        self.assertIn('端子不存在',self.route()['reason'])
        self.assertIsNone(self.route()['cut'])
