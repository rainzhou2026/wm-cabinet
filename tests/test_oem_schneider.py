"""使用小型规格样本和随附原厂图离线验证 XB5 采集。"""
import json
from pathlib import Path
import unittest
from unittest.mock import Mock, patch

import oem_schneider as se


PRODUCTS = Path(__file__).resolve().parents[1] / "web" / "products"


def page(code, color, *, front=None, **changes):
    spec = dict(D_RANGE="Harmony XB5", D_DEVICE_PRESENTATION="Complete product",
                D_SHAPE_OF_SIGNALING_UNIT_HEAD="Round", D_MOUNTING_DIAMETER="22.5\xa0mm",
                D_WIDTH="30 mm", D_HEIGHT="42 mm", A_CONNECTIONS_TERMINALS="Screw clamp terminals,")
    if code.startswith("XB5AV"):
        spec.update(D_PRODUCT_OR_COMPONENT_TYPE="Pilot light", D_DEPTH="54 mm",
                    D_TERMINALS_DESCRIPTION_ISO_1="(X1-X2)PL", D_LIGHT_SOURCE_COLOR=color,
                    D_CAP_OPERATOR_OR_LENS_COLOR=color, D_BULB_BASE="Integral LED",
                    A_SUPPLY_VOLTAGE="24 V AC/DC at 50/60 Hz", D_CURRENT_CONSUMPTION="18 mA",
                    A_SUPPLY_VOLTAGE_LIMITS="19.2…30 V DC[RETURN]21.6…26.4 V AC")
        rear, face, drawing = "_360_Rear_2022", "_360_Front_2022", "633_Dimension_40_TI"
        if code[-2] in "MG":
            rear = "_Rear"
            spec.update(A_SUPPLY_VOLTAGE=("230...240" if code[-2]=="M" else "110...120") + " V AC at 50/60 Hz",
                        A_SUPPLY_VOLTAGE_LIMITS=("195…264" if code[-2]=="M" else "100…132") + " V AC",
                        D_CURRENT_CONSUMPTION="14 mA")
    else:
        spec.update(D_PRODUCT_OR_COMPONENT_TYPE="Push-button", D_DEPTH="52 mm",
                    A_OPERATOR_PROFILE=color+" flush, unmarked", A_TYPE_OF_OPERATOR=" spring return",
                    D_CONTACTS_COMPOSITION="1 NO", D_TERMINALS_DESCRIPTION_ISO_1="(13-14)NO",
                    A_ELECTRICAL_SERVICE_LIFE="1000000 cycles DC-13, 0.5 A at 24 V, operating rate")
        rear, face, drawing = "_Rear", "_Front", "633_Dimension_10_TI"
    spec.update(changes)
    fields = [dict(charKey=k, values=dict(value=[dict(value=v, visible=True)])) for k, v in spec.items()]
    group = dict(name="Main", characteristics=dict(characteristic=fields))
    product = dict(commercialReference=code, productId=code,
                   commercializedProduct=dict(brand="Schneider Electric", commercialized=True),
                   characteristicCategories=dict(category=[group]),
                   documentReferences=dict(reference=[dict(reference=drawing)]),
                   pictures=dict(picture=[dict(pictureDocumentReference=ref)
                                          for ref in (code+rear, front or code+face)]))
    data = dict(specData=dict(getProductDetailByCommercialRefResponse=dict(ProductBean=product)))
    body = dict(props=dict(pageProps=dict(contents=dict(data=data))))
    return b'<script id="__NEXT_DATA__" type="application/json">' + json.dumps(body).encode() + b'</script>'


