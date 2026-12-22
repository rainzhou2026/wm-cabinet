"""只用内存目录，验证首次查型和离线复用读到相同的库存。"""
from types import SimpleNamespace
from unittest import TestCase

import appearance
import hardware


class OemInventoryTest(TestCase):
    def use_catalog(self):
        entries = {
            'oem-3044089': dict(order='3044089', model='UT 2,5 BU', aliases=['UT 2.5 BU'],
                                brand='菲尼克斯 Phoenix Contact', profile='feed-through'),
            'oem-xb5avm6': dict(order='XB5AVM6', model='Harmony XB5AVM6',
                                brand='施耐德 Schneider Electric', profile='pilot-ac'),
        }
        token = appearance.active_library.set(SimpleNamespace(entries=entries, version=object()))
        self.addCleanup(appearance.active_library.reset, token)

    def test_first_lookup(self):
        stock = ('菲尼克斯 3044089\nPhoenix Contact 3044089\n菲尼克斯 Phoenix Contact 3044089 ×2\n'
                 '3044089,3\n菲尼克斯 UT2.5BU 4片\n施耐德 Harmony XB5AA21\n'
                 '施耐德 Schneider Electric Harmony XB5AVB6 2只\n明纬 MEAN WELL HDR-60-24 3台')
        items, amounts = hardware.inventory(stock)
        self.assertFalse(amounts)
        self.assertEqual([(r['code'], r['qty']) for r in items], [
            ('3044089', 1), ('3044089', 1), ('3044089', 2), ('3044089', 3),
            ('UT 2,5 BU', 4), ('XB5AA21', 1), ('XB5AVB6', 2), ('HDR-60-24', 3)])
        self.use_catalog()
        self.assertEqual(hardware.inventory(stock)[1], {'oem-3044089': 11})
        items, counts = hardware.inventory('菲尼克斯 30440890\nPhoenix Contact 3044089.1\n3044089 2')
        self.assertEqual([item['key'] for item in items], [None, None, 'oem-3044089'])
        self.assertEqual(counts, {'oem-3044089': 2})

    def test_exact_model_and_suffixes(self):
        self.use_catalog()
        for code in ('30440890', '3044089-X', 'UT 2,5 BU-X', 'UT 2,5 BUZ', 'XB5AVB3.1',
                     'XB5AVB3_N', 'NDR-120-24.5', 'NDR-120-24/1'):
            with self.subTest(code=code):
                self.assertFalse(hardware.inventory(code + ' 2')[1])
                self.assertFalse(any(c['exact'] for c in hardware.candidates(code)))

    def test_ocr(self):
        text = '型号XB5AVB6蓝灯\nUT2.5BU\n明纬 HDR-60-24'
        self.assertEqual({c['code'] for c in hardware.candidates(text)},
                         {'XB5AVB6', 'UT 2,5 BU', 'HDR-60-24'})
        self.use_catalog()
        for text in ('UT2.5BU', 'UT 2,5\nB U', '3044089'):
            with self.subTest(text=text):
                candidate, = hardware.candidates(text)
                self.assertTrue(candidate['exact'])
                self.assertEqual(candidate['code'], '3044089')

    def test_ac_pilot_verdict(self):
        self.use_catalog()
        items, _ = hardware.inventory('施耐德 Harmony XB5AVM6')
        verdict, = hardware.assess(items, {'rows': []}, {})
        self.assertEqual(verdict['status'], '不适用')
        self.assertIn('24 V 直流', verdict['reason'])
