"""配柜预览、采购抵扣与工程隔离。"""
from pathlib import Path
from tempfile import TemporaryDirectory
import os
import unittest

from configurator import configure
from server import Storage


class ConfiguratorTest(unittest.TestCase):
    def test_voice_inventory(self):
        requirement = "单轴音圈电机振动台，单相 230 V 输入 24 V 控制，ABZ 光栅反馈。"
        stock = "ESCON 50/5 1\n3044076 12\n未知模块 2"
        result = configure(requirement, stock)
        p = result["p"]
        self.assertEqual((p["requirement"], p["stock"], p["fixture"]), (requirement, stock, "voice"))
        self.assertEqual(len(p["wires"]), len(result["analysis"]["routes"]))
        rows = {r["order"]: r for r in result["procurement"]["rows"]}
        self.assertEqual(rows["409510"]["shortage"], 0)
        self.assertEqual(rows["3044076"]["shortage"], rows["3044076"]["demand"] - 12)
        self.assertEqual(rows["未知模块"]["status"], "待匹配")
        self.assertIn("负载", result["checks"])

    def test_preview_and_save_separate_project(self):
        path = Path(os.environ.get("CODEX_HOME") or Path.home()/".codex")/"task-tmp"/"voice-cabinet"/"config"
        created = not path.exists()
        path.mkdir(parents=True, exist_ok=True)
        if created:
            self.addCleanup(path.rmdir)
        with TemporaryDirectory(dir=path) as tmp:
            store = Storage(Path(tmp))
            original = store.action("new", {"sample": "opta"})["p"]
            store.save(original)
            payload = {"requirement": "Opta 数字量回读，外供 24 V 直流", "stock": "AFX00003 1"}
            result = store.action("configure", payload)
            self.assertEqual(len(store.index()), 1)
            p = result["p"]
            self.assertEqual((p["fixture"], p["status"], p["parent"]), ("opta-io", "草稿", ""))
            self.assertNotEqual(p["number"], original["number"])
            self.assertNotEqual(p["id"], original["id"])
            self.assertFalse(next(r for r in result["procurement"]["rows"] if r["order"] == "AFX00003")["shortage"])
            store.save(p)
            self.assertEqual(store.load(p["id"], p["revision"])[0], p)
            self.assertEqual(store.load(original["id"], original["revision"])[0], original)

    def test_unsupported_requests(self):
        for text in ("", "普通控制柜", "三相 380V 音圈", "双轴音圈", "3 轴 VCM",
                     "两台音圈电机", "Opta + 音圈", "Opta 回读柜 220 V", "单轴音圈 行程 10 mm",
                     "音圈 48 V", "音圈输入 24 V DC", "Opta 回读，32 路数字量输入",
                     "音圈去掉光栅", "音圈且带安全急停", "Opta 接步进电机"):
            with self.subTest(text=text), self.assertRaises(ValueError):
                configure(text, "AFX00003 1")
        with self.assertRaises(ValueError):
            configure("单轴音圈", "3044076 0")
