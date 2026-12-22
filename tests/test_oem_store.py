"""工作台接口的入库、重新加载、库存与端子接线。只向临时库写入测试数据。"""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from server import Storage
import oem_schneider
import vcm_door
from appearance import WEB


class RegistryTest(TestCase):
    def setUp(self):
        directory=TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.home=Path(directory.name)
        self.db=Storage(self.home)
        # 使用预置图片模拟供应商返回的数据，图像与官网参数的对应关系由各采集器单测覆盖。
        self.part=vcm_door._part('XB5AVB6','蓝色指示灯 24 V')
        self.part.update(profile='pilot',facts=dict(output_v=24,current_ma=18,color='蓝'))
        self.images={self.part[k]:(WEB/'products'/f'vcmd-xb5avb3-{face}.jpg').read_bytes()
                     for k,face in [('image','rear'),('faceImage','face')]}

    def test_enrich_then_offline(self):
        fields=dict(requirement='24 V，2路输入，XB5AVB6 × 2',stock='施耐德 Harmony XB5AVB6 1')
        with patch.object(oem_schneider,'discover',return_value=(self.part,self.images)) as discover:
            response=self.db.action('enrich',fields)
            self.assertEqual(response['records'],[dict(code='XB5AVB6',status='added',key='oem-xb5avb6')])
            discover.assert_called_once()
        with patch('manual_lookup._fetch',side_effect=AssertionError('离线复用不应外查')):
            db=Storage(self.home)
            self.assertEqual(db.action('enrich',fields)['records'][0]['status'],'existing')
            self.assertTrue(db.action('manual',dict(model='XB5AVB6'))['verified'])
            self.assertNotIn('oem-xb5avb6',Storage(self.home/'other').action('catalog',{})['products'])
            for req in (fields['requirement'],'24 V，2路输入，2个 XB5AVB6 指示灯','24 V，2路输入，2盏蓝灯','24 V，2路输入，XB5AVB6 2盏'):
                result=db.action('configure',dict(fields,requirement=req))
                lights=[d for d in result['p']['devices'] if d['order']=='XB5AVB6']
                self.assertEqual(len(lights),2)
                self.assertIn('缺 1',result['verdicts'][0]['reason'])
                used={w[side] for w in result['p']['wires'] for side in ('from','to')}
                self.assertTrue(all(t['id'] in used for d in lights for t in d['pins']))
            for req in ('蓝色停止按钮','红色启动按钮','不用蓝色灯','不要XB5AVB6','XB5AVB6.1','指定30450756','UT 2,5 WH-X',
                        'UT2,5XX','1个白色按钮，1个蓝色按钮','HDR-60-24.5','HDR-60-24/1'):
                with self.subTest(req=req),self.assertRaises(ValueError):
                    db.action('configure',dict(requirement='220V，2路输入，'+req))
            with self.assertRaisesRegex(ValueError,'固定回路'):
                db.action('configure',dict(requirement='单轴音圈，230V，指定 XB5AVB6'))

    def test_partial_record_cannot_be_selected(self):
        self.part['rows'][1][0]=self.part['rows'][0][0]
        with patch.object(oem_schneider,'discover',return_value=(self.part,self.images)):
            record=self.db.action('enrich',dict(model='XB5AVB6'))['records'][0]
        self.assertEqual(record['status'],'pending')
        self.assertIn('位置冲突',record['reason'])
        self.assertFalse(self.db.registry.entries)
        self.assertFalse(list(self.home.glob('catalog/*/record.json')))

    def test_manual_without_photo_does_not_register(self):
        with patch('manual_lookup.lookup',return_value=dict(verified=True,url='https://www.meanwell.com/')) as query:
            record=self.db.action('enrich',dict(requirement='单相220V，指定 HDR-60-12，1路输入'))['records'][0]
            query.assert_called_once_with('HDR-60-12')
        self.assertEqual(record['status'],'pending')
        self.assertTrue(record['reference']['verified'])
        self.assertFalse(self.db.registry.entries)
