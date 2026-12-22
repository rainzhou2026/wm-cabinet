"""核对真实样柜的工程接点、展开位置、库存和跨接件。"""
from collections import Counter
from unittest import TestCase

from engine import analyze, size, world
from procurement import plan
from vcm_fixture import voice_sample


class VoiceTest(TestCase):
    def test_connections(self):
        p=voice_sample()
        a=analyze(p)
        self.assertEqual([i['reason'] for i in a['issues'] if i['level']=='冲突'],[])
        view=a['overview']
        items={i['id']:i for i in view['items'] if i['mode']=='part'}
        self.assertEqual(len(view['bridges']),4)
        self.assertEqual(sum(i['mode']=='face' for i in view['items']),5)
        ends={}
        points={}
        for d in p['devices']:
            it=items[d['id']]
            for t in d['pins']:
                x,y=world(d,t['x'],t['y'])
                w,h=size(d)
                points[t['id']]=(it['x']+(x-d['x'])*it['w']/w,it['y']+(y-d['y'])*it['h']/h)
                ends[t['id']]=d['tag']+':'+t['no']
        pairs={}
        for w in p['wires']:
            path=view['routes'][w['id']]
            self.assertTrue(all(u['x']==v['x'] or u['y']==v['y'] for u,v in zip(path,path[1:])))
            for k,at,other in [('from',0,'to'),('to',-1,'from')]:
                pin=w[k]
                self.assertNotIn(ends[pin],pairs)
                pairs[ends[pin]]=ends[w[other]]
                for i,axis in enumerate('xy'):
                    self.assertAlmostEqual(path[at][axis],points[pin][i],places=3)
            if w['group']=='field':
                self.assertIsNone(a['routes'][w['id']]['cut'])
        self.assertEqual(len(pairs),132)
        self.assertEqual(Counter(q.split(':')[0] for q in pairs)['A1'],14)
        for x,y in [('J0:PE','XPE.1:A'),('U1:J2.1','X2.1:A'),('X2.1:B','M1:L1'),
                    ('X3.3:B','B1:4'),('X3.3:A','U1:J4.2'),('K1:X2.7','X3.4:A'),
                    ('K1:X4.7','A1:J10.4'),('SB2:2','X1.10:B'),('X4.1:A','U1:J5.1')]:
            self.assertEqual(pairs[x],y)

    def test_bridge_and_stock(self):
        p=voice_sample()
        next(d for d in p['devices'] if d['tag']=='XP.1')['x']-=1
        a=analyze(p)
        self.assertTrue(any('桥接片' in i['reason'] for i in a['issues']))
        self.assertEqual(len(a['overview']['bridges']),3)
        p['stock']='3044076 0.5'
        with self.assertRaises(ValueError):plan(p)
