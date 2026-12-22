"""库存匹配、供货归属和采购缺口导出。"""
from io import BytesIO
from unittest import TestCase

from openpyxl import load_workbook

import procurement
import production
from library import blank


class ProcurementTest(TestCase):
    def test_supply_and_inventory(self):
        item = dict(order="ABC-3,5", model="Signal Input 24", brand="A", name="输入模块")
        p = dict(devices=[dict(item, tag=tag, supplier=supplier) for tag, supplier in
                          (("A1", "甲供"), ("A2", "现场自备"), ("A3", "厂购"))],
                 extras=[dict(item, qty=2, unit="件", tag="附件", supplier="厂购")],
                 stock="ABC-3,5\nSignal Input 24\nabc-3,5，2")
        row, = procurement.plan(p)["rows"]
        self.assertEqual([row[k] for k in ("demand", "owner", "site", "factory", "stock",
                                           "used", "shortage", "spare")], [5, 1, 1, 3, 4, 2, 1, 0])
        p["stock"] = "Signal Input 24\t6"
        row, = procurement.plan(p)["rows"]
        self.assertEqual((row["shortage"], row["spare"]), (0, 1))
        self.assertEqual(p["devices"][2]["supplier"], "厂购")

    def test_pending_and_unmatched(self):
        item = dict(order="", model="线槽 25", w=25, h=40, d=32)
        p = dict(devices=[item, dict(item, w=50), dict(order="X1", boundary=True)],
                 stock="线槽 25 2\nX1，2\nX1 3")
        rows = procurement.plan(p)["rows"]
        pending = [r for r in rows if r["status"] == "订货待核"]
        self.assertEqual(len(pending), 2)
        self.assertTrue(all(r["shortage"] == 1 and r["used"] == 0 for r in pending))
        self.assertEqual({r["order"]: r["stock"] for r in rows if r["status"] == "待匹配"},
                         {"X1": 5, "线槽 25": 2})

    def test_workbook(self):
        p = blank()
        p.update(devices=[], requirement="附带线束", stock="CAB-1 2",
                 extras=[dict(order="CAB-1", name="线束", qty=3, unit="套", tag="W1")])
        book = production._book(p, "物料清单")
        procurement.sheet(p, book, production._sheet)
        stream = BytesIO()
        book.save(stream)
        book = load_workbook(stream)
        page = book["采购缺口"]
        self.assertIn(p["requirement"], page["A1"].value)
        row = dict(zip(*(page.iter_rows(min_row=2, values_only=True))))
        self.assertEqual((row["订货号"], row["已有"], row["采购缺口"], row["单位"]), ("CAB-1", 2, 1, "套"))
