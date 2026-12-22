"""从工作台入口核对新型号、已有器件补查及离线复用。"""
from copy import deepcopy
from io import BytesIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, patch

from PIL import Image

import appearance
import manual_audit
import oem_data
import oem_rules
import oem_schneider
from server import Storage
if __package__:
    from .test_oem_schneider import page
else:
    from test_oem_schneider import page


class NewManualTest(TestCase):
    def setUp(self):
        directory=TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.home=Path(directory.name)
        self.db=Storage(self.home)

    def test_builtin_supplement_does_not_replace_catalog_or_download_photos(self):
        code='XB5AVB1'
        orig=appearance.catalog()['xb5avb1']
        html=page(code,'White',A_CONNECTIONS_TERMINALS='Screw clamp terminals, 1 x 0.22...2 x 2.5 mm² without cable end')
        html=html.replace(b'_360_Rear_2022',b'_360_rear').replace(b'_360_Front_2022',b'_360_front')
        html=html.replace(b'{"reference": "633_Dimension_40_TI"}',b'{"reference": "633_Dimension_40_TI"}, {"reference": "BRU46063"}')
        manual=Mock()
        manual.pages=[Mock() for _ in range(5)]
        manual.pages[1].extract_text.return_value='BRU46063_01 XB5App Ø 22,3 mm +0,4 1...6 mm X = 40 30 1.18'
        manual.pages[2].extract_text.return_value='BRU46063_01 XB5App ZB5AZ905 2,2 Nm±0,2'
        wiring='BRU46063_01 NO 3 4 NC 1 2 X1 X2 ZBV••• ZBE••• mm² 0,34…1,5 N.m 0,8...1,2 L= 6,8 mm'
        manual.pages[4].extract_text.return_value=wiring.replace('1,5','1,25')
        with patch('oem_schneider.PdfReader',return_value=manual),patch('oem_store.fetch',side_effect=[html,b'%PDF-']) as read:
            result=self.db.action('enrich',dict(model=code))
            self.assertIn('第 5 页',result['records'][0]['reason'])
            self.assertNotIn(code,self.db.registry.checks)
            manual.pages[4].extract_text.return_value=wiring
            read.side_effect=[html,b'%PDF-']
            result=self.db.action('enrich',dict(model=code))
            self.assertTrue(result['records'][0]['checked'])
            self.assertEqual([a.args[0] for a in read.call_args_list[-2:]],[orig['doc'],oem_schneider._MANUAL])
            self.assertFalse(self.db.registry.entries)
        db=Storage(self.home)
        with db.registry.bind(),patch('oem_store.fetch',side_effect=AssertionError('重启后不应再次下载')):
            self.assertEqual(db.action('enrich',dict(model=code))['records'][0]['status'],'existing')
            self.assertIs(appearance.catalog()['xb5avb1'],orig)
            self.assertIsNone(oem_rules.evidence(dict(orig,manualCheck=db.registry.checks[code])))
            model,rule=manual_audit.approved()[code]
            self.assertEqual(model['holes'][0]['d'],22.5)
            self.assertEqual(set(model['pins']),{'X1','X2'})
            self.assertEqual(rule['terms'][0]['range'],[.34,1.5])
            self.assertFalse(oem_rules.matches(dict(orig,size=[30,42,55]),db.registry.checks[code]))
        self.assertIsNone(oem_rules.evidence(orig))

    def test_new_series_requires_original_fields_and_covers_all_pins(self):
        profile=deepcopy(oem_data.profiles()['A9F74206'])
        doc='https://www.se.com/us/en/product/TEST-07/'
        profile.update(order='TEST-07',model='EX 7',doc=doc,url=doc,aliases=[],
            evidence=[dict(url=doc,match=['TEST-07','36 × 85 × 78.5 mm','Terminals 1 2 3 4','1...16 mm²'])],
            audit=dict(reference='原厂规格和接线表',terms=[dict(range=[1,16],method='剥线 14 mm')]))
        folder=self.home/'profiles'
        folder.mkdir()
        (folder/'test.json').write_text(json.dumps([profile]),encoding='utf-8')
        buf=BytesIO()
        Image.new('L',profile['imageSize']).save(buf,format='PNG')
        html='<p>TEST-07 36 × 85 × 78.5 mm Terminals 1 2 3 4 1...16 mm²</p>'
        with patch('oem_store.fetch',return_value=html.replace('1...16','11...16').encode()) as read:
            r=self.db.action('enrich',dict(model='TEST-07',manualCheck=profile['audit']))
            self.assertEqual(r['records'][0]['status'],'pending')
            self.assertIn('1...16',r['records'][0]['reason'])
            read.assert_called_once_with(doc)
        with patch('oem_store.fetch',side_effect=[html.encode(),buf.getvalue()]):
            r=self.db.action('enrich',dict(model='TEST-07'))
            self.assertEqual(r['records'][0]['status'],'added')
        db=Storage(self.home)
        with db.registry.bind(),patch('oem_store.fetch',side_effect=AssertionError('重启后不应再次下载')):
            self.assertEqual(db.action('enrich',dict(model='TEST-07'))['records'][0]['status'],'existing')
            model,rule=manual_audit.approved()['TEST-07']
            self.assertEqual(rule['count'],4)
            self.assertEqual(set(model['pins']),set('1234'))
            item=deepcopy(db.registry.entries['oem-test-07'])
            item['rows'][0][1][0]='1/角色已变更'
            self.assertFalse(oem_rules.matches(item,item['manualCheck']))
            item['audit']['terms'][0]['match']='1 2 3'
            with self.assertRaisesRegex(ValueError,'全部接点'):oem_rules.attach(item)
            item['audit']['terms']=[dict(range=[1,4],method='剥线 14 mm')]
            with self.assertRaisesRegex(ValueError,'截面依据'):oem_rules.attach(item)
