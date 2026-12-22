"""UT 2,5 原厂资料与单片螺钉位置的离线测试。"""
from html import escape
from io import BytesIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from PIL import Image

import manual_audit
import oem_phoenix as phoenix
from oem_store import Registry


PHOTO = "https://caas.phoenixcontact.com/caas/v1/stable/media/222646/full/b1500?format=jpg"


def page():
    gallery = [{"altTag": "Product photo Feed-through terminal block UT 2,5 BU",
                "extraLargeSrc": PHOTO}]
    fields = [
        ("Number of connections", "2"), ("Potentials", "1"), ("Color", "blue (RAL 5015)"),
        ("Width", "5.2 mm"), ("Height", "47.7 mm"), ("Depth on NS 35/7,5", "47.5 mm"),
        ("Connection method", "Screw connection"), ("Nominal current", "24 A"),
        ("Screw thread", "M3"), ("Stripping length", "9 mm"), ("Tightening torque", "0.5 ... 0.6 Nm"),
        ("Flexible conductor cross-section (ferrule with plastic sleeve)", "0.14 mm² ... 2.5 mm²"),
        ("List of bridges", "Plug-in bridge / FBS 2-5 / 3030161"), ("", "Plug-in bridge / FBS 5-5 / 3030190"),
    ]
    rows = "".join(f"<tr><td><span>{k}</span></td><td>{v}</td></tr>" for k, v in fields)
    return ('<title>UT 2,5 BU - Feed-through terminal block - 3044089 | Phoenix Contact</title>'
            f'<div data-pictures="{escape(json.dumps(gallery))}"></div><table>{rows}</table>').encode()


class PhoenixTest(unittest.TestCase):
    def test_complete_sku(self):
        for suffix, order in phoenix.ORDERS.items():
            for name in (order, "UT 2,5 " + suffix, "ut2.5" + suffix.lower()):
                self.assertEqual(phoenix.resolve(name), ("UT 2,5 " + suffix, order))
        self.assertEqual(phoenix.resolve("UT 2.5 BK")[1], "3045088")
        self.assertEqual(phoenix.resolve("UT 2,5 RD")[1], "3045062")
        for text in (None, "UT 2,5", "UT 2,5-PE", "UT 2,5 FE", "30440890", "UT 2,5 BU x 2"):
            self.assertFalse(phoenix.supports(text))

    def test_wrong_model_or_unconfirmed_data_stops_before_image(self):
        for value in (b"3044089", b"blue", b"5.2 mm", b"24 A", b"3030190", b"222646", b"Potentials",
                      b"47.5 mm", b"0.14 mm", b"9 mm", b"0.5 ... 0.6 Nm"):
            fetch = Mock(return_value=page().replace(value, b"missing"))
            with self.subTest(value=value), self.assertRaises(ValueError):
                phoenix.discover("3044089", fetch)
            fetch.assert_called_once()

    def test_supplement_existing_without_static_rules_or_new_photo(self):
        read = Mock(return_value=page())
        item = phoenix.verify("3044089", read)
        read.assert_called_once_with(item["doc"])
        for key in ("audit", "manualCheck", "evidence"):
            item.pop(key)
        picture = Image.new("RGB", (1500, 1500), "white")
        for x, y in ((654, 709), (857, 745)):
            picture.paste("black", (x-5, y-5, x+5, y+5))
        data = BytesIO()
        picture.save(data, "JPEG")
        with TemporaryDirectory() as tmp, patch("manual_audit._references", return_value=({}, {})):
            lib = Registry(Path(tmp))
            lib._publish("3044089", item, {item["image"]: data.getvalue()})
            with patch("oem_store.fetch", return_value=page()) as read:
                result = lib.enrich(dict(model="UT 2,5 BU"))
                self.assertTrue(result["records"][0]["checked"])
                read.assert_called_once_with(item["doc"])
            offline = Registry(Path(tmp))
            with offline.bind(), patch("oem_store.fetch", side_effect=AssertionError("重复下载")):
                self.assertEqual(offline.enrich(dict(model="3044089"))["records"][0]["status"], "existing")
                model, rule = manual_audit.approved()["3044089"]
                self.assertEqual(set(model["pins"]), {"A", "B"})
                self.assertEqual(rule["size"], [5.2, 47.7, 47.5])
                self.assertEqual(rule["terms"][0]["range"], [.14, 2.5])
                self.assertIn("剥线 9 mm", rule["terms"][0]["method"])
                self.assertIn("0.5–0.6 N·m", rule["terms"][0]["method"])

    @patch.object(phoenix.Image, "open")
    def test_projection_and_original_photo(self, open_image):
        image = open_image.return_value.__enter__.return_value
        image.size, image.mode = (1500, 1500), "RGB"
        image.getexif.return_value = {}
        holes = {(654, 709), (857, 745)}
        image.getpixel.side_effect = lambda point: (0, 0, 0) if point in holes else (80, 120, 160)
        fetch = Mock(side_effect=[page(), b"original"])
        item, files = phoenix.discover("UT 2.5 BU", fetch)
        self.assertEqual([c.args[0] for c in fetch.call_args_list], [item["doc"], PHOTO])
        self.assertEqual(files, {item["image"]: b"original"})
        self.assertEqual(item["facts"], {"color": "蓝", "current_a": 24})
        self.assertEqual(item["size"], [5.2, 47.7, 47.5])
        self.assertEqual([row[1][0].split("/")[0] for row in item["rows"]], ["A", "B"])
        holes.remove((857, 745))
        with self.assertRaisesRegex(ValueError, "螺钉孔"):
            phoenix.discover("3044089", Mock(side_effect=[page(), b"new"]))