class SchneiderAcquisitionTest(unittest.TestCase):
    def test_downloads_correct_views_and_uses_iso_contacts(self):
        with patch.object(se.vcm_door, "catalog", return_value={}):
            for code, color, profile, pins in (("XB5AVB3", "Green", "pilot", ["X1", "X2"]),
                                               ("XB5AA31", "Green", "button-no", ["3", "4"]),
                                               ("XB5AA42", "Red", "button-nc", ["1", "2"])):
                changes = {}
                if code == "XB5AA42":
                    changes.update(D_CONTACTS_COMPOSITION="1 NC", D_TERMINALS_DESCRIPTION_ISO_1="(21-22)NC")
                if code == "XB5AVB3":
                    changes.update(front=code+"_front_recolored")
                images = [(PRODUCTS/f"vcmd-{code.lower()}-{side}.jpg").read_bytes() for side in ("rear", "face")]
                fetch = Mock(side_effect=[page(code, color, **changes), *images])
                item, files = se.discover(code.lower(), fetch)
                self.assertEqual(item["profile"], profile)
                self.assertEqual(item["holes"][0]["d"], 22.5)
                self.assertEqual([labels[0].split("/")[0] for _, labels, _ in item["rows"]], pins)
                self.assertEqual(files, {item["image"]: images[0], item["faceImage"]: images[1]})
                self.assertEqual([call.args[0] for call in fetch.call_args_list],
                                 [item["doc"], item["imageUrl"], item["faceUrl"]])

    def test_orange_pilot_and_yellow_button_are_distinct(self):
        for code, color, expected in [("XB5AVB5", "Orange", "橙"), ("XB5AVB6", "Blue", "蓝"),
                                      ("XB5AA51", "Yellow", "黄"), ("XB5AA21", "Black", "黑")]:
            _, fields = se._product(page(code, color), code)
            item = se._part(code, fields)
            self.assertEqual(item["facts"]["color"], expected)
            if item["profile"] == "pilot":
                self.assertEqual(item["facts"], dict(color=expected, current_ma=18, output_v=24))

    def test_ac_pilots_have_separate_electrical_and_image_calibrations(self):
        for code, volts in (("XB5AVM3", 230), ("XB5AVG3", 110)):
            self.assertTrue(se.supports(code))
            _, fields = se._product(page(code, "Green"), code)
            item = se._part(code, fields)
            self.assertEqual(item["profile"], "pilot-ac")
            self.assertEqual(item["facts"], dict(color="绿", current_ma=14, input_v=volts))
            self.assertNotRegex(str(item), r"24 V|DC|直流|返回 0 V")
            x, y, w, h = item["crop"]
            pins = [(labels[0].split("/")[0], round(x+w*fx[0]), round(y+h*fy))
                    for fy, labels, fx in item["rows"]]
            self.assertEqual(pins, [("X1", 751, 645), ("X2", 751, 1049)])
            for changes in (dict(A_SUPPLY_VOLTAGE="24 V AC/DC at 50/60 Hz"),
                            dict(A_SUPPLY_VOLTAGE_LIMITS="19.2…30 V DC")):
                fetch = Mock(return_value=page(code, "Green", **changes))
                with self.assertRaisesRegex(ValueError, "额定电压"):
                    se.discover(code, fetch)
                fetch.assert_called_once()

    def test_requires_exact_model_drawing_electrical_data_and_photos(self):
        for code in ("XB5AVB", "XB5AA21N", "XB5AVB6?extra", None):
            self.assertFalse(se.supports(code))
        for html in (page("XB5AVB6", "Blue"), page("XB5AVB5", "Orange", front="XB5AVB6_front"),
                     page("XB5AVB5", "Orange", D_TERMINALS_DESCRIPTION_ISO_1="(13-14)NO"),
                     page("XB5AVB5", "Orange", A_SUPPLY_VOLTAGE="230 V AC"),
                     page("XB5AVB5", "Orange").replace(b"633_Dimension_40_TI", b"other")):
            fetch = Mock(return_value=html)
            with self.assertRaises(ValueError):
                se.discover("XB5AVB5", fetch)
            fetch.assert_called_once()
        wrong = (PRODUCTS/"vcmd-xb5aa42-rear.jpg").read_bytes()
        with self.assertRaisesRegex(ValueError, "螺钉"):
            se.discover("XB5AA21", Mock(side_effect=[page("XB5AA21", "Black"), wrong]))
