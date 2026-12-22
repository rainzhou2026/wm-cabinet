"""通用配柜只选用已入库且接口匹配的 PLC。"""
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace
from unittest import TestCase

from appearance import active_library
from configurator import configure
from oem_data import profiles


class PlcSelectionTest(TestCase):
    def setUp(self):
        entries={'oem-'+code.lower():deepcopy(item) for code,item in profiles().items()
                 if item['profile'] in ('plc','servo','breaker','relay')}
        self.code='6ES7212-1AE40-0XB0'
        self.plc=entries['oem-'+self.code.lower()]
        token=active_library.set(SimpleNamespace(entries=entries,version=object(),root=Path(__file__).parent/'catalog'))
        self.addCleanup(active_library.reset,token)

    def test_stock_and_wiring(self):
        result=configure('220V 6DI 4DO 启停按钮 2盏指示灯',self.code+' 1')
        self.assertEqual(result['criteria']['cpu'],self.code)
        p=result['p']
        pins={t['id']:d['tag']+':'+t['no'] for d in p['devices'] for t in d['pins']}
        pairs={pins[w['from']]:pins[w['to']] for w in p['wires']}
        self.assertEqual([pairs[f'A1:X11.{i}'] for i in (1,2,3)],['XAI.1:A','XAI.2:A','XAI.3:A'])
        bridges=[b for b in p['bridges'] if b['label'].startswith('XAI.')]
        self.assertEqual(len(bridges),1)
        self.assertEqual(set(bridges[0]['ids']),{d['id'] for d in p['devices'] if d['tag'].startswith('XAI.')})
        ends=set(pairs).union(pairs.values())
        for block,count in ((10,14),(12,8)):
            for i in range(1,count+1):
                if block==10 and i in (4,5):continue
                self.assertIn(f'A1:X{block}.{i}',ends)
        self.assertEqual(next(r for r in result['procurement']['rows'] if r['order']==self.code)['shortage'],0)

    def test_constraints(self):
        for name in (self.code,'CPU 1212C DC/DC/DC'):
            self.assertEqual(configure(name+' 2DI 1DO')['criteria']['cpu'],self.code)
        self.assertEqual(configure('1214C，4DI',self.code)['criteria']['cpu'],'6ES7214-1AG40-0XB0')
        for req in ('1212C，9DI','1212C，7DO','1212C，2路干接点输出','1212C，1DO 每路600mA',
                    'A9F74206 4DI','2966265 3DI','SV660PS2R8I 4DI'):
            with self.subTest(req=req),self.assertRaises(ValueError):configure(req)

    def test_unverified_interface(self):
        self.plc.pop('interface')
        self.assertNotEqual(configure('2DI',self.code)['criteria']['cpu'],self.code)
        with self.assertRaises(ValueError):configure(self.code+' 2DI')
