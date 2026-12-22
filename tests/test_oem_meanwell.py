"""用内存中的规格表片段检查型号、正视图孔序和接线极性。"""
from hashlib import sha256
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from front_pdf import _projector
import oem_meanwell as mw


_JPEG = b"\xff\xd8\xffheader"
_SPEC = """MODEL HDR-60-12 HDR-60-24
DC VOLTAGE 12V 24V
RATED CURRENT 4.5A 2.5A
RATED POWER 54W 60W
OTHERS DIMENSION 52.5*90*54.5mm (W*H*D)"""
_MECH = """Case No.HDR-60
1 2 3 4
5 6
ADMISSIBLE DIN-RAIL:TS35/7.5 OR TS35/15
Terminal Pin No. Assignment
Pin No. Assignment Pin No. Assignment
1,2 -V 5 AC/L
3,4 +V 6 AC/N
Installation Manual"""


def _read(spec=_SPEC, mech=_MECH, image=_JPEG):
    photo = Mock()
    photo.get.side_effect = {"/Subtype": "/Image", "/Width": 512}.get
    photo.get_data.return_value = image
    cover = {"/Resources": {"/XObject": {"/Im": SimpleNamespace(get_object=lambda: photo)}}}
    pages = [cover, SimpleNamespace(extract_text=lambda **kw: spec), None,
             SimpleNamespace(extract_text=lambda **kw: mech)]
    fetch = Mock(return_value=b"%PDF-fixture")
    with patch.object(mw, "PdfReader", return_value=SimpleNamespace(pages=pages)), \
            patch.dict(mw._FACES["HDR-60-24"], photo=sha256(_JPEG).hexdigest()):
        item, pictures = mw._specification("hdr-60-24", fetch)
    fetch.assert_called_once_with("https://www.meanwell.com/Upload/PDF/HDR-60/HDR-60-SPEC.PDF")
    return item, pictures


class MeanWellTest(unittest.TestCase):
    def test_installation_torque_by_series(self):
        item, _ = _read()
        cover = "HDR-60-24 INPUT: 5MM LEFT AND RIGHT, 40MM ABOVE AND 20MM BELOW"
        wiring = ("INPUT TERMINALS AT THE BOTTOM AND OUTPUT ON THE TOP USE COPPER WIRE ONLY "
                  "AWG 18 16 14 DE-RATED TO 80% AT LEAST 80°C LENGTH IS 6MM MODEL I/P O/P "
                  "HDR-60 5.1~6.9 KGF-CM (4.5~6 LB-IN) 5 KGF-CM (4.4 LB-IN)")
        with patch.object(mw,"PdfReader") as pdf:
            pdf.return_value.pages=[SimpleNamespace(extract_text=lambda **kw: cover),
                                    SimpleNamespace(extract_text=lambda **kw: wiring)]
            record=mw._installation(item,lambda _:b"manual")
            self.assertEqual(record["manualCheck"]["rule"]["terms"][1]["match"],"5 6")
            wiring=wiring.replace("HDR-60","HDR-30")
            with self.assertRaisesRegex(ValueError,"扭矩"):
                mw._installation(item,lambda _:b"manual")

    def test_exact_cover_variant_only(self):
        fetch = Mock()
        for code in (None, "HDR-60", "HDR-60-12", "HDR-30-24", "HDR-60-24N", "HDR-60-24/.."):
            self.assertFalse(mw.supports(code))
            with self.assertRaises(ValueError):
                mw.discover(code, fetch)
        fetch.assert_not_called()

    def test_dc_output_and_every_terminal(self):
        item, pictures = _read()
        self.assertEqual(item["order"], "HDR-60-24")
        self.assertEqual(item["size"], [52.5, 90, 54.5])
        self.assertEqual(item["facts"], {"output_v": 24, "current_a": 2.5, "power_w": 60})
        self.assertEqual(item["ports"], {"L": ["5"], "N": ["6"], "-": ["1", "2"], "+": ["3", "4"], "PE": []})
        self.assertEqual(pictures, {item["image"]: _JPEG})
        targets = [(242, 113), (260, 113), (277, 112), (294, 111), (226, 377), (259, 375)]
        for y, labels, xs in item["rows"]:
            pane = next(p for p in item["panes"] if p["span"][0] <= y < p["span"][1])
            top, bottom = pane["span"]
            project = _projector(pane["quad"])[0]
            for label, x in zip(labels, xs, strict=True):
                center = targets[int(label.split("/")[0]) - 1]
                for a, b in zip(project(x, (y-top)/(bottom-top)), center):
                    self.assertAlmostEqual(a, b, delta=2)

    def test_revised_specs_or_cover_are_rejected(self):
        for old in ("HDR-60-24", "2.5A", "52.5*90"):
            with self.subTest(old=old), self.assertRaises(ValueError):
                _read(spec=_SPEC.replace(old, "changed"))
        for old in ("1 2 3 4", "5 AC/L", "1,2 -V", "TS35/15"):
            with self.subTest(old=old), self.assertRaises(ValueError):
                _read(mech=_MECH.replace(old, "changed"))
        with self.assertRaisesRegex(ValueError, "实拍"):
            _read(image=_JPEG + b"other")

    def test_other_cases_have_different_numbering(self):
        for model, top, bottom, l, n in [("HDR-15", "1 2", "3 4", "4", "3"), ("HDR-30", "2 1", "4 3", "3", "4")]:
            code = model + "-5"
            self.assertTrue(mw.supports(code))
            table = "1 +V 3 AC/N\n2 -V 4 AC/L" if l == "4" else "1 +V 3 AC/L\n2 -V 4 AC/N"
            text = (_MECH.replace("HDR-60", model).replace("1 2 3 4\n5 6", top + "\n" + bottom)
                    .replace("1,2 -V 5 AC/L\n3,4 +V 6 AC/N", table))
            rows, ports = mw._terminals(SimpleNamespace(extract_text=lambda **kw: text), model, mw._FACES[code])
            self.assertEqual(ports, {"L": [l], "N": [n], "+": ["1"], "-": ["2"], "PE": []})
            self.assertEqual([[s.split("/")[0] for s in row[1]] for row in rows], [top.split(), bottom.split()])
