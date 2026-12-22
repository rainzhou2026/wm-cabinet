"""核对表格、绘图指令以及实际导出的样柜生产包。"""
from copy import deepcopy
from importlib.util import find_spec
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import MagicMock

from openpyxl import load_workbook

from appearance import catalog_parts, product, _file
from engine import analyze, validate, world
from io_fixture import opta_sample
from library import blank, device, sample, wired_sample
import production as prod


def records(sheet):
    rows = sheet.iter_rows(min_row=2, values_only=True)
    keys = next(rows)
    return [dict(zip(keys, row)) for row in rows]


class ProductionTest(unittest.TestCase):
    @unittest.skipUnless(find_spec("pypdf"), "PDF 回读测试需要 pypdf")
    def test_sample_package(self):
        from pypdf import PdfReader
        p = sample()
        with TemporaryDirectory() as tmp:
            out = Path(tmp)
            files = prod.export_package(out, p, analyze(p))
            self.assertEqual(set(files), set(prod.DRAWINGS + prod.TABLES))
            self.assertEqual(set(files), {f.name for f in out.iterdir()})
            pages = {}
            for name in prod.DRAWINGS:
                doc = PdfReader(out / name)
                pages[name] = ["".join(page.extract_text().split()) for page in doc.pages]
                for text in pages[name]:
                    self.assertIn(p["revision"], text)
                    self.assertIn(p["status"], text)
                if name == "布置与开孔图.pdf":
                    self.assertTrue(doc.pages[0]["/Resources"].get("/XObject"))
            layout = pages["布置与开孔图.pdf"]
            self.assertIn("拟真布置总览", layout[0])
            self.assertIn("Φ22", layout[2])
            lines = pages["电气与端子图.pdf"]
            self.assertTrue(all(term in lines[0] for term in
                                ("器件接线图", "A1:01", "W001", "A1:02", "W002", "A1:03", "未接待核")))
            door=next(page for page in lines if "工作台连接图/过门线" in page)
            field=next(page for page in lines if "工作台连接图/现场线" in page)
            self.assertIn("X1:03→H1:1", door)
            self.assertIn("820+20+20+150=1010", door)
            self.assertIn(f"端子见第{len(lines)}页", door)
            self.assertIn(f"第{lines.index(door)+1}页", lines[-1])
            self.assertIn("未接待核", lines[-1])
            book = load_workbook(out / "接线与线号.xlsx")
            try:
                rows = {row["线号"]: row for row in records(book["接线表"])}
                self.assertEqual(rows["W017"]["下料长(mm)"], 1010)
                for reason in ("现场段待测", "缺截面", "缺终端余量"):
                    self.assertIn(reason, field)
                    self.assertIn(reason, rows["W018"]["待核实原因"])
                self.assertEqual(records(book["裁线表"]), [])
            finally:
                book.close()

    def test_catalog_identity(self):
        p=blank()
        parts=catalog_parts()
        p["library"].extend(parts)
        validate(p)
        self.assertEqual(len(set(d["catalogId"] for d in parts)),len(parts))
        for d in parts:
            self.assertFalse(d["confirmed"])
            self.assertTrue(_file(d,None).is_file())
            self.assertTrue(product(d)["url"].startswith("https://"))
            self.assertTrue(all(0<=t["x"]<=d["w"] and 0<=t["y"]<=d["h"] for t in d["pins"]))
        cpu=next(d for d in parts if d["order"]=="6ES7214-1AG40-0XB0")
        roles={t["no"]:t["role"] for t in cpu["pins"]}
        self.assertEqual((len(roles),roles["X10.20"],roles["X11.3"],roles["X12.12"]),(35,"DI b.5","AI 1","DQ b.1"))
        opta=next(d for d in parts if d["order"]=="AFX00005")
        self.assertEqual(len(opta["pins"]),36)
        opta["model"]="替换后的器件"
        self.assertIsNone(_file(opta,None))

    def test_opta_connections(self):
        p = opta_sample()
        a = analyze(p, deepcopy(p))
        self.assertEqual(a["changes"], [])
        self.assertFalse([i for i in a["issues"] if i["level"] == "冲突"])
        idx = prod._Index(p, a)
        self.assertEqual(len(p["wires"]), 50)
        self.assertEqual(len(idx.connections), 100)
        self.assertEqual(len(idx.pins), 116)
        self.assertEqual(set(idx.connections), {k for k, (_, t) in idx.pins.items() if t["role"] != "备用"})
        peers = {}
        for w in p["wires"]:
            path = a["routes"][w["id"]]["front"]
            for side, other, end in (("from", "to", path[0]), ("to", "from", path[-1])):
                d, t = idx.pins[w[side]]
                self.assertEqual(world(d, t["x"], t["y"]), (end["x"], end["y"]))
                peers[idx.point(w[side])] = idx.point(w[other])
        self.assertEqual(peers["A1:FE"], "J0:FE")
        for tag in ("A1", "A2"):
            self.assertTrue(peers[tag + ":+1"].startswith("X1:"))
            self.assertTrue(peers[tag + ":-1"].startswith("X2:"))
        for i in range(1, 5):
            self.assertTrue(peers[f"A1:Q{i}a"].startswith("X3:"))
            self.assertTrue(peers[f"A1:Q{i}b"].startswith(f"X{i+5}:"))
            for channel in range(4*i-3, 4*i+1):
                self.assertTrue(peers[f"A2:I{channel}"].startswith(f"X{i+5}:"))
        for i in range(1, 9):
            self.assertTrue(peers[f"A2:Q{i}+"].startswith("X4:" if i <= 4 else "X5:"))
            self.assertEqual(peers[f"A2:Q{i}-"], f"A1:I{i}")

    def test_multi_wiring(self):
        p=wired_sample()
        a=analyze(p)
        self.assertFalse([i for i in a["issues"] if i["level"]=="冲突"])
        ends=[w[key] for w in p["wires"] for key in ("from","to")]
        self.assertEqual(len(set(ends)),52)
        self.assertEqual(set(ends),{t["id"] for d in p["devices"] for t in d["pins"] if t["role"]!="备用"})
        pages=prod._device_pages(prod._Index(p,a))
        board,rows,_,total,_=pages[0][0]
        self.assertEqual((board["tag"],len(rows),total),("A1",20,1))
        self.assertEqual(sum(w is not None for _,w,_ in rows),14)
        p["wires"].pop(0)
        self.assertTrue(any("未接待核" in i["reason"] and i["id"]==board["id"]
                            for i in analyze(p)["issues"]))

    def test_connections_and_revision(self):
        original = sample()
        p = deepcopy(original)
        p.update(parent="R01", revision="R02")
        lamp = next(d for d in p["devices"] if d["tag"] == "H1")
        lamp["x"] += 100
        wires = {w["no"]: w for w in p["wires"]}
        wires["W001"].update(no="001", confirmed=True, extraA=None)
        wires["W017"]["confirmed"] = True
        p["feedback"].append(dict(object=lamp["id"], text="=H1位置已核", state="已回填"))
        with TemporaryDirectory() as tmp:
            files = prod.export_tables(Path(tmp), p, analyze(p, original))
            self.assertEqual(set(files), {item.name for item in Path(tmp).iterdir()})
            self.assertEqual(len(files), 3)
            b = load_workbook(Path(tmp) / "接线与线号.xlsx")
            self.assertIn("R02", b["接线表"]["A1"].value)
            self.assertIn("草稿", b["接线表"]["A1"].value)
            rows = records(b["接线表"])
            self.assertEqual(len(rows), len(wires))
            self.assertEqual(len(records(b["线号管打印表"])), 2*len(rows))
            self.assertIsNotNone(b["端子表"].auto_filter.ref)
            pins = records(b["端子表"])
            self.assertIn("001", {r["端子号"] for r in pins})
            self.assertEqual({(r["导线ID"], r["端点ID"]) for r in pins if r["导线ID"]},
                             {(r["导线ID"], r[k]) for r in rows for k in ("起点ID", "终点ID")})
            by_no = {row["线号"]: row for row in rows}
            self.assertIsNone(by_no["001"]["下料长(mm)"])
            self.assertEqual(by_no["W018"]["芯号"], "01")
            self.assertIsNone(by_no["W018"]["路径长(mm)"])
            self.assertEqual(by_no["W017"]["起点"], "X1:03")
            self.assertEqual(by_no["W017"]["终点"], "H1:1")
            self.assertEqual([(r["线号"], r["下料长(mm)"]) for r in records(b["裁线表"])],
                             [("W017", 1110)])
            b.close()
            b = load_workbook(Path(tmp) / "变更与实装.xlsx")
            diff = records(b["版本差异"])
            self.assertTrue(any(r["对象ID"] == wires["W017"]["id"] and float(r["原值"]) == 1010
                                and float(r["新值"]) == 1110 for r in diff if "下料长" in r["变更项"]))
            self.assertEqual(b["厂方反馈"]["B3"].data_type, "s")
            self.assertEqual(b["厂方反馈"]["B3"].value, "=H1位置已核")
            b.close()

    def test_supplier_split(self):
        p = blank()
        for i in range(5):
            part = device("board", f"A{i+1}", "控制板", i*80, 0, 70, 20, 10)
            part.update(order="001", supplier="甲供" if i < 2 else "厂购")
            p["devices"].append(part)
        with TemporaryDirectory() as tmp:
            prod.export_tables(Path(tmp), p, analyze(p))
            b = load_workbook(Path(tmp) / "物料清单.xlsx")
            rows = records(b["物料清单"])
            self.assertEqual(len(rows), 2)
            self.assertEqual({row["订货号"] for row in rows}, {"001"})
            self.assertEqual(sum(row["数量"] for row in rows), 5)
            self.assertEqual(sum(row["厂购量"] for row in rows), 3)
            self.assertEqual(records(b["甲供"])[0]["数量"], 2)
            self.assertEqual(records(b["厂购"])[0]["数量"], 3)
            b.close()

    def test_drawing_instructions(self):
        p = sample()
        idx = prod._Index(p, analyze(p))
        for draw, minimum, expected in ((prod._layout, 2, ("安装板", "柜门", "Φ22")),
                                        (prod._electrical, 4, ("工作台连接", "W017", "外侧", "见第", "EPLAN")),
                                        (prod._manifest, 1, prod.TABLES + prod.DRAWINGS)):
            c = MagicMock(spec=prod.canvas.Canvas)
            doc = prod._Drawing(c, idx, "样柜")
            draw(doc)
            self.assertGreaterEqual(doc.number, minimum)
            text = "".join(call.args[2] for call in c.drawString.call_args_list)
            for detail in expected:
                self.assertIn(detail, text)
            c.save.assert_not_called()
        part = device("board", "A1", "控制板", 10, 20, 80, 40, 5)
        part.update(rotation=90, holes=[dict(x=5, y=10, d=4)], cutout=dict(x=20, y=10, w=30, h=10))
        details = " ".join(prod._features(part))
        self.assertIn("(40, 25)", details)
        self.assertIn("(35, 55)", details)
        self.assertIn("10 × 30", details)
