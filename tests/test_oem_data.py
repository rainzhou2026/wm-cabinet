"""用工作台的临时目录验证系列规则扩展和原厂型号证据。"""
from io import BytesIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from PIL import Image

import oem_data
from server import Storage


class ProfileTest(TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        home = Path(directory.name)
        self.db = Storage(home)
        rules = home / "profiles"
        rules.mkdir()
        template = json.loads((oem_data.ROOT / "breakers.json").read_text(encoding="utf-8"))[0]
        template.update(
            brand="样例 Example Electric", order="TEST-{suffix}", model="EX C{amp}", aliases=[],
            variants=[dict(amp=7, suffix="07"), dict(amp=9, suffix="09")],
            evidence=[dict(url=template["url"], match=["TEST-{suffix}", "EX C{amp}", "{amp} A"])],
        )
        (rules / "series.json").write_text(json.dumps([template]), encoding="utf-8")
        image = BytesIO()
        Image.new("L", template["imageSize"]).save(image, format="PNG")
        self.image = image.getvalue()

    def test_new_variants(self):
        def fetch(url):
            if "Image" in url:
                return self.image
            amp = 7 if "07.html" in url else 9
            return f"<p>TEST‑0{amp}</p>EX C{amp} {amp} A".encode()

        with patch("oem_store.fetch", side_effect=fetch):
            result = self.db.action("enrich", dict(stock="Example Electric TEST-07 1\n样例 EX C9 1"))
        self.assertEqual({d["order"]: d["facts"]["current_a"] for d in result["products"].values()},
                         {"TEST-07": 7, "TEST-09": 9})
        self.assertFalse(oem_data.supports("TEST-07"))

    def test_incomplete_evidence(self):
        for text in ("TEST-07A EX C7", "TEST-07-1 EX C7", "XTEST-07 EX C7", "TEST-07 EX C70",
                     "TEST-07/2 EX C7", "<script>TEST-07</script>TEST-09 EX C7"):
            with self.subTest(text=text), patch("oem_store.fetch", return_value=(text+" 7 A").encode()) as fetch:
                result = self.db.action("enrich", dict(model="TEST-07"))
                self.assertEqual(result["records"][0]["status"], "pending")
                self.assertIn("厂家原文未核实", result["records"][0]["reason"])
                fetch.assert_called_once()
        self.assertFalse(self.db.registry.entries)
