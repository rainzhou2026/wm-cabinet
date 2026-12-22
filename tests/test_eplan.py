"""T08 仅断言本机可观察的交接行为，不替代 EPLAN 实测。"""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from engine import analyze
from eplan import prepare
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
