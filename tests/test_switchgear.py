"""使用临时目录与合成输入，验证成套柜配方、图纸数据、报价和存储边界。"""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from urllib.parse import unquote

from openpyxl import load_workbook

from server import Storage
from switchgear import FAMILIES, HIGH, analyze, cabinet, new_project


class SwitchgearTest(TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.store = Storage(Path(temp.name))

    def test_assemblies(self):
        info = self.store.action('switchgear-library', {})
        self.assertEqual(set(FAMILIES), {'GGD','GCK','GCS','MNS','KYN28A-12','RMU'})
        for family in FAMILIES:
            with self.subTest(family=family):
                result = self.store.action('switchgear-new',dict(family=family,feeders=4,lv=380,hv=6000))
                row = result['p']['rows'][0]
                roles = [c['role'] for c in row['cabinets']]
                self.assertEqual(roles.count('out'),4)
                self.assertTrue(set(roles).issubset(info['allowed'][family]))
                self.assertEqual('cap' in roles, family not in HIGH)
                self.assertEqual(row['voltage'], 6000 if family in HIGH else 380)
                a = result['analysis']
                self.assertEqual(a['conflicts'],0)
                self.assertEqual(a['missing'],len(a['items']))
                self.assertTrue(all(i['amount'] is None for i in a['items']))

    def test_feed_prices_and_extra_parts(self):
        p=new_project(dict(family='GCS',feeders=1))
        c=next(c for c in p['rows'][0]['cabinets'] if c['role']=='out')
        c.update(qty=2,prices=dict(body=500,switch=99),
                 feeds=[dict(name='一路',current=30,specs=dict(switch='TEST-A'),prices=dict(switch=100.2)),
                        dict(name='二路',current=40,specs=dict(switch='TEST-B'),prices=dict(switch=62.3))],
                 extras=[dict(name='信号灯',model='TEST-C',order='001',brand='测试',qty=2,unit='件',price=6)])
        a=analyze(p)
        self.assertEqual(a['subtotal'],'674.50')
        self.assertEqual([it['spec'] for it in a['items'] if it['feed'] is not None and it['part']=='switch'],
                         ['TEST-A','TEST-B'])
        self.assertEqual([it['amount'] for it in a['items'] if it['extra']==0],['12.00'])
        link=self.store.action('switchgear-xlsx',dict(p=p))['url']
        book=load_workbook(self.store.home/unquote(link).lstrip('/'))
        self.assertEqual(book['出线回路']['F5'].value,'TEST-B')
        self.assertEqual(book['出线回路']['D4'].value,'一路')
        self.assertEqual(book['出线回路'].max_row,5)
        book.close()
        c['qty']=1
        with self.assertRaisesRegex(ValueError,'数量一致'):
            analyze(p)

    def test_protection_selection_is_specific_to_cabinet(self):
        p=new_project(dict(family='KYN28A-12',feeders=1))
        c=next(c for c in p['rows'][0]['cabinets'] if c['role']=='out')
        c['feeds']=[dict(name='测试',current=100,specs=dict(relay='TEST-R'),prices=dict(relay=20))]
        self.assertTrue(any(it['spec']=='TEST-R' and it['feed']==0 for it in analyze(p)['items']))
        c['family']='RMU'
        with self.assertRaisesRegex(ValueError,'柜型不符'):
            analyze(p)

    def test_split_and_invalid_order(self):
        p = new_project(dict(family='KYN28A-12',layout='split',feeders=3))
        cs = p['rows'][0]['cabinets']
        self.assertEqual([c['role'] for c in cs],['in','meter','out','out','tie','out','in'])
        self.assertEqual(analyze(p)['conflicts'],0)
        cs[1]['tag'] = cs[0]['tag'].lower()
        cs.pop()
        issues = [i for i in analyze(p)['issues'] if i['conflict']]
        self.assertEqual(len(issues),2)
        self.assertTrue(any('柜号重复' in i['text'] for i in issues))
        self.assertTrue(any('未标明进线' in i['text'] for i in issues))

    def test_append_drawer_to_legacy_fixed_row(self):
        p=new_project(dict(family='GGD',feeders=2))
        row=p['rows'][0]
        cs=row['cabinets']
        for unit in cs:
            unit.pop('family',None)
        cs[0].update(prices={'body':123.45},specs={'body':'固定柜样例'})
        self.assertEqual(analyze(p)['summary'][0]['families'],['GGD'])
        cs.append(dict(cabinet('AA06','out'),family='GCS',qty=4,prices={'switch':10}))
        self.store.action('switchgear-save',dict(p=p))
        loaded=self.store.action('switchgear-load',dict(id=p['id']))
        self.assertEqual(loaded['p'],p)
        a=loaded['analysis']
        self.assertEqual(a['summary'][0]['families'],['GGD','GCS'])
        self.assertEqual(a['summary'][0]['feeders'],6)
        self.assertEqual(a['subtotal'],'163.45')
        self.assertEqual(a['conflicts'],0)
        self.assertTrue(any('混合柜列' in i['text'] for i in a['issues']))
        bodies=[i for i in a['items'] if i['part']=='body']
        self.assertEqual([i['detail'].split()[0] for i in bodies],['GGD']*5+['GCS'])
        self.assertEqual(bodies[0]['spec'],'固定柜样例')
        self.assertEqual(bodies[-1]['qty'],1)
        link=self.store.action('switchgear-xlsx',dict(p=p))['url']
        book=load_workbook(self.store.home/unquote(link).lstrip('/'))
        self.addCleanup(book.close)
        self.assertEqual([c.value for c in book['柜列明细']['B'][3:]],['GGD']*5+['GCS'])
        self.assertEqual(book['柜列明细']['F9'].value,4)
        self.assertIn('GCS 出线柜',[c.value for c in book['清单报价']['C']])

    def test_series_is_validated_for_each_cabinet_and_voltage(self):
        p=new_project(dict(family='KYN28A-12',lowFamily='MNS',layout='box',feeders=1))
        high,low=p['rows']
        high['cabinets'][-1]['family']='RMU'
        low['cabinets'][-1]['family']='GGD'
        a=analyze(p)
        self.assertEqual(a['conflicts'],0)
        self.assertEqual([i['location'] for i in a['items'] if i['part']=='relay'],['AH01'])
        for c,bad in [(high['cabinets'][0],'GCK'),(low['cabinets'][0],'RMU'),
                      (low['cabinets'][0],'unknown'),(low['cabinets'][0],None)]:
            original=c['family']
            c['family']=bad
            with self.assertRaisesRegex(ValueError,'系列'):
                analyze(p)
            c['family']=original
        high['cabinets'][-1]['role']='tie'
        with self.assertRaisesRegex(ValueError,'功能与系列不符'):
            analyze(p)

    def test_box(self):
        p = new_project(dict(family='RMU',lowFamily='MNS',layout='box',feeders=4))
        self.assertEqual([r['family'] for r in p['rows']],['RMU','MNS'])
        p['transformer'].update(kva=1000,prices={'transformer':1.25})
        a = analyze(p)
        self.assertEqual([s['feeders'] for s in a['summary']],[1,4])
        self.assertEqual(a['subtotal'],'1.25')
        self.assertEqual(a['conflicts'],0)
        p['rows'][0]['cabinets'][-1]['qty']=2
        self.assertTrue(any(i['conflict'] and 'T1' in i['text'] for i in analyze(p)['issues']))

    def test_bus_and_quote(self):
        p = new_project(dict(family='GCS',feeders=1))
        row = p['rows'][0]
        row.update(count=3,barWidth=40,thickness=4,prices={'bar':2.50})
        for c in row['cabinets']:
            c['width']=800
        cable=row['cabinets'][-1]
        cable.update(qty=4,prices={'switch':0.1,'body':0},specs={'switch':'元件 A'})
        a=analyze(p)
        self.assertEqual(a['summary'][0]['area'],160)
        self.assertEqual(a['summary'][0]['length'],9.6)
        self.assertEqual(a['subtotal'],'24.40')
        self.assertEqual(a['missing'],len(a['items'])-3)
        self.assertEqual([it['qty'] for it in a['items'] if it['location']==cable['tag']],[1,4,4])
        row['cabinets'][0]['width']=None
        a=analyze(p)
        self.assertIsNone(a['summary'][0]['length'])
        self.assertEqual(a['subtotal'],'0.40')
        self.assertEqual(a['missing'],len(a['items'])-2)

    def test_bad_inputs(self):
        for opt in [dict(family='unknown'),dict(feeders=0),dict(feeders=1,layout='split'),
                    dict(family='RMU',layout='split'),dict(family='GGD',layout='box')]:
            with self.assertRaises(ValueError):
                new_project(opt)
        for changes in [dict(role='pt'),dict(qty=2),dict(current=-1),dict(tag=' '),
                        dict(prices={'body':-1}),dict(width=float('nan')),dict(specs={'invalid':'a'})]:
            p=new_project({})
            p['rows'][0]['cabinets'][0].update(changes)
            with self.assertRaises(ValueError):
                analyze(p)
        p=new_project({})
        p['rows'][0]['voltage']=10000
        with self.assertRaises(ValueError):
            analyze(p)

    def test_separate_storage_and_concurrent_saves(self):
        p=new_project({})
        original=self.store.action('switchgear-save',{'p':p})
        self.assertEqual(self.store.index(),[])
        self.assertEqual(self.store.action('switchgear-list',{})[0]['id'],p['id'])
        loaded=self.store.action('switchgear-load',dict(id=p['id']))
        self.assertEqual(loaded['p'],p)
        self.assertEqual(original['stamp'],loaded['stamp'])
        p['title']='方案二'
        with self.assertRaises(ValueError):
            self.store.action('switchgear-save',dict(p=p,stamp='0'))
        self.store.action('switchgear-save',dict(p=p,stamp=original['stamp']))
        self.assertEqual(self.store.action('switchgear-list',{})[0]['title'],'方案二')
        with self.assertRaises(ValueError):
            self.store.action('switchgear-load',dict(id='../other'))

    def test_workbook(self):
        p=new_project({})
        p['rows'][0]['cabinets'][0].update(note='=2+3',prices={'body':12.3})
        link=self.store.action('switchgear-xlsx',dict(p=p))['url']
        book=load_workbook(self.store.home/unquote(link).lstrip('/'))
        self.addCleanup(book.close)
        self.assertEqual(book.sheetnames,['柜列明细','母排估算','清单报价','方案核对'])
        self.assertEqual(book['柜列明细']['K4'].data_type,'s')
        ws=book['清单报价']
        self.assertEqual(ws['G4'].value,12.3)
        self.assertEqual(ws['H4'].data_type,'f')
        self.assertIn('COUNT(F4:G4)',ws['H4'].value)
        self.assertIn('待确认',ws[f'H{ws.max_row}'].value)
        self.assertIsNone(ws[f'F{ws.max_row-3}'].value)
