"""使用内存中的小样本验证资料查询，不要求测试机联网。"""
from io import BytesIO
import json
import unittest
from unittest.mock import patch

from reportlab.pdfgen.canvas import Canvas

import manual_lookup as manual


class ManualLookupTest(unittest.TestCase):
    def setUp(self):
        manual._read.cache_clear()
        self.addCleanup(manual._read.cache_clear)

    def test_only_explicit_codes_and_allowed_sources(self):
        with patch.object(manual, "_fetch") as fetch:
            for text in (None, "", "https://www.meanwell.com/", "NDR-120-24/../x", "客户 NDR-120-24 库存 2",
                         "XB5AA31?a=b", "6ES7212-1AE40-0XB0\n用户要求", "S7-1200"):
                self.assertFalse(manual.supports(text))
                self.assertEqual(manual.lookup(text)["status"], "unsupported")
            fetch.assert_not_called()
        for url in ("https://www.meanwell.com.fake/", "http://www.meanwell.com/",
                    "https://www.meanwell.com@localhost/", "file:///tmp", "https://www.meanwell.com:8080/"):
            with self.assertRaises(ValueError):
                manual._fetch(url)
        self.assertIsNone(manual._NoRedirect().redirect_request(None, None, 302, "", {}, "https://localhost/"))

    def test_catalog_alias_and_matching_heading(self):
        with patch.object(manual, "_fetch", return_value=b"<title>UT 2,5 - Terminal block - 3044076</title>") as fetch:
            item = manual.lookup("UT 2,5")
            self.assertEqual(item["status"], "verified")
            self.assertEqual(item["source"], "www.phoenixcontact.com")
            self.assertTrue(manual.lookup("3044076")["verified"])
            fetch.assert_called_once()
            json.dumps(item)

    def test_family_or_script_does_not_confirm_another_variant(self):
        html = b"<h1>XB5AA213</h1><script>XB5AA21</script>Product or component type"
        with patch.object(manual, "_fetch", return_value=html):
            self.assertEqual(manual.lookup("XB5AA21")["status"], "unverified")

    def test_siemens_external_query_and_retry(self):
        html = (b"<span>6ES7212-1AE40-0XB0</span> CPU 1212C, 8 DI 24 V DC; 6 DO 24 V DC; "
                b"2 AI 0-10 V DC General information")
        with patch.object(manual, "_fetch", side_effect=[TimeoutError(), html]) as fetch:
            self.assertEqual(manual.lookup("6ES7212-1AE40-0XB0")["status"], "unavailable")
            result = manual.lookup("6es7212-1ae40-0xb0")
            self.assertEqual(result["facts"], dict(di=8, do=6, ai=2))
            self.assertIn("MLFB1=6ES7212-1AE40-0XB0&lang=en", fetch.call_args.args[0])

    def test_pdf_match_and_column_integrity(self):
        rows = ["MODEL          HDR-60-12    HDR-60-24", "DC VOLTAGE     12V          24V",
                "RATED CURRENT  4.5A         2.5A", "RATED POWER    54W          60W"]
        stream = BytesIO()
        canvas = Canvas(stream)
        canvas.drawString(50, 700, "HDR-60-24 example")
        canvas.showPage()
        canvas.setFont("Courier", 10)
        for index, row in enumerate(rows):
            canvas.drawString(50, 700-index*20, row)
        canvas.save()
        with patch.object(manual, "_fetch", return_value=stream.getvalue()):
            item = manual.lookup("HDR-60-24")
            self.assertEqual(item["facts"], dict(output_v=24, current_a=2.5, power_w=60))
            self.assertTrue(item["url"].endswith("#page=2"))
            self.assertFalse(manual.lookup("HDR-60-2")["verified"])
        self.assertFalse(manual._outputs("\n".join(rows).replace("4.5A", ""), "HDR-60-24"))
        self.assertFalse(manual._outputs("\n".join(rows).replace("24V", "48V"), "HDR-60-24"))
