"""T08 仅断言本机可观察的交接行为，不替代 EPLAN 实测。"""
import json
from pathlib import Path
from subprocess import CompletedProcess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from engine import analyze, validate
from eplan import build_project_from_eplan, detect_eplan29, export_native, import_native, prepare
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
        route = a["routes"][p["wires"][0]["id"]]
        self.assertGreater(route["length"], 0)
        self.assertIsNone(route["cut"])  # 余量未填，不能给出下料值
        self.assertIn(next(d["id"] for d in p["devices"] if d["name"] == "跨排竖槽"), route["path"])

    def test_import_unresolved_pins_and_unknown_specs(self):
        raw = dict(devices=[
            dict(tag="K1", pins=[dict(no="A1")]),
            dict(tag="X1", kind="terminal", pins=[
                dict(no="3", layer="2", side="内侧"), dict(no="3", layer="2", side="外侧")]),
        ], wires=[
            dict(no="W1", fromTag="K1", fromPin="A1", toTag="X1", toPin="3", toLayer="2"),
            dict(no="W2", fromTag="K1", fromPin="A1", toTag="X1", toPin="3", toLayer="1", toSide="内侧"),
            dict(no="W3", fromTag="K1", fromPin="A1", toTag="X1", toPin="3", toLayer="2", toSide="外侧"),
        ])
        p = build_project_from_eplan(raw)
        validate(p)
        a = analyze(p)
        wires = p["wires"]
        self.assertEqual([w["to"] for w in wires], ["", "", p["devices"][-1]["pins"][1]["id"]])
        for wire in wires[:2]:
            self.assertIn("待核对", wire["note"])
            self.assertIsNone(a["routes"][wire["id"]]["cut"])
        for wire in wires:
            self.assertEqual((wire["area"], wire["color"], wire["material"]), (None, "", ""))

    def test_import_expands_panel(self):
        raw = {"devices": [dict(tag=f"K{i}", pins=[dict(no=str(j)) for j in range(10)]) for i in range(26)]}
        raw["wires"] = [dict(no="W1", fromTag="K0", fromPin="0", toTag="K25", toPin="9")]
        p = build_project_from_eplan(raw)
        validate(p)
        self.assertGreater(p["panel"]["h"], 600)
        a = analyze(p)
        self.assertFalse(any("重叠" in issue["reason"] or "越界" in issue["reason"] for issue in a["issues"]))
        self.assertGreater(a["routes"][p["wires"][0]["id"]]["length"], 0)

    def test_native_unavailable_preserves_job(self):
        p = sample()
        with TemporaryDirectory() as tmp, patch("eplan.detect_eplan29", return_value=dict(variantBin="", defaultTemplate="")):
            result = export_native(Path(tmp), p, analyze(p))
            self.assertFalse(result["native"]["ok"])
            self.assertIn(result["native"]["error"], result["missing"])
            self.assertEqual(result["files"], ["job.json"])
            self.assertTrue((Path(tmp) / "job.json").is_file())

    @patch("eplan.sys.platform", "win32")
    @patch("eplan.detect_eplan29")
    @patch("eplan._run")
    def test_native_protocol_with_fixture(self, run, detect):
        # 用适配器报告样本验证命令参数、中文路径、失败报告与部分成功，不调用商业软件。
        with TemporaryDirectory() as tmp:
            root = Path(tmp) / "测试 工程"
            root.mkdir()
            (root / "W3u.exe").touch()
            source, tpl = root / "柜体.zw1", root / "模板.zw9"
            source.touch()
            tpl.touch()
            detect.return_value = dict(variantBin=str(root), adapterReady=True,
                                       adapterExe="adapter.exe", defaultTemplate=str(tpl))

            def fixture(cmd, timeout):
                self.assertEqual(cmd[2], str(root))
                if cmd[1] == "import":
                    self.assertEqual(cmd[3], str(source))
                    report = Path(cmd[4])
                    report.write_text(json.dumps(dict(projectName="测试", devices=[dict(tag="Q1")])), "utf-8-sig")
                    return CompletedProcess(cmd, 0, str(report), "")
                self.assertEqual(cmd[1], "export")
                self.assertEqual(cmd[3:5], [str(tpl), str(root)])
                dest = Path(cmd[6]) / "原生"
                dest.mkdir()
                report = dest / "result.json"
                backup = dest / "Cabinet.zw1"
                backup.write_bytes(b"fixture")
                report.write_text(json.dumps(dict(status="三维布线未完成", files=[str(backup), str(source)])), "utf-8")
                return CompletedProcess(cmd, 3, "debug\n" + str(report) + "\r\n", "")

            run.side_effect = fixture
            data = import_native(str(source), root / "导入")
            self.assertEqual(data["project"]["title"], "测试")
            p = sample()
            result = export_native(root, p, analyze(p), macro_root=str(root))
            self.assertTrue(result["native"]["ok"])
            self.assertEqual(result["status"], "三维布线未完成")
            self.assertEqual(result["files"], ["job.json", "原生/result.json", "原生/Cabinet.zw1"])
            run.side_effect = None
            run.return_value = CompletedProcess([], 0, "", "")
            out = root / "无报告"
            out.mkdir()
            self.assertFalse(export_native(out, p, analyze(p), macro_root=str(root))["native"]["ok"])
