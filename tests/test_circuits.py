"""选型模板的缺线恢复与冲突检测。"""
from unittest import TestCase
from copy import deepcopy

from configurator import configure
from engine import analyze
from library import uid


class CabinetTemplateTest(TestCase):
    def setUp(self):
        self.p=configure('单相220V，4路输入，3路输出，启停按钮，1盏指示灯')['p']

    def test_repair(self):
        p=self.p
        self.assertTrue(all(i['status']=='保留' for i in analyze(p)['template']))
        w=p['wires'].pop()
        missing,=[i for i in analyze(p)['template'] if i['status']=='新增']
        repair=missing['wire']
        for k in ('from','to','signal','group','area'):self.assertEqual(w[k],repair[k])
        p['wires'].append(dict(repair,id=uid()))
        self.assertFalse([i for i in analyze(p)['issues'] if i['level']=='冲突'])

    def test_extra_and_bridge(self):
        p=deepcopy(self.p)
        p['bridges'].pop()
        self.assertTrue(any(i['group']=='bridge' and i['status']=='冲突' for i in analyze(p)['template']))
        p=self.p
        spare=[t['id'] for d in p['devices'] for t in d['pins'] if t['role']=='备用']
        p['wires'].append(dict(p['wires'][0],id=uid(),no='EX',**{'from':spare[0],'to':spare[1]}))
        self.assertTrue(any(i['no']=='EX' and i['status']=='冲突' for i in analyze(p)['template']))
