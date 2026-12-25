"""T08 仅断言本机可观察的交接行为，不替代 EPLAN 实测。"""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from engine import analyze, validate
from eplan import build_project_from_eplan, detect_eplan29, prepare
from library import sample


class HandoffTest(unittest.TestCase):
    def test_offline_job_and_identity(self):
        p = sample()
        data = analyze(p)
        with TemporaryDirectory() as tmp:
            result = prepare(Path(tmp), p, data)
            self.assertIn("未生成原生工程", result["status"])
            self.assertEqual([file.name for file in Path(tmp).iterdir()], ["job.json"])
            job = json.loads((Path(tmp) / "job.json").read_text(encoding="utf-8"))
            self.assertEqual(job["project"], p)
            self.assertEqual(job["preflight"], result)
            self.assertEqual({page["name"] for page in job["pages"]}, {"驱动", "电源", "外部接口", "反馈"})
            self.assertTrue(any("U1" in item and "驱动" in item and ".ema" in item for item in result["missing"]))
            links = {w["no"]: w for w in job["links"]}
            self.assertEqual(len(links), len(p["wires"]))
            self.assertTrue(all(w["nativeMm"] is None for w in links.values()))
            self.assertEqual(links["W017"]["cutMm"], 1010)
            self.assertIsNone(links["W018"]["workbenchMm"])
            internal = job["endpoints"][links["W016"]["target"]]
            external = job["endpoints"][links["W018"]["source"]]
            self.assertEqual(internal["no"], external["no"])
            self.assertEqual(internal["deviceId"], external["deviceId"])
            self.assertEqual((internal["side"], external["side"]), ("内侧", "外侧"))
            by_id = {row["id"]: row for row in job["layout"]}
            parts = {d["tag"]: d for d in p["devices"]}
            self.assertNotIn(parts["M1"]["id"], by_id)
            self.assertEqual(by_id[parts["H1"]["id"]]["z"], p["depth"])
            vertical = parts["D1"]
            placement = by_id[vertical["id"]]
            self.assertEqual(placement["barLength"], vertical["h"])
            self.assertEqual(placement["angle"], -90)
            self.assertEqual(placement["x"], vertical["x"] + vertical["w"])
            self.assertEqual(placement["y"], p["panel"]["h"] - vertical["y"])

    def test_missing_contact_not_remapped(self):
        p = sample()
        w = next(w for w in p["wires"] if w["no"] == "W017")
        w["to"] = "missing-endpoint"
        with TemporaryDirectory() as tmp:
            result = prepare(Path(tmp), p, analyze(p))
            self.assertTrue(any("W017" in s and "missing-endpoint" in s for s in result["missing"]))
            job = json.loads((Path(tmp) / "job.json").read_text(encoding="utf-8"))
            self.assertNotIn("missing-endpoint", job["endpoints"])
            self.assertEqual(next(l for l in job["links"] if l["id"] == w["id"])["target"], "missing-endpoint")

    def test_eplan29_detect_and_import_conversion(self):
        env = detect_eplan29()
        self.assertIn("2.9 SP1", env["supportedVersion"])
        raw = {
            "eplanVersion": "2.9.4.14642",
            "projectName": "DemoP8",
            "sourceFile": r"D:\EPLAN\Data\项目\DemoP8.elk",
            "devices": [
                {
                    "tag": "QF1",
                    "kind": "device",
                    "partNr": "A9F74210",
                    "order": "A9F74210",
                    "model": "iC65N 2P C10A",
                    "description": "主断路器",
                    "sheet": "电源",
                    "page": "1",
                    "pins": [{"no": "1", "layer": "1", "side": ""}, {"no": "2", "layer": "1", "side": ""}],
                },
                {
                    "tag": "X1",
                    "kind": "terminal",
                    "partNr": "3044089",
                    "order": "3044089",
                    "model": "UT 2,5 BU",
                    "description": "端子排",
                    "sheet": "外部接口",
                    "page": "2",
                    "pins": [
                        {"no": "1", "layer": "1", "side": "内侧"},
                        {"no": "1", "layer": "1", "side": "外侧"},
                    ],
                },
            ],
            "wires": [
                {
                    "no": "L101",
                    "area": "1.5",
                    "color": "棕",
                    "fromTag": "QF1",
                    "fromPin": "2",
                    "fromLayer": "1",
                    "fromSide": "",
                    "toTag": "X1",
                    "toPin": "1",
                    "toLayer": "1",
                    "toSide": "内侧",
                }
            ],
        }
        p = build_project_from_eplan(raw)
        validate(p)
        a = analyze(p)
        self.assertEqual(p["title"], "DemoP8")
        tags = {d["tag"] for d in p["devices"]}
        self.assertTrue({"QF1", "X1"}.issubset(tags))
        self.assertEqual(len(p["wires"]), 1)
        self.assertEqual(p["wires"][0]["no"], "L101")
        self.assertIn(p["wires"][0]["id"], a["routes"])
