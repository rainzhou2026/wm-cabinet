"""任务单 T01–T04、T09、T10 和版本保护。表格与原生交接另有专项测试。"""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from engine import analyze
from library import sample
from server import Storage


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
