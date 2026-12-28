"""从同一工程快照及其分析结果输出配盘资料。原生 EPLAN 工程由独立适配器负责。"""
from collections import defaultdict
from functools import lru_cache
from itertools import groupby
from math import ceil, hypot
from pathlib import Path
import re
from unicodedata import east_asian_width

from openpyxl import Workbook
from openpyxl.cell.rich_text import CellRichText, TextBlock
from openpyxl.cell.text import InlineFont
from openpyxl.styles import Alignment, Border, Font, Side
from openpyxl.utils import get_column_letter
from reportlab.lib.pagesizes import A3, landscape
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.cidfonts import UnicodeCIDFont
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

if __package__:
    from .mounting import purchase_parts
    from .appearance import picture, product
    from .engine import bounds, size, world, door_split, door_leaf, hinge_at
else:
    from mounting import purchase_parts
    from appearance import picture, product
    from engine import bounds, size, world, door_split, door_leaf, hinge_at

TABLES = ("接线与线号.xlsx", "物料清单.xlsx", "变更与实装.xlsx")
DRAWINGS = ("发图清单.pdf", "布置与开孔图.pdf", "电气与端子图.pdf")
SUPPLIERS = ("甲供", "厂购", "现场自备")
WIRE_TYPES = ("柜内线", "过门线", "现场线")
PENDING = "待核实"
FONT_RUNS = re.compile(r"[\x00-\x7f]+|[^\x00-\x7f]+")


def _join(values):
    return "、".join(dict.fromkeys(str(v) for v in values if v))


def _num(n):
    return f"{n:.3f}".rstrip("0").rstrip(".") if n is not None else PENDING


class _Index:
    """按稳定 ID 关联接点、接线及端子表。只在输出时转换成位号。"""
    def __init__(self, project, analysis, asset_root=None):
        self.root = asset_root
        self.p = project
        self.a = analysis
        self.audit = analysis.get("audit", {})
        self.matches = self.audit.get("devices", {})
        self.patterns = self.audit.get("patterns", {})
        self.wire_matches = self.audit.get("wires", {})
        self.bundles = self.audit.get("bundles", {})
        self.sites = self.audit.get("sites", [])
        self.awaiting = defaultdict(list)
        for site in self.sites:
            if not site["done"]:
                for wire_id in site["wireIds"]:
                    self.awaiting[wire_id].append(site["title"])
        self.devices = {d["id"]: d for d in project["devices"]}
        self.pins = {pin["id"]: (d, pin) for d in project["devices"] for pin in d["pins"]}
        self.labels = {i: d["tag"] for i, d in self.devices.items()}
        self.labels[project["id"]] = project["cabinet"]
        self.labels.update({i: d["tag"] + ":" + pin["no"] for i, (d, pin) in self.pins.items()})
        self.wires = {w["id"]: w for w in project["wires"]}
        self.labels.update({i: w["no"] for i, w in self.wires.items()})
        self.connections = defaultdict(list)
        for wire in project["wires"]:
            for end, other in (("from", "to"), ("to", "from")):
                self.connections[wire[end]].append((wire, wire[other]))

    def point(self, pin_id):
        if pin_id not in self.pins:
            return f"缺失接点 {pin_id}"
        return self.labels[pin_id]

    def side(self, pin_id):
        if pin_id not in self.pins:
            return PENDING
        pin = self.pins[pin_id][1]
        return f"{pin['layer'] or PENDING} 层 {pin['side'] or PENDING}"

    def names(self, ids):
        return _join(self.labels.get(i, i) for i in ids)

    def terminals(self, strips_only=False):
        for pin_id, (d, pin) in self.pins.items():
            if not strips_only or d["kind"] == "terminal":
                for wire, other in self.connections[pin_id] or [(None, "")]:
                    yield d, pin, wire, other

    def affected(self, obj):
        if obj in self.devices:
            pins = [pin["id"] for pin in self.devices[obj]["pins"]]
            wires = [w["no"] for i in pins for w, _ in self.connections[i]]
            if self.devices[obj]["kind"] == "duct":
                wires.extend(self.wires[i]["no"] for i, r in self.a["routes"].items() if obj in r["path"])
                wires.extend(self.wires[i["id"]]["no"] for i in self.a["issues"]
                             if obj in i["related"] and i["id"] in self.wires)
            return _join(wires)
        if obj in self.pins:
            return _join(w["no"] for w, _ in self.connections[obj])
        return self.wires[obj]["no"] if obj in self.wires else ""

    def unwired(self):
        for d, pin, wire, _ in self.terminals():
            if not wire:
                yield d, pin

    def device_status(self, d):
        if d["id"] in self.matches:
            return "自动匹配"
        if d["id"] in self.audit.get("boundaries", ()):
            return "现场接口"
        return "已核对" if d["confirmed"] else PENDING

    def factory(self, wire):
        return self.wire_matches.get(wire["id"], {}).get("factory", False) or wire["material"] == "原厂预制线"

    def length_state(self, wire):
        if self.factory(wire):
            return "预制线整根选购"
        if self.multicore(wire):
            return "按整缆裁切" if wire["cable"] in self.bundles else "整缆路径待核"
        if self.can_cut(wire):
            return "已核对"
        return "待测" if self.a["routes"][wire["id"]]["cut"] is None else "估算"

    def area_label(self, wire):
        if wire["area"]:
            return _num(wire["area"]) + " mm²"
        return "原厂整插头" if self.factory(wire) else "截面待核实"

    def pending(self, wire):
        """把裁线准入与原因放在一起，保证清单、图纸和各工作表一致。"""
        route = self.a["routes"][wire["id"]]
        reasons = [route["reason"], *self.awaiting.get(wire["id"], ())]
        factory = self.factory(wire)
        if not wire["confirmed"] and wire["id"] not in self.wire_matches:
            reasons.append("线材和工艺未核对")
        for key, name in (("area", "截面"), ("material", "线材"), ("color", "颜色"), ("stage", "工序")):
            if not wire[key] and not (key == "area" and factory):
                reasons.append("缺" + name)
        for key, name in (("extraA", "起端余量"), ("extraB", "终端余量")):
            if wire[key] is None and not factory:
                reasons.append("缺" + name)
        if route["type"] == "过门线" and not wire["included"] and wire["slack"] is None:
            reasons.append("缺过门活动余量")
        if route["type"] == "现场线" and not wire.get("fieldLength"):
            reasons.append("现场段待测")
        involved = {wire["id"], wire["from"], wire["to"]}
        involved.update(self.pins[wire[k]][0]["id"] for k in ("from", "to") if wire[k] in self.pins)
        for issue in self.a["issues"]:
            if issue["level"] == "冲突" and not involved.isdisjoint((issue["id"], *issue["related"])):
                reasons.append(issue["reason"])
        if wire["from"] not in self.pins or wire["to"] not in self.pins:
            reasons.append("缺端点")
        return _join(reasons) or ("下料长待测" if route["cut"] is None and not factory else "")

    def multicore(self, wire):
        return wire["cable"] in self.bundles or (wire["cable"].endswith("-CN1") and self.p.get("axisType")=="servo")

    def can_cut(self, wire):
        return not self.factory(wire) and not self.multicore(wire) and not self.pending(wire)


_EDGE = Side(style="thin", color="000000")
_BORDER = Border(left=_EDGE, right=_EDGE, top=_EDGE, bottom=_EDGE)


def _width(value):
    return max(sum(2 if east_asian_width(c) in "WFA" else 1 for c in line)
               for line in str(value).split("\n"))


def _book(p, title):
    book = Workbook()
    book.remove(book.active)
    book.properties.title = f"{p['number']} · {p['cabinet']} · {p['revision']} · {title}"
    book.properties.subject = f"{p['title']}　{p['date']}　{p['status']}　核对人 {p['reviewer'] or '未签核'}"
    book.properties.creator = "电控柜设计工作台"
    return book


def _sheet(book, title, headers, rows, note=""):
    sheet = book.create_sheet(title)
    headers = headers.split()
    sheet.append([book.properties.title + "　" + book.properties.subject + ("　" + note if note else "")])
    sheet.append(headers)
    entry_widths = {"厂方反馈": 44, "登记对象": 35, "变更项": 22, "原值": 20, "新值": 20}
    widths = [max(entry_widths.get(h, 8), _width(h) + 5) for h in headers]
    for row in rows:
        sheet.append(row)
        for i, value in enumerate(row):
            if value is not None:
                widths[i] = max(widths[i], min(48, _width(value) + 3))
    # 版本和状态在首屏可见，右侧的稳定 ID 不参与纸质版排版。
    end = next((i for i, name in enumerate(headers) if name.endswith("ID")), len(headers))
    title_end = min(end, 10)
    sheet.merge_cells(start_row=1, start_column=1, end_row=1, end_column=title_end)
    for i, width in enumerate(widths, 1):
        sheet.column_dimensions[get_column_letter(i)].width = width
    for cells in sheet:
        r = cells[0].row
        lines = 1
        for i, cell in enumerate(cells):
            if r == 1 and i:
                break
            val = cell.value
            text = "" if val is None else str(val)
            width = sum(widths[:title_end]) * .74 if r == 1 else widths[i]
            lines = max(lines, sum(max(1, ceil(_width(line) / (width - 2))) for line in text.split("\n")))
            cell.border = _BORDER
            cell.alignment = Alignment(horizontal="left" if _width(text) > 20 else "center",
                                       vertical="center", wrap_text=True)
            size = 13 if r == 1 else 11
            cell.font = Font(name="Times New Roman" if text.isascii() else "SimSun",
                             size=size, bold=r <= 2, color="000000")
            if isinstance(val, str):
                # 外部编号和备注一律是文字，包括前导零、等号及 Excel 错误码。
                if r > 2 and headers[i].endswith("网址") and val.startswith("https://"):
                    cell.hyperlink = val
                if not val.isascii() and any(c.isascii() and c.isalnum() for c in val):
                    cell.value = CellRichText([
                        TextBlock(InlineFont(rFont="Times New Roman" if s.isascii() else "SimSun",
                                             sz=size, b=r <= 2, color="000000"), s)
                        for s in FONT_RUNS.findall(val)])
                cell.data_type = "s"
                cell.number_format = "@"
        sheet.row_dimensions[r].height = min(405, 8 + (20 if r <= 2 else 16) * lines)
    sheet.freeze_panes = "B3"
    sheet.auto_filter.ref = f"A2:{sheet.cell(sheet.max_row, len(headers)).coordinate}"
    sheet.sheet_view.showGridLines = False
    sheet.print_title_rows = "1:2"
    # 工程 ID 留在电子表中用于对账，纸质表优先保留作业所需列。
    sheet.print_area = f"A1:{get_column_letter(end)}{sheet.max_row}"
    sheet.sheet_properties.pageSetUpPr.fitToPage = True
    sheet.page_setup.orientation = "landscape"
    sheet.page_setup.paperSize = sheet.PAPERSIZE_A3
    sheet.page_setup.fitToWidth = 1
    sheet.page_setup.fitToHeight = 0
    sheet.oddFooter.center.text = "&A    &P / &N"


def _unused(pin):
    return pin['role'] if pin['role'] in ('备用','本配置不接','现场接口') else '未接待核'


def _bridge_sheet(idx, book):
    if idx.p.get("bridges"):
        _sheet(book, "桥接片", "桥接组 订货号 位数 相邻端子", (
            [b["label"], b["order"], len(b["ids"]), idx.names(b["ids"])] for b in idx.p["bridges"]),
            "按相邻端子安装固定桥接件。单片 UT 上下贯通，XPE 通过接地导轨相连。")


def _wire_evidence(idx, w):
    item = idx.wire_matches.get(w["id"], {})
    ends = []
    for key, text in zip(("from", "to"), item.get("ends", (PENDING, PENDING))):
        ends.append(text.removeprefix(idx.point(w[key]) + " · "))
    detail = item.get("detail", "")
    gauge = re.search(r"AWG\s*\d+", w["material"] + " " + detail)
    spec = gauge[0] if gauge else idx.area_label(w)
    status = "自动匹配" if item else "已核对" if w["confirmed"] else PENDING
    return [spec, *ends, status, detail]


_WIRE_EVIDENCE = "线规 起端端接工艺 终端端接工艺 资料状态 线规核对依据 "


def _bundle_sheet(idx, book):
    if not idx.bundles:
        return
    rows = []
    for code, info in idx.bundles.items():
        wires = [idx.wires[i] for i in info["wires"]]
        pending = _join(idx.pending(w) for w in wires)
        rows.append([code, wires[0]["material"], len(wires), 1, None if pending else info["cut"],
                     " → ".join(idx.labels[i] for i in info["path"]), info["upstream"],
                     "、".join(w["no"] for w in wires), pending or "双端接地，驱动端接金属屏蔽壳"])
    _sheet(book, "整缆裁切", "电缆号 线材 芯数 根数 整缆下料(mm) 经过线槽 转接前最长段(mm) 所含线号 端接或待核原因", rows,
           "每轴用一根五对总屏蔽双绞线。取共槽各芯含端接余量的最大长度，向上取整到 10 mm。转接前段另计。")


def _wiring(idx):
    book = _book(idx.p, "接线与线号")
    connections, cuts, tubes, pins = [], [], [], []
    for w in idx.p["wires"]:
        a, b = idx.point(w["from"]), idx.point(w["to"])
        r = idx.a["routes"][w["id"]]
        ready = idx.can_cut(w)
        state = idx.length_state(w)
        basics = [w["no"], a, b, idx.side(w["from"]), idx.side(w["to"]), w["signal"], r["type"], w["stage"], w["material"],
                  w["color"], w["area"], w["bundle"], w["cable"], w["core"], w["note"]]
        lengths = [r["length"], w.get("fieldLength"), w["extraA"], w["extraB"], w["slack"],
                   "是" if w["included"] else "否", None if idx.factory(w) or idx.multicore(w) else r["cut"]]
        evidence = _wire_evidence(idx, w) if idx.wire_matches else []
        connections.append(basics + lengths + [state, idx.pending(w), "是" if w["locked"] else "否",
                                                " → ".join(idx.labels.get(i, i) for i in r["path"]),
                                                w.get("outerDiameter"), *evidence, w["from"], w["to"], w["id"]])
        if ready:
            cuts.append(basics + lengths + [w["id"]])
        for side, this, other, pid in (("起端", a, b, w["from"]), ("终端", b, a, w["to"])):
            tubes.append([w["no"], side, this, idx.side(pid), other, w["bundle"], w["stage"], state, pid, w["id"]])
    for d, pin, w, other in idx.terminals():
        pins.append([d["tag"], pin["no"], pin["layer"], pin["side"], pin["role"], d["circuit"],
                     w["no"] if w else "", idx.point(other) if w else "", w["cable"] if w else "",
                     w["core"] if w else "", len(idx.connections[pin["id"]]), pin["capacity"],
                     pin["direction"], pin["source"], "已接" if w else (_unused(pin)),
                     idx.side(other) if w else "", pin["id"], d["id"], w["id"] if w else "", other])
    head = ("线号 起点 终点 起点层及侧别 终点层及侧别 信号 类别 工序 线材 颜色 截面(mm²) 线束 电缆号 芯号 屏蔽与端接说明 "
            "路径长(mm) 现场段实测(mm) 起端余量(mm) 终端余量(mm) 活动余量(mm) 路径已含活动环 下料长(mm) ")
    _sheet(book, "接线表", head + "长度状态 待核实原因 路径锁定 经过节点 绝缘外径(mm) "
           + (_WIRE_EVIDENCE if idx.wire_matches else "") + "起点ID 终点ID 导线ID", connections)
    _sheet(book, "端子表", "位号 端子号 层号 内外侧 角色 回路 线号 对端 电缆号 芯号 已接数 容量 出线方向 依据 接线状态 对端层及侧别 端点ID 器件ID 导线ID 对端ID", pins)
    _bridge_sheet(idx, book)
    _sheet(book, "裁线表", head + "导线ID", cuts,
           f"已核对 {len(cuts)} 根，未列入 {len(connections)-len(cuts)} 根。原因见接线表。")
    _sheet(book, "线号管打印表", "线号 端别 本端 层及侧别 对端 线束 工序 长度状态 本端ID 导线ID", tubes)
    _bundle_sheet(idx, book)
    return book


def _bom(idx):
    book = _book(idx.p, "物料清单")
    groups = defaultdict(list)
    devices,extras=purchase_parts(idx.p)
    for d in devices:
        if d.get("boundary"):
            continue
        dims = " × ".join(_num(d[key]) for key in ("w", "h", "d"))
        # 没有订货号时避免仅按包络误合并不同零件。
        key = (d["supplier"] or PENDING, d["order"], d["model"], d["brand"], dims,
               "" if d["order"] else d["name"])
        groups[key].append(d)
    rows = []
    for (supplier, order, model, brand, dims, _), items in sorted(groups.items()):
        states = {idx.device_status(i) for i in items}
        state = PENDING if PENDING in states else "自动匹配" if states == {"自动匹配"} else "已核对"
        rows.append([supplier, order or PENDING, brand or PENDING, _join(i["name"] for i in items),
                     model or PENDING, dims, len(items), "件", len(items) if supplier == "厂购" else 0,
                     "、".join(i["tag"] for i in items), state,
                     _join(i["source"] for i in items), _join(i["id"] for i in items)])
    matched_tags = {idx.labels[k] for k in idx.patterns}
    factory = {w["cable"] for w in idx.wires.values() if idx.wire_matches.get(w["id"], {}).get("factory")}
    accessories = idx.audit.get("accessories", {})
    wire_supplier = PENDING
    cable_suppliers = {}
    for v in extras:
        basis = accessories.get(v["order"])
        auto = basis or v["tag"] in factory or (v.get("bars") and all(
            cut["tag"] in matched_tags for bar in v["bars"] for cut in bar))
        state = "自动匹配" if auto else PENDING
        if idx.sites and v["tag"] in ("C01","BP1","W01") and not v["order"]:
            state = "按现场配套"
            if "配线" in v["name"]:
                wire_supplier = v["supplier"] or PENDING
        if idx.sites and v["tag"] in factory:
            cable_suppliers[v["tag"]] = v["supplier"] or PENDING
        rows.append([v["supplier"],v["order"] or ("—" if state == "按现场配套" else PENDING),
                     v["brand"],v["name"],v["model"],"",v["qty"],v["unit"],
                     v["qty"] if v["supplier"]=="厂购" else 0,v["tag"],state,
                     "\n".join(dict.fromkeys(s for s in (v["note"], basis) if s)),""])
    head = "供货方 订货号 品牌 名称 规格型号 宽×高×深(mm) 数量 单位 厂购量 对应位号 资料状态 依据 器件ID"
    _sheet(book, "物料清单", head, rows)
    for supplier in SUPPLIERS:
        _sheet(book, supplier, head, (row for row in rows if row[0] == supplier))
    unknown = [row for row in rows if row[0] not in SUPPLIERS]
    if unknown:
        _sheet(book, "供货方待核实", head, unknown)
    # 有共同护套的芯线单独列入整缆表。
    materials = defaultdict(list)
    for wire in idx.wires.values():
        if wire["cable"] in idx.bundles:
            continue
        key = (wire["cable"], wire["material"], wire["color"], wire["area"])
        materials[key].append(wire)
    rows = []
    for (cable, material, color, area), wires in materials.items():
        lengths = [idx.a["routes"][w["id"]]["cut"] for w in wires if idx.can_cut(w)]
        wait = sum(bool(idx.pending(w)) for w in wires)
        supplier = cable_suppliers.get(cable, PENDING) if any(idx.factory(w) for w in wires) else wire_supplier
        rows.append([supplier, material or PENDING, color or PENDING, area, cable,
                     _join(w["core"] for w in wires), len(wires), wait,
                     None if cable or not lengths else round(sum(lengths), 3),
                     "原厂预制线整根选购，核量柜外段" if cable in factory else
                     "整缆长度另核，勿逐芯累加" if cable else "只合计已核对的裁线长度",
                     "、".join(w["no"] for w in wires)])
    _sheet(book, "线材统计", "供货方 线材 颜色 截面(mm²) 电缆号 芯号 导线数 长度待核数 已核下料合计(mm) 统计口径 线号", rows)
    _bundle_sheet(idx, book)
    if __package__:
        from .procurement import sheet
    else:
        from procurement import sheet
    sheet(idx.p, book, _sheet)
    if idx.p.get("requirement"):
        if __package__:
            from . import hardware,procurement
        else:
            import hardware,procurement
        items,_=hardware.inventory(idx.p.get("stock",""))
        notes=idx.p.get("selectionNotes",{})
        verdicts=hardware.assess(items,procurement.plan(idx.p),notes)
        if verdicts:
            _sheet(book,"硬件适用性","型号 库存 品牌 名称 配柜判定 依据",
                   ([r[k] for k in ("code","qty","brand","name","status","reason")] for r in verdicts))
        online={r.get("model"):r for r in idx.p.get("manualResults",[]) if isinstance(r,dict)}
        manuals=[]
        for row in hardware.manuals(items,idx.p,idx.audit):
            r=online.get(row["code"],{})
            manuals.append([row["code"],row["brand"],row["name"],row["basis"],row["doc"],
                            "复用原厂核对结果" if row.get("reused") else "已比对型号" if r.get("verified") else "原厂档案已入库" if row.get("localKey") else "未核实",r.get("evidence",""),
                            r.get("fit",""),r.get("reason",""),r.get("url","")])
        _sheet(book,"厂家资料","订货号 品牌 名称 选型依据 资料网址 核对方式 摘录 参数判断 复核项 查询来源",manuals)
    if idx.sites:
        _audit_sheets(idx, book, extras)
    return book


def _audit_sheets(idx, book, extras):
    issues = {i["site"]: i for i in idx.a["issues"] if i.get("site")}
    rows = []
    for site in idx.sites:
        issue = issues.get(site["key"], {})
        ids = site.get("objectIds") or site["wireIds"] or [site["id"], *issue.get("related", ())]
        title = issue.get("reason", site["title"]) if issue.get("level") == "冲突" else site["title"]
        rows.append(["已记录" if site["done"] else "待办", idx.names(ids), title, site["detail"],
                     site.get("value"), site.get("note", "")])
    _sheet(book, "现场核对", "状态 对象 现场项目 具体动作 实测值(mm) 记录", rows,
           f"已记录 {sum(s['done'] for s in idx.sites)} / {len(idx.sites)} 项。实测值对应柜门厚度或预制线柜外段。")

    by_order = defaultdict(list)
    for key in idx.matches:
        d = idx.devices[key]
        by_order[d["order"]].append(d)
    rows = []
    for m in idx.audit["models"]:
        devices = by_order[m["order"]]
        geometry = []
        for d in devices:
            if not (d["holes"] or d["cutout"]):
                continue
            # 柜外电机在接线图上的显示位置与法兰的加工基准无关。
            label = d["tag"]
            if d["face"] == "field":
                d = dict(d, x=0, y=0, rotation=0)
                label += " 轴端正视，原点为本体外框左上角"
            geometry.append(label + "  " + "，".join(_features(d)))
        rows.append([m["order"], m["model"], m["count"], _join(d["tag"] for d in devices),
                     m["detail"], "\n".join(geometry), m["method"], m["source"], m.get("doc") if m.get("doc") != m["source"] else "",
                     m.get("drawing",""), m.get("view","")])
    _sheet(book, "按型号核对", "订货号 型号 数量 对应位号 核对参数与依据 安装孔位(mm) 端接与安装要求 来源网址 产品资料网址 原厂尺寸图网址 接线视图说明",
           rows, "数量按工程中的器件或裁切段统计。安装板、柜门以各自左上角为原点，X 向右，Y 向下。")

    stock = {cut["tag"]: (v["supplier"], n, cut["start"]) for v in extras
             for n, bar in enumerate(v.get("bars", ()), 1) for cut in bar}
    rows = []
    for key, pat in idx.patterns.items():
        d = idx.devices[key]
        rows.append([d["tag"], "柜门" if d["face"] == "door" else "安装板", d["order"], d["model"],
                     pat["cut"], pat["offset"], pat["first"], len(pat["slots"]), "\n".join(_slot_lines(pat)),
                     *stock.get(d["tag"], ("", None, None)), pat["detail"], pat["drawing"]])
    _sheet(book, "型材槽位", "位号 安装面 订货号 型号 裁切长度(mm) 切头修整(mm) 首个完整大槽端距(mm) 完整槽数 "
           "名义槽心及长×宽(mm) 供货方 原料根号 名义切头起点(mm) 排料与配钻 尺寸图网址", rows,
           "安装面左上角为原点。切头修整为负值时向外延长。按供货方及订货号分根，复测原料首槽后按物料清单调整起点。"
           "槽心用于选取固定点，安装板孔型和孔径按现场紧固件及板厚确定。")
    rows = []
    for w in idx.wires.values():
        route = idx.a["routes"][w["id"]]
        rows.append([w["no"], idx.point(w["from"]), idx.point(w["to"]), w["signal"], w["color"], w["area"],
                     w["material"], w.get("outerDiameter"), w["cable"], w["core"], *_wire_evidence(idx, w),
                     w["stage"], w["note"], route["length"], w.get("fieldLength"),
                     None if idx.factory(w) or idx.multicore(w) else route["cut"], idx.length_state(w), idx.pending(w)])
    _sheet(book, "接线表", "线号 起点 终点 信号 颜色 截面(mm²) 线材 绝缘外径(mm) 电缆号 芯号 "
           + _WIRE_EVIDENCE + "工序 屏蔽与端接说明 路径长(mm) 现场段实测(mm) 下料长(mm) 长度状态 待核实原因", rows,
           "原厂预制线按整根核量，编码器整插头不拆芯。线规匹配和现场长度分开核对。")
    _bridge_sheet(idx, book)


def _changes(idx):
    book = _book(idx.p, "变更与实装")
    _sheet(book, "版本差异", "上版 本版 位号或线号 变更项 原值 新值 关联导线 对象ID",
           ([idx.p["parent"] or "初版", idx.p["revision"], c["label"], c["field"], c["old"],
             c["new"], idx.affected(c["id"]), c["id"]] for c in idx.a["changes"]))
    _sheet(book, "厂方反馈", "涉及对象 厂方反馈 回填状态 登记对象",
           ([idx.labels.get(f["object"], f["object"]), f["text"], f["state"], f["object"]]
            for f in idx.p["feedback"]))
    _sheet(book, "校核清单", "级别 涉及对象 原因 依据 关联ID 对象ID",
           ([i["level"], idx.names([i["id"], *i["related"]]), i["reason"], i["basis"], _join(i["related"]), i["id"]]
            for i in idx.a["issues"]))
    return book


def export_tables(directory: Path, project: dict, analysis: dict) -> list[str]:
    """仅导出三份可编辑表格。调用方提供一个独立输出目录。"""
    idx = _Index(project, analysis)
    for filename, make in zip(TABLES, (_wiring, _bom, _changes)):
        book = make(idx)
        try:
            with (directory / filename).open("xb") as output:
                book.save(output)
        finally:
            book.close()
    return list(TABLES)


# A3 横向，页面坐标以左下为原点，工程坐标以左上为原点。
PAGE = landscape(A3)
LEFT, RIGHT, TOP, BOTTOM = 36, PAGE[0] - 36, PAGE[1] - 94, 70


@lru_cache(maxsize=1)
def _fonts():
    def select(name, candidates, fallback):
        for path, face in candidates:
            if Path(path).is_file():
                pdfmetrics.registerFont(TTFont(name, path, subfontIndex=face))
                return name
        return fallback
    pdfmetrics.registerFont(UnicodeCIDFont("STSong-Light"))
    return (select("CabinetSong", [("C:/Windows/Fonts/simsun.ttc", 0),
                                   ("/System/Library/Fonts/Supplemental/Songti.ttc", 6)],
                   "STSong-Light"),
            select("CabinetTimes", [("C:/Windows/Fonts/times.ttf", 0),
                                    ("/System/Library/Fonts/Supplemental/Times New Roman.ttf", 0)],
                   "Times-Roman"))


def _text(c, x, y, text, width, size=11, align="left"):
    zh, en = _fonts()
    runs = [(en if s.isascii() else zh, s) for s in FONT_RUNS.findall(" ".join(str(text).splitlines()))]
    span = sum(pdfmetrics.stringWidth(s, font, 1) for font, s in runs)
    if not span:
        return
    size = min(size, width / span)
    if align == "center":
        x += (width - span * size) / 2
    elif align == "right":
        x += width - span * size
    for font, s in runs:
        c.setFont(font, size)
        c.drawString(x, y, s)
        x += pdfmetrics.stringWidth(s, font, size)


class _Drawing:
    def __init__(self, c, idx, title):
        self.c, self.idx, self.title, self.number = c, idx, title, 0
        p = idx.p
        self.rev = f"{p['number']}   /   {p['cabinet']}   /   {p['revision']}"
        c.setTitle(f"{self.rev}   {title}")
        c.setAuthor("电控柜设计工作台")

    def page(self, section, note):
        c, p = self.c, self.idx.p
        if self.number:
            c.showPage()
        self.number += 1
        c.setLineWidth(0.6)
        c.rect(LEFT - 12, 26, RIGHT - LEFT + 24, PAGE[1] - 52)
        c.line(LEFT - 12, TOP + 32, RIGHT + 12, TOP + 32)
        c.line(LEFT - 12, 57, RIGHT + 12, 57)
        _text(c, LEFT, TOP + 44, f"{self.title}   /   {section}", 690, 18)
        _text(c, RIGHT - 404, TOP + 44, self.rev, 404, 15, "right")
        _text(c, LEFT, TOP + 11, note, RIGHT - LEFT, 11)
        _text(c, LEFT, 37, p["title"], 390, 12)
        _text(c, LEFT + 410, 37, f"{p['date']}     核对人  {p['reviewer'] or '未签核'}", 390)
        _text(c, RIGHT - 290, 37, p["status"], 175, 14, "right")
        _text(c, RIGHT - 90, 37, f"第 {self.number} 页", 90, 12, "right")

    def table(self, section, note, headers, widths, rows, *, left=LEFT, backdrop=None, padding=10):
        """表头、附图与续页同步。长内容按实际字体宽度换行并分页。"""
        c = self.c
        assert sum(widths) <= RIGHT - left + .1
        def cells(values, y, height, header=False):
            x = left
            for width, parts in zip(widths, values):
                if header:
                    c.saveState()
                    c.setFillGray(.93)
                    c.rect(x, y - height, width, height, stroke=0, fill=1)
                    c.restoreState()
                c.rect(x, y - height, width, height)
                for i, part in enumerate(parts):
                    _text(c, x + 6, y - height / 2 + (len(parts) - 1) * 7 - i * 14 - 3,
                          part, width - 12, 10)
                x += width

        def start():
            self.page(section, note)
            if backdrop:
                backdrop()
            cells([[h] for h in headers], TOP, 27, True)
            return TOP - 27

        y = start()
        if not rows:
            _text(c, left + 6, y - 22, "本版无记录", sum(widths) - 12)
        for row in rows:
            parts = [_wrap(v, width - 12) for v, width in zip(row, widths)]
            while any(parts):
                count = min(40, max(map(len, parts)))
                height = padding + count * 14
                if y - height < BOTTOM:
                    y = start()
                cells([p[:count] for p in parts], y, height)
                y -= height
                parts = [p[count:] for p in parts]


def _wrap(value, width):
    zh, en = _fonts()
    lines = []
    for line in str(value).split("\n"):
        current, length = "", 0
        for ch in line:
            size = pdfmetrics.stringWidth(ch, en if ch.isascii() else zh, 10)
            if length + size > width:
                lines.append(current)
                current, length = "", 0
            current += ch
            length += size
        lines.append(current)
    return lines


def _manifest(doc):
    idx = doc.idx
    p = idx.p
    rows = [
        ("文件", name, description)
        for name, description in zip(DRAWINGS + TABLES, (
            "本版文件、变更范围、供货分工、现场接口和未完成项",
            "拟真布置总览、安装板与柜门正视图、孔位和切割尺寸，单位 mm",
            ("整柜实物接线图、" if p.get("fixture") in ("opta-io","voice","assembled") else "") + "器件接线图、逐线连接图及端子索引",
            "接线表、端子表、裁线表和每根线两端的线号管打印表",
            "采购缺口表按库存抵扣。厂购分表列抵扣前数量。",
            "本版与上版差异、厂方反馈、回填状态和校核明细"))]
    changes = idx.a["changes"]
    hardware=[d for d in p["devices"] if not d.get("boundary")]
    rows.append(("版本", p["parent"] or "初版", f"本版 {p['revision']}，器件及结构件 {len(hardware)} 件，"
                 f"导线 {len(p['wires'])} 根，变更 {len(changes)} 项。原值和新值见变更与实装表。"))
    by_object = defaultdict(list)
    for item in changes:
        by_object[item["label"]].append(item["field"])
    rows.extend(("变更范围", label, _join(fields)) for label, fields in by_object.items())
    supplies = defaultdict(list)
    for d in hardware:
        supplies[d["supplier"] or PENDING].append(d["tag"])
    if p.get("fixture")=="assembled":
        rows.extend([("配柜方案",p["title"],p.get("scope","")),("参数核对","供电与接口",p.get("checks",""))])
    if p.get("fixture")=="voice":
        if __package__:
            from .vcm_fixture import notes
        else:
            from vcm_fixture import notes
        rows.extend(notes(p))
    if p.get("fixture")=="opta-io":
        rows.extend([
            ("设计边界", "J0 · 现场进线", "外接稳压 24 V DC SELV，F1 供控制器与扩展，F2 供机械输出，F3 供固态输出。"
             "三支路在柜外分别熔断，按现场短路电流和启动浪涌核实熔断器规格。M 接公共 0 V，FE 独立接功能地。J0 为接口标识，不计采购。"),
            ("回读条件", "A1 → A2", "每组四路数字输入并联。24 V 时合计约 16.48 mA、396 mW。机械触点最小负载 300 mW。"
             "断开任一输入后余下三路约 297 mW，低于最低负载。组内输入同电位，不能检测组内互短。"),
            ("回读条件", "A2 → A1", "固态输出 Q+ 接熔断保护后的正电源，Q− 接对应数字输入。按 8.9 kΩ、23.6 V 估算约 2.65 mA，"
             "最小开关电流 1 mA。所有输入设为数字模式。核对 AUX 卡扣及扩展固件，AUX 不供电。"),
            ("接点定义", "主机与分配块", "A1 每对机械触点按正视从左到右记为 a、b。模块的 +1、-1 是同极两孔中的第一孔，+2、-2 留空。"
             "分配块六孔共电位，上排 1–3，下排 4–6。工程编号用于区分孔位。每孔单线。")
        ])
    for side, tags in supplies.items():
        rows.append(("供货范围", f"{side}   {len(tags)} 件", "、".join(tags)))
    supply_note = "线材供货方见物料清单的线材统计。" if idx.sites else "线材供货方及未登记的施工方待核实。"
    rows.append(("接线边界", "线材与端接", "按接线表工序区分装配与现场接线。" + supply_note +
                 "多芯电缆按电缆号核对，采购长度不能逐芯相加。"))
    excluded = defaultdict(list)
    for w in p["wires"]:
        r = idx.a["routes"][w["id"]]
        if r["type"] == "现场线":
            ends = [f"{idx.point(w[k])}（{idx.side(w[k])}）" for k in ("from", "to")]
            rows.append(("现场线", w["no"], f"{ends[0]} 至 {ends[1]}    "
                         f"电缆 {w['cable'] or PENDING}    芯号 {w['core'] or PENDING}    {w['note']}"))
        if not idx.can_cut(w):
            excluded[idx.pending(w) or "原厂预制线整根选购"].append(w["no"])
    rows.append(("裁线范围", f"已核对 {sum(idx.can_cut(w) for w in p['wires'])} 根",
                 "裁线表只收录已核对且有有效下料长的导线。路径长度和余量的明细见接线表。"))
    for reason, wires in excluded.items():
        rows.append(("未列入裁线表", "\n".join(_join(chunk) for chunk in _chunks(wires, 5)), reason))
    unconnected = defaultdict(list)
    for d, pin in idx.unwired():
        key = _unused(pin)
        unconnected[key].append(f"{idx.point(pin['id'])}（{pin['side']}）")
    for key, pins in unconnected.items():
        rows.append((key, f"{len(pins)} 个接点", "、".join(pins)))
    rows.append(("未生成", "EPLAN 原生工程与图纸", "需在 Windows 实机核对版本、许可、基础项目、符号或宏、端子映射及 Pro Panel 布线结果。"))
    doc.table("版本与范围", "同一修订号的图纸与清单配套使用。安装尺寸、端子和线材的核对明细见变更与实装表。",
              ["分类", "文件或对象", "内容与范围"], [118, 210, RIGHT - LEFT - 328], rows, padding=17)

    # 一个器件仅占一行，按位号保留其全部缺项。关联冲突沿用校核清单的依据。
    by_id = defaultdict(list)
    for issue in idx.a["issues"]:
        by_id[issue["id"]].append(issue)
    checks = []
    for obj in [*p["devices"], *p["wires"], p]:
        key = obj["id"]
        issues = by_id.get(key, [])
        missing, basis = [], []
        if key in idx.devices:
            for k, label in (("order","订货号"), ("model","型号")):
                if not obj[k]:
                    missing.append(label)
            if idx.device_status(obj) == PENDING:
                missing.append("器件资料")
            if obj["pins"] and not obj["macro"]:
                missing.append("原理图宏")
            if obj["face"] != "field" and not obj["macro3d"]:
                missing.append("三维宏")
            if obj.get("photoFile") and not (idx.root and (Path(idx.root)/obj["photoFile"]).is_file()):
                missing.append("器件照片文件缺失")
            basis.append(obj["source"])
        if key in idx.wires:
            missing.append(idx.pending(obj))
            basis.append(obj["note"] or obj["stage"])
        for issue in issues:
            if issue["level"] == "冲突" or key not in idx.wires:
                missing.append(issue["reason"])
            basis.append(issue["basis"])
        if _join(missing):
            kind = "导线" if key in idx.wires else obj.get("name","工程")
            status = "冲突" if any(i["level"] == "冲突" for i in issues) else PENDING
            checks.append((status, idx.labels[key], kind, _join(missing), _join(basis)))
    if checks:
        doc.table("核对明细", f"工作台记录 {len(idx.a['issues'])} 项校核信息。下表按对象合并，并补列原生出图缺少的宏。"
                  "未接端子按工程现状列示，需结合器件资料确认用途。",
                  ["状态", "对象", "名称", "待核对内容", "资料来源或依据"],
                  [83, 87, 138, 475, RIGHT - LEFT - 783], checks, padding=15)


def _slot_lines(pattern):
    groups = defaultdict(list)
    for slot in pattern["slots"]:
        groups[slot["length"], slot["width"]].append(slot)
    for (length, width), slots in groups.items():
        fixed, axis = ("y", "x") if slots[0]["y"] == slots[-1]["y"] else ("x", "y")
        coords = "、".join(_num(t[axis]) for t in slots)
        yield f"{length:g}×{width:g}   {fixed.upper()}={_num(slots[0][fixed])}   {axis.upper()}={coords}"


def _servo_mount(d):
    return d.get("order") in ("01050202","SV660PS1R6I") and len(d["holes"]) == 2


def _features(d, pattern=None):
    """按旋转后的加工面列示孔中心、相对孔距和矩形开孔。"""
    if d["kind"] in ("rail", "duct"):
        length = pattern["cut"] if pattern else max(d["w"], d["h"])
        yield f"切长 {_num(length)}" + ("，路径已断开" if d.get("disabled") else "")
        if pattern:
            yield f"首个完整大槽端距 {_num(pattern['first'])}，名义槽心"
            yield from _slot_lines(pattern)
            yield "按实测首槽修正，按板厚与紧固件配钻"
    prev, xs, ys = None, {}, {}
    for i, hole in enumerate(d["holes"], 1):
        x, y = world(d, hole["x"], hole["y"])
        distances = []
        if y in xs:
            distances.append(f"水平距孔 {xs[y][0]}  {_num(abs(x-xs[y][1]))}")
        if x in ys:
            distances.append(f"垂直距孔 {ys[x][0]}  {_num(abs(y-ys[x][1]))}")
        if not distances and prev is not None:
            distances.append(f"距孔 {i-1}  {_num(hypot(x-prev[0], y-prev[1]))}")
        if _servo_mount(d):
            label, dim = ("上圆孔", "Φ") if i == 1 else ("下开口槽", "槽宽 ")
            yield f"{label}   ({_num(x)}, {_num(y)})   {dim}{_num(hole['d'])}"
            if i == 2:
                yield "安装板 2×M4，紧固扭矩 1.2 N·m"
        else:
            yield f"孔 {i}   ({_num(x)}, {_num(y)})   Φ{_num(hole['d'])}" + ("    " + _join(distances) if distances else "")
        xs[y], ys[x] = (i, x), (i, y)
        prev = x, y
    slot = d["cutout"]
    if slot:
        x, y = world(d, slot["x"] + slot["w"]/2, slot["y"] + slot["h"]/2)
        w, h = (slot["h"], slot["w"]) if d["rotation"] % 180 else (slot["w"], slot["h"])
        yield f"矩形中心 ({_num(x)}, {_num(y)})   {_num(w)} × {_num(h)}"
    if not pattern and not slot and not d["holes"] and d["mount"] != "导轨":
        yield "加工尺寸待核实"


def _label_gap(d, foreground):
    """沿导轨或线槽寻找最长未遮挡区间，避免安装件盖住位号。"""
    a, b, u, v = bounds(d)
    horizontal = u - a >= v - b
    start, end = (a, u) if horizontal else (b, v)
    blocks = []
    for item in foreground:
        x, y, r, t = bounds(item)
        if min(r, u) > max(a, x) and min(t, v) > max(b, y):
            blocks.append((x, r) if horizontal else (y, t))
    gaps = []
    for left, right in sorted(blocks) + [(end, end)]:
        if left > start:
            gaps.append((left - start, (left + start) / 2))
        start = max(start, right)
    return max(gaps, default=(0, 0))


def _dimension(c, a, b, offset, value):
    """在平行于两点连线的标注线上绘制界线及尺寸，不用图面比例推回数值。"""
    x, y = a
    u, v = b
    length = hypot(u - x, v - y)
    if length < 26:
        return
    c.saveState()
    c.translate(x, y)
    if u == x:
        c.rotate(90)
    c.setLineWidth(.45)
    sign = 1 if offset > 0 else -1
    for k in (0, length):
        c.line(k, 4 * sign, k, offset + 4 * sign)
        c.line(k - 2.5, offset - 2.5, k + 2.5, offset + 2.5)
    c.line(0, offset, length, offset)
    _text(c, 0, offset + 3, value, length, 10.5, "center")
    c.restoreState()


def _face_view(c, face, parts, surface="panel", project=None):
    scale = min(478 / face["w"], 566 / face["h"])
    fw, fh = face["w"] * scale, face["h"] * scale
    x0, y0 = 320 - fw / 2, 417 + fh / 2

    def point(x, y):
        return x0 + x*scale, y0 - y*scale

    c.saveState()
    c.rect(x0, y0 - fh, fw, fh)
    # 尺寸界线与端点短划
    c.line(x0, y0 + 19, x0 + fw, y0 + 19)
    c.line(x0 - 19, y0, x0 - 19, y0 - fh)
    for x in (x0, x0 + fw):
        c.line(x, y0 + 3, x, y0 + 26)
        c.line(x - 3, y0 + 16, x + 3, y0 + 22)
    for y in (y0, y0 - fh):
        c.line(x0 - 26, y, x0 - 3, y)
        c.line(x0 - 22, y - 3, x0 - 16, y + 3)
    _text(c, x0, y0 + 25, _num(face["w"]), fw, 12, "center")
    c.saveState()
    c.translate(x0 - 25, y0 - fh)
    c.rotate(90)
    _text(c, 0, 0, _num(face["h"]), fh, 12, "center")
    c.restoreState()
    _text(c, x0 - 43, y0 + 6, "(0, 0)", 32, 9)
    # 越界的草稿器件只绘制面内部分，表中仍保留实际坐标。
    path = c.beginPath()
    path.rect(x0, y0 - fh, fw, fh)
    c.clipPath(path, stroke=0)
    ordered = sorted(parts, key=lambda item: item["kind"] not in ("duct", "rail"))
    for i, d in enumerate(ordered):
        x, y = point(d["x"], d["y"])
        w, h = (n * scale for n in size(d))
        c.saveState()
        if d.get("disabled"):
            c.setDash(5, 3)
        c.setFillGray(1)
        c.rect(x, y - h, w, h, stroke=1, fill=1)
        c.setFillGray(0)
        if d["kind"] in ("rail", "duct"):
            c.setLineWidth(.3)
            for t in (.15, .85):
                if w >= h:
                    c.line(x, y-h*t, x+w, y-h*t)
                else:
                    c.line(x+w*t, y, x+w*t, y-h)
        c.restoreState()
        for n, hole in enumerate(d["holes"], 1):
            cx, cy = point(*world(d, hole["x"], hole["y"]))
            radius = hole["d"] * scale / 2
            if _servo_mount(d) and n == 2:
                c.saveState()
                c.translate(cx, cy)
                c.rotate(-d["rotation"])
                c.arc(-radius, -radius, radius, radius, 0, 180)
                for dx in (-radius, radius):
                    c.line(dx, 0, dx, -(d["h"] - hole["y"]) * scale)
                c.restoreState()
            else:
                c.circle(cx, cy, radius)
            c.line(cx - radius - 2, cy, cx + radius + 2, cy)
            c.line(cx, cy - radius - 2, cx, cy + radius + 2)
            if len(d["holes"]) > 1 and w > 80 and h > 75:
                tx = cx + 5 if cx < x + w/2 else cx - 17
                ty = cy - 12 if cy > y - h/2 else cy + 5
                _text(c, tx, ty, str(n), 12, 8.5, "center")
        slot = d["cutout"]
        if slot:
            a, b = point(*world(d, slot["x"], slot["y"]))
            u, v = point(*world(d, slot["x"] + slot["w"], slot["y"] + slot["h"]))
            c.rect(min(a, u), min(b, v), abs(a-u), abs(b-v))
        leader = (surface == "door" and len(d["holes"]) == 1 and len(parts) <= 3
                  and x + w + 100 < x0 + fw and y + 45 < y0 and x > x0 + 40)
        if leader:
            _dimension(c, (x0, cy), (cx, cy), y - cy + 21, _num(world(d, hole["x"], hole["y"])[0]))
            _dimension(c, (cx, cy), (cx, y0), cx - x + 24, _num(world(d, hole["x"], hole["y"])[1]))
            c.line(cx + radius, cy, x + w + 15, cy + 13)
            c.line(x + w + 15, cy + 13, x + w + 95, cy + 13)
            _text(c, x+w+17, cy+17, f"{d['tag']}    Φ{_num(hole['d'])}", 78, 11)
        elif w >= 9 and h >= 8:
            if d["kind"] in ("rail", "duct"):
                gap, center = _label_gap(d, ordered[i+1:])
                if gap * scale < 9:
                    continue
                if w >= h:
                    x, w = x0 + (center - gap/2) * scale, gap * scale
                else:
                    y, h = y0 - (center - gap/2) * scale, gap * scale
            textsize = min(11, h * .25 if d["holes"] or slot else h * .5)
            ytext = y - (textsize + 1 if d["holes"] or slot else h/2 + textsize*.3)
            _text(c, x + 2, ytext, d["tag"], w - 4, textsize, "center")
        if len(d["holes"]) == 4 and w > 100 and h > 105 and not slot:
            # 只对真实的矩形孔组加孔距标注。
            coords = {world(d, hole["x"], hole["y"]) for hole in d["holes"]}
            xs, ys = sorted({a for a, _ in coords}), sorted({b for _, b in coords})
            if len(coords) == 4 and len(xs) == len(ys) == 2:
                a, b = point(xs[0], ys[1]), point(xs[1], ys[1])
                _dimension(c, a, b, 22, _num(xs[1]-xs[0]))
                _dimension(c, a, point(xs[0], ys[0]), -24, _num(ys[1]-ys[0]))
    if project:
        split=door_split(project)
        if split:
            if surface=='door':
                sx,_=point(split,0)
                c.line(sx,y0,sx,y0-fh)
                for left,right,name in ((0,split,'左门'),(split,face['w'],'右门')):
                    _text(c,point(left,0)[0],y0-fh-13,name+' '+_num(right-left)+' mm',(right-left)*scale,10,'center')
            (right_x,right_y),_=hinge_at(project,surface,'right')
            hx,hy=point(right_x,right_y)
            c.line(hx,hy,hx-9,hy+4)
            c.line(hx,hy,hx-9,hy-4)
            c.line(hx-9,hy-4,hx-9,hy+4)
            _text(c,hx-18,hy+8,'PR',18,9)
        hx, hy = point(0, project["hinge"]["y"])
        c.setLineWidth(1)
        c.line(hx, hy, hx+9, hy+4)
        c.line(hx, hy, hx+9, hy-4)
        c.line(hx+9, hy-4, hx+9, hy+4)
        _text(c, hx+3, hy+8, "P", 9, 9)
        if surface == "panel":
            ex, ey = point(project["entry"]["x"], project["entry"]["y"])
            c.rect(ex-3, ey-3, 6, 6)
            _text(c, ex+7, ey-3, "E", 10, 10)
    c.restoreState()


def _wire_color(wire):
    return {"棕色":"#854323","黄绿双色":"#237932","青色":"#007B8F","红色":"#BA2E26", "蓝色":"#1364B3", "绿色":"#037552", "橙色":"#BC5500",
            "紫色":"#643994", "黄色":"#AC8100", "灰色":"#6A7989", "白色":"#B7BCC0",
            "黑色":"#101010","粉色":"#D44487"}.get(wire["color"], "#1B2934")


def _visual_panel(doc, surface, left, bottom, width, height, wire=None):
    """按工程外框投影器件照片，路线只使用已求解的点，不依实物图反推接点。"""
    c, idx = doc.c, doc.idx
    face = idx.p[surface]
    k = min(width / face["w"], height / face["h"])
    fw, fh = face["w"]*k, face["h"]*k
    x0, y0 = left+(width-fw)/2, bottom+(height+fh)/2

    def at(x,y):
        return x0+x*k, y0-y*k

    c.saveState()
    c.setLineWidth(.75)
    c.setFillGray(.945)
    c.setStrokeGray(.35)
    c.rect(x0, y0-fh, fw, fh, fill=1)
    if surface=='door' and door_split(idx.p):
        sx=x0+door_split(idx.p)*k
        c.line(sx,y0,sx,y0-fh)
    frame = c.beginPath()
    frame.rect(x0, y0-fh, fw, fh)
    c.clipPath(frame, stroke=0)
    items = [d for d in idx.p["devices"] if d["face"]==surface]
    items.sort(key=lambda d: d["kind"] not in ("rail","duct"))
    ends = set() if not wire else {idx.pins[pid][0]["id"] for pid in (wire["from"],wire["to"]) if pid in idx.pins}
    for d in items:
        stock = d["kind"] in ("rail", "duct")
        x,y = at(d["x"],d["y"])
        w,h = [v*k for v in size(d)]
        if not stock and d["kind"]!="lamp":
            c.setFillGray(.80)
            c.rect(x+2.5,y-h-2.5,w,h,stroke=0,fill=1)
        if product(d) and not d.get("photoFile"):
            c.setFillGray(.92)
            c.rect(x,y-h,w,h,stroke=1,fill=1)
        if d.get("boundary"):
            c.setFillGray(.16)
            c.rect(x,y-h,w,h,stroke=0,fill=1)
            c.setFillGray(1)
            for pin in d["pins"]:
                px,py=at(*world(d,pin["x"],pin["y"]))
                _text(c,px-8,y-h*.76,pin["no"],16,min(10,.62*h),"center")
            c.setFillGray(0)
            continue
        door_face=not wire and surface=="door" and product(d) and product(d).get("faceImage") and not d.get("photoFile")
        if door_face:
            if __package__: from .vcm_sheet import _front
            else: from vcm_sheet import _front
            _front(c,d,x+w/2,y-h/2,min(w,h))
        elif not picture(c,d,idx.root,x,y-h,w,h):
            c.setFillGray(.99)
            c.rect(x,y-h,w,h,fill=1)
            c.setFillGray(0)
            _text(c,x,y-h/2,"占位",w,9,"center")
        if d.get("disabled"):
            c.saveState()
            c.setDash(4,3)
            c.setLineWidth(1.5)
            c.rect(x,y-h,w,h)
            c.restoreState()
        if not wire and idx.p.get("fixture") in ("voice","assembled") and d["kind"]=="terminal":
            c.saveState()
            c.translate(x+w/2,y-h/2)
            c.rotate(90)
            c.setFillGray(1)
            c.rect(-8,-w*.46,16,w*.92,fill=1,stroke=0)
            c.setFillGray(.06)
            _text(c,-8,-w*.24,d["tag"],16,min(6,w*.75),"center")
            c.restoreState()
            continue
        if not stock and (not wire or d["id"] in ends):
            sz = 10 if wire else 12
            span = max(sz*2.4, _width(d["tag"])*sz*.6+7)
            label = min(x0+fw-span-1, max(x0+1,x+w/2-span/2))
            ly = min(y0-sz-5, y+2)
            if wire and any(t["id"] in (wire["from"],wire["to"]) and world(d,t["x"],t["y"])[1]==d["y"] for t in d["pins"]):
                ly = max(y0-fh+1, y-h-sz-6)
            c.setFillGray(1)
            c.setStrokeGray(.45)
            c.rect(label, ly, span, sz+4, fill=1)
            c.setFillGray(0)
            _text(c, label+1, ly+4, d["tag"], span-2, sz, "center")
    if wire:
        route=idx.a["routes"][wire["id"]]
        path=[q for q in (route.get("front") if surface=="panel" and route.get("front") else route["points"]) if q["face"]==surface]
        points = [at(q["x"],q["y"]) for q in path]
        if points:
            c.setLineJoin(1)
            c.setLineCap(1)
            for stroke,line in (("#FFFFFF",5),(_wire_color(wire),2.6)):
                c.setStrokeColor(stroke)
                c.setLineWidth(line)
                for index,(a,b) in enumerate(zip(points,points[1:])):
                    if path[index].get('leaf')==path[index+1].get('leaf'):c.line(*a,*b)
            c.setFillGray(1)
            c.setLineWidth(1.8)
            for point in (points[0],points[-1]):
                c.circle(*point,3.2,fill=1)
    c.restoreState()


def _overview(doc):
    c,idx=doc.c,doc.idx
    doc.page("拟真布置总览", "按工程坐标放置器件。内置外观为同类器件的拟真参考，器件上的接口及螺钉不作为接点和孔位依据。尺寸见后续加工图。")
    col=(RIGHT-LEFT)/2
    for i,(surface,title) in enumerate((("panel","安装板正视"),("door","柜门正视"))):
        face=idx.p[surface]
        x=LEFT+i*col
        label=f"{title}       {_num(face['w'])} × {_num(face['h'])} mm"
        _text(c,x,TOP-19,label,col,15,"center")
        _visual_panel(doc,surface,x+8,113,col-16,TOP-146)
        tags=[d["tag"]+"   "+d["name"] for d in idx.p["devices"]
              if d["face"]==surface and d["kind"] not in ("rail","duct")]
        if idx.p.get("fixture") in ("voice","assembled") and surface=="panel":
            tags=[d["tag"]+"  "+d["model"] for d in idx.p["devices"]
                  if d["face"]=="panel" and d["kind"] not in ("rail","duct","terminal") and not d.get("boundary")]
        _text(c,x+6,86,"       ".join(tags),col-12,11,"center")
    c.line(LEFT+col,82,LEFT+col,TOP-4)


def _route_notes(doc, wire, x, y, width):
    idx,c=doc.idx,doc.c
    r = idx.a["routes"][wire["id"]]
    state = idx.length_state(wire)
    chain = " → ".join(idx.labels.get(k,"缺失") for k in r["path"])
    rows=[f"{wire['no']}     {idx.point(wire['from'])}  →  {idx.point(wire['to'])}",
          "经过线槽    "+(chain or "无有效路径")]
    if r["type"]=="过门线" and r["length"] is not None:
        values=[]
        for side,title in (("panel","板内"),("door","门内")):
            pts=[pt for pt in r["points"] if pt["face"]==side]
            span=sum(abs(a["x"]-b["x"])+abs(a["y"]-b["y"]) for a,b in zip(pts,pts[1:]) if a.get('leaf')==b.get('leaf'))
            values.append(title+" "+_num(span))
        leaves={q.get('leaf') for q in r['points'] if q['face']=='door'}
        values.insert(1,"跨接 "+_num(sum(hinge_at(idx.p,'door',leaf)[1] for leaf in leaves)))
        rows.append("路径    "+" + ".join(values)+" = "+_num(r["length"])+" mm")
    elif r["length"] is not None:
        rows.append("路径长度    "+_num(r["length"])+" mm")
    if idx.factory(wire):
        rows.append("原厂预制线整根选购，按柜外段实测核量")
    elif idx.multicore(wire):
        rows.append(wire["cable"]+" · "+state)
    elif r["cut"] is not None:
        terms=[r["length"],wire["extraA"],wire["extraB"]]
        if any(pt["face"]=="door" for pt in r["points"]) and any(pt["face"]=="panel" for pt in r["points"]):
            if wire["included"]:
                rows.append("路径已含活动环，过门余量不再加计")
            else:
                terms.append(wire["slack"])
        rows.append(f"下料（{state}）    "+" + ".join(map(_num,terms))+" = "+_num(r["cut"])+" mm")
    else:
        rows.append("下料长度待测，未列入裁线表")
    if idx.pending(wire):
        rows.append(idx.pending(wire))
    for i,row in enumerate(rows):
        _text(c,x,y-i*20,row,width,13 if not i else 11,"center")


def _route_detail(doc,wires,kind):
    c, idx = doc.c, doc.idx
    if len(wires)>3:
        return
    top = TOP-83*len(wires)-13
    c.line(LEFT,top,RIGHT,top)
    _text(c,LEFT,top-22,"工程布线路径与下料计算",320,13)
    _text(c,LEFT+325,top-22,"按工程坐标绘制。下料长为路径长加起端、终端及未计入路径的活动余量。单位 mm。",RIGHT-LEFT-325,10.5,"right")
    if len(wires)==1:
        w=wires[0]
        sides=list(dict.fromkeys(pt["face"] for pt in idx.a["routes"][w["id"]]["points"]))
        if not sides:
            _route_notes(doc,w,LEFT,top-68,RIGHT-LEFT)
            return
        span=(RIGHT-LEFT)/2
        if len(sides)==2:
            for i,side in enumerate(sides):
                x=LEFT+span*i
                _visual_panel(doc,side,x+10,226,span-20,top-292,w)
                _text(c,x,top-51,"安装板" if side=="panel" else "柜门",span,12,"center")
            _route_notes(doc,w,LEFT,193,RIGHT-LEFT)
        else:
            _visual_panel(doc,sides[0],LEFT+12,103,span-24,top-155,w)
            x=LEFT+span
            _route_notes(doc,w,x+20,top-85,span-40)
            if kind=="现场线":
                pin=next((idx.pins.get(w[k]) for k in ("from","to") if w[k] in idx.pins and idx.pins[w[k]][0]["face"]=="field"),None)
                if pin:
                    d,t=pin
                    picture(c,d,idx.root,x+60,225,span-120,179,fit=True,rotate=False)
                    _text(c,x,196,d["tag"]+"   "+d["name"]+"    /    "+t["no"],span,14,"center")
                    _text(c,x,171,f"电缆 {w['cable'] or PENDING}     芯号 {w['core'] or PENDING}     {w['note']}",span,11,"center")
                    _text(c,x,141,"柜内路径止于进线口，线缆的柜外段长度取现场实测值。",span,11,"center")
        return
    span=(RIGHT-LEFT)/len(wires)
    for i,w in enumerate(wires):
        x=LEFT+span*i
        if i:
            c.line(x,top-40,x,86)
        sides=list(dict.fromkeys(pt["face"] for pt in idx.a["routes"][w["id"]]["points"]))
        for j,side in enumerate(sides):
            width=span/len(sides)
            _visual_panel(doc,side,x+j*width+8,206,width-16,top-250,w)
        _route_notes(doc,w,x+5,184,span-10)


def _trimmed(d, pattern):
    """布线网络以交点为端点。加工图按修整后的实际端面定位，保留原工程。"""
    if not pattern:
        return d
    head, cut = pattern["offset"], pattern["cut"]
    if d["w"] >= d["h"]:
        a, b = world(d, head, 0), world(d, head + cut, d["h"])
        w, h = cut, d["h"]
    else:
        a, b = world(d, 0, head), world(d, d["w"], head + cut)
        w, h = d["w"], cut
    return dict(d, x=min(a[0], b[0]), y=min(a[1], b[1]), w=w, h=h)


def _layout(doc):
    _overview(doc)
    p = doc.idx.p
    for face, name in (("panel", "安装板"), ("door", "柜门")):
        parts = [_trimmed(d, doc.idx.patterns.get(d["id"])) for d in p["devices"]
                 if d["face"] == face and not d.get("boundary")]
        rows = []
        for d in parts:
            w, h = size(d)
            leaf={'left':'左门 · ','right':'右门 · ','cross':'跨缝 · '}.get(door_leaf(p,d),'')
            rows.append([d["tag"] + "\n" + leaf + d["name"],
                         f"({_num(d['x'])}, {_num(d['y'])})\n顺时针 {d['rotation']}°",
                         f"{_num(w)} × {_num(h)}\n{d['mount'] or PENDING}",
                         "\n".join(_features(d, doc.idx.patterns.get(d["id"]))) or "按安装方式定位"])

        def backdrop():
            _face_view(doc.c, p[face], parts, face, p)
            _text(doc.c, LEFT, 103, "X 向右，Y 向下。安装基准为旋转后外框左上角，孔中心及矩形中心均为面坐标。", 542)
            detail = f"P 过门点 (0, {_num(p['hinge']['y'])})   跨接长度 {_num(p['hinge']['length'])}"
            if door_split(p):
                (rx,ry),rl=hinge_at(p,face,'right')
                detail+=f"   PR ({_num(rx)}, {_num(ry)}) 跨接 {_num(rl)}"
            if face == "panel":
                detail += f"     E 进线点 ({_num(p['entry']['x'])}, {_num(p['entry']['y'])})"
            _text(doc.c, LEFT, 82, detail + "     路径标记不表示加工孔。", 542)
        if face=='door' and door_split(p):name='双开门'
        doc.table(name + "正视图", "柜门采用关门状态的正视坐标，左上角为原点，单位 mm。圆孔标注直径，矩形开孔标注宽 × 高。"
                  "孔距为表内指定两孔中心的直线距离。", ["位号 / 名称", "安装基准 X, Y", "宽 × 高 / 安装", "孔中心 X, Y / 开孔 / 切割长度"],
                  [88, 105, 104, RIGHT - 596 - 297], rows, left=596, backdrop=backdrop)


def _chunks(values, count):
    return [values[i:i+count] for i in range(0, len(values), count)]


_DEVICE_HEADER, _DEVICE_GAP, _PIN_PITCH = 30, 16, 32


def _device_pages(idx):
    """按器件分页。一个端子有多根线时，每根线均占一行，续页重绘本端。"""
    height = TOP - BOTTOM
    limit = int((height - _DEVICE_HEADER) // _PIN_PITCH)
    pages, available = [], 0
    for d in idx.devices.values():
        rows = [(pin, wire, other) for pin in d["pins"]
                for wire, other in idx.connections[pin["id"]] or [(None, "")]]
        if not rows:
            continue
        # 尽量均分页数，并把同一接点的分支留在一起。
        target = ceil(len(rows) / ceil(len(rows) / limit))
        parts = [[]]
        for _, group in groupby(rows, key=lambda row: row[0]["id"]):
            for branches in _chunks(list(group), limit):
                if len(parts[-1]) >= target or len(parts[-1]) + len(branches) > limit:
                    parts.append([])
                parts[-1].extend(branches)
        for number, part in enumerate(parts, 1):
            units = max(3, len(part))
            block = _DEVICE_HEADER + units * _PIN_PITCH
            if block > available:
                pages.append([])
                available = height
            pages[-1].append((d, part, number, len(parts), units))
            available -= block + _DEVICE_GAP
    return pages


def _board_key(d, idx):
    """在上下两排的板卡照片旁标注本端编号，按工程坐标指向各个接点。"""
    if d["kind"]!="board" or d.get("catalogId"):
        return None
    rows = [[], []]
    for pin in d["pins"]:
        v=pin["y"]/d["h"]
        if .18<v<.82 or len(pin["no"])>3:
            return None
        rows[int(v>.5)].append(pin)
    if not all(rows) or max(map(len,rows))>10:
        return None
    def draw(c, w, h):
        for row,sign in zip(rows,(1,-1)):
            step=130/len(row)
            for i,pin in enumerate(sorted(row,key=lambda t:t["x"])):
                x=(pin["x"]/d["w"]-.5)*w
                y=(.5-pin["y"]/d["h"])*h
                label_x=-65+(i+.5)*step
                edge=sign*(h/2+12)
                links=idx.connections[pin["id"]]
                color=_wire_color(links[0][0]) if links else "#879097"
                c.setStrokeColor(color)
                c.setLineWidth(.95)
                c.line(x,y,label_x,edge)
                c.setFillColor(color if links else "#ffffff")
                c.setStrokeColor("#172534")
                c.circle(x,y,2,stroke=1,fill=1)
                c.setFillColor("#152836")
                _text(c,label_x-step/2,edge+(2 if sign>0 else -9),pin["no"],step-1,9,"center")
    return draw


def _device_connections(doc, page, wire_pages):
    c, idx = doc.c, doc.idx
    doc.page("器件接线图   /   " + "、".join(d["tag"] for d, *_ in page),
             "按工程端子顺序展开，外观仅用于识别器件。实心点为已接，空心点为未接或备用。"
             "同一根线在两端分别标注，走线路径按线号查后页。")
    height = TOP - BOTTOM - len(page) * _DEVICE_HEADER - (len(page) - 1) * _DEVICE_GAP
    pitch = min(66, height / sum(card[-1] for card in page))
    pin_x, end_x = LEFT + 426, RIGHT - 298
    wire_x, wire_width = pin_x + 28, end_x - pin_x - 40
    top = TOP
    for d, rows, number, total, units in page:
        body, h = top - _DEVICE_HEADER, pitch * units
        face = {"panel": "安装板", "door": "柜门", "field": "现场"}[d["face"]]
        count = sum(bool(idx.connections[p["id"]]) for p in d["pins"])
        title = f"{d['tag']}    {d['name']}"
        if total > 1:
            title += f"    ({number}/{total})"
        c.saveState()
        c.setFillGray(.935)
        c.rect(LEFT, body, RIGHT - LEFT, _DEVICE_HEADER, fill=1, stroke=0)
        c.restoreState()
        _text(c, LEFT + 10, body + 9, title, 244, 16)
        _text(c, LEFT + 258, body + 10, f"{face}     已接 {count} / {len(d['pins'])} 个接点", 158, 11, "right")
        _text(c, wire_x, body + 10, "线号    /    颜色    /    截面    /    信号", wire_width, 11, "center")
        _text(c, end_x, body + 10, "对端位号及端子    /    层及侧别    /    器件", RIGHT - end_x, 11, "center")
        c.rect(LEFT, body - h, pin_x - LEFT, h + _DEVICE_HEADER)
        c.line(LEFT + 149, body, LEFT + 149, body - h)
        overlay = _board_key(d,idx) if h>140 else None
        pad = 32 if overlay else 9
        if not picture(c, d, idx.root, LEFT + 9, body - h + pad, 131, h - 2*pad, fit=True, rotate=False, overlay=overlay):
            _text(c, LEFT + 9, body - h / 2, d["model"] or d["tag"], 131, 13, "center")

        spacing = h / len(rows)
        y = body
        for pid, group in groupby(rows, key=lambda row: row[0]["id"]):
            branches = list(group)
            center = y - len(branches) * spacing / 2
            pin, wire, _ = branches[0]
            _text(c, LEFT + 161, center - 4, idx.point(pid), 86, 14)
            _text(c, LEFT + 251, center - 4, pin["role"] or PENDING, 76, 12, "center")
            _text(c, LEFT + 333, center - 4, idx.side(pid), 79, 11, "right")
            c.saveState()
            c.setFillGray(0 if wire else 1)
            c.circle(pin_x, center, 3.5, fill=1)
            c.restoreState()
            if not wire:
                state = _unused(pin)
                _text(c, pin_x + 18, center - 4, state, 120, 11)
            for i, (_, w, other) in enumerate(branches):
                if not w:
                    continue
                row_y = y - (i + .5) * spacing
                c.saveState()
                c.setLineWidth(1.8)
                c.setStrokeColor(_wire_color(w))
                c.line(pin_x + 3, center, pin_x + 20, row_y)
                c.line(pin_x + 20, row_y, end_x, row_y)
                c.restoreState()
                area = idx.area_label(w)
                label = f"{w['no'] or '线号待核实'}     {w['color'] or '颜色待核实'}     {area}     {w['signal']}"
                _text(c, wire_x, row_y + 5, label, wire_width, 12, "center")
                kind = idx.a["routes"][w["id"]]["type"]
                _text(c, wire_x, row_y - 12, f"{kind}     逐线见第 {wire_pages[w['id']]} 页", wire_width, 10, "center")
                box_h = min(38, spacing - 7)
                c.rect(end_x, row_y - box_h / 2, RIGHT - end_x, box_h)
                if other in idx.pins:
                    c.circle(end_x, row_y, 3, fill=1)
                    _text(c, end_x + 12, row_y - 4, idx.point(other), 90, 14)
                    _text(c, end_x + 107, row_y - 4, idx.side(other), 80, 11, "center")
                    _text(c, end_x + 193, row_y - 4, idx.pins[other][0]["name"], 95, 12, "right")
                else:
                    _text(c, end_x + 12, row_y - 4, idx.point(other), RIGHT - end_x - 24, 11)
            y -= spacing * len(branches)
        top = body - h - _DEVICE_GAP


def _electrical(doc):
    c, idx = doc.c, doc.idx
    if idx.p.get("fixture") in ("voice","assembled"):
        if __package__:
            from .vcm_sheet import cabinet_sheet
        else:
            from vcm_sheet import cabinet_sheet
        cabinet_sheet(doc)
    if idx.p.get("fixture")=="opta-io":
        if __package__:
            from .cabinet_sheet import cabinet_sheet
        else:
            from cabinet_sheet import cabinet_sheet
        cabinet_sheet(doc)
    routes = idx.a["routes"]
    groups = [(kind, chunk) for kind in WIRE_TYPES
              for chunk in _chunks([w for w in idx.p["wires"] if routes[w["id"]]["type"] == kind], 3)]
    pages = _device_pages(idx)
    first_wire = doc.number + len(pages) + 1
    wire_pages = {w["id"]: n for n, (_, chunk) in enumerate(groups, first_wire) for w in chunk}
    terminals = _chunks(list(idx.terminals(strips_only=True)), 20)
    references = {(pin["id"], wire["id"]): n for n, chunk in enumerate(terminals, first_wire + len(groups))
                  for _, pin, wire, _ in chunk if wire}
    note = "工作台连接示意，未生成 EPLAN 原生原理图。器件外观为参考，端子按工程定义标注。"
    strips = [d for d in idx.devices.values() if d["kind"] == "terminal"]
    note += ("X1 为演示贯通端子排，同层同号内外侧成对贯通，异号独立。"
             if any(d["tag"]=="X1" and d["source"].startswith("软件演示贯通端子排") for d in strips)
             else "UT 每片 A、B 贯通。XP、XM 各五片桥接，X3.1–2 与 X4.1–2 分别桥接。其余普通片独立。" if idx.p.get("fixture")=="voice" else "UT 单片 A、B 贯通，XP、XM 每五片按桥接表相连。现场接口从 B 端引出，PE 端子经接地导轨连接。" if idx.p.get("fixture")=="assembled" else "PTFIX 每块六孔内部共电位，工程孔号上排 1–3、下排 4–6。" if any(product(d) and product(d).get("common") for d in strips) else "内部导通关系待核实。")

    def endpoint(wire, key, x, y):
        pid = wire[key]
        c.rect(x, y - 29, 277, 58)
        title = idx.point(pid)
        detail = "原接点丢失，请重新指定"
        if pid in idx.pins:
            d, pin = idx.pins[pid]
            title += "    " + idx.side(pid)
            detail = f"{d['name']}    回路 {d['circuit'] or PENDING}    {pin['role'] or PENDING}"
        ref = references.get((pid, wire["id"]))
        if ref:
            title += f"    端子见第 {ref} 页"
        _text(c, x + 8, y + 5, title, 261, 12)
        _text(c, x + 8, y - 16, detail, 261, 10)

    for page in pages:
        _device_connections(doc, page, wire_pages)
    for kind, wires in groups:
        doc.page("工作台连接图   /   " + kind, note)
        for i, w in enumerate(wires):
            y = TOP - 45 - i * 83
            endpoint(w, "from", LEFT, y)
            endpoint(w, "to", RIGHT - 277, y)
            x1, x2 = LEFT + 277, RIGHT - 277
            c.line(x1, y, x2, y)
            for x in (x1, x2):
                c.circle(x, y, 2.5, fill=1)
            area = idx.area_label(w)
            specs = f"{w['no']}    {w['signal']}    {w['color']}    {area}" 
            _text(c, x1 + 12, y + 8, specs, x2 - x1 - 24, 13, "center")
            desc = "    ".join(v for v in (w["stage"], w["bundle"], w["cable"], w["core"], w["note"]) if v)
            _text(c, x1 + 12, y - 17, desc, x2 - x1 - 24, 10, "center")
        _route_detail(doc,wires,kind)
    for chunk in terminals:
        doc.page("端子排   /   内外侧与跳线索引", note)
        rows = [["位号", "端子号", "层号", "侧别", "接点角色", "线号", "对端及层侧", "线别 / 跳线说明", "接线图"]]
        for d, pin, w, other in chunk:
            link, desc, ref = "", _unused(pin), ""
            if w:
                link = idx.point(other) + "   " + idx.side(other)
                desc = routes[w["id"]]["type"]
                if any("跳线" in w[k] for k in ("stage", "signal", "note")):
                    desc = "跳线"
                elif other in idx.pins and idx.pins[other][0]["kind"] == "terminal":
                    desc = "端子互连，跳线待核实"
                ref = f"第 {wire_pages[w['id']]} 页"
            rows.append([d["tag"], pin["no"], pin["layer"], pin["side"], pin["role"],
                         w["no"] if w else "", link, desc, ref])
        for i, row in enumerate(rows):
            x, y = LEFT, TOP - 31 * (i + 1)
            for value, width in zip(row, (98, 85, 66, 88, 122, 107, 252, 201, RIGHT - LEFT - 1019)):
                c.rect(x, y, width, 31)
                _text(c, x + 5, y + 12, value, width - 10, 11)
                x += width
    if terminals and len(terminals[-1])<=9:
        unused = [(d,pin) for d,pin in idx.unwired() if d["kind"]!="terminal"]
        if unused and len(unused)<=9:
            y = TOP-31*(len(terminals[-1])+1)-38
            _text(c,LEFT,y,"其他器件未接端子",300,14)
            _text(c,LEFT+310,y,"逐项核对是否需要接线，未按端子名称推断导通关系。",RIGHT-LEFT-310,11,"right")
            rows=[["位号","器件","端子","层及侧别","角色","所属回路","状态"]]
            rows+=[[d["tag"],d["name"],t["no"],idx.side(t["id"]),t["role"],d["circuit"],
                    _unused(t)] for d,t in unused]
            for row in rows:
                x,y=LEFT,y-29
                for val,width in zip(row,(98,218,112,156,187,186,RIGHT-LEFT-957)):
                    c.rect(x,y-8,width,29)
                    _text(c,x+6,y+2,val,width-12,11)
                    x+=width
    if not pages and not groups and not terminals:
        doc.page("工作台连接图", note)
        _text(c, LEFT, TOP - 25, "本版尚未布置端子排或连接导线。", RIGHT - LEFT)


def _credits(doc):
    # 随图列出本次使用的品牌素材。链接指向原作与该图片的许可。
    used = {}
    for d in doc.idx.devices.values():
        record=product(d)
        if record and not d.get("photoFile"):
            used.setdefault(d["catalogId"],(record,[]))[1].append(d["tag"])
    for chunk in _chunks(list(used.values()), 14):
        doc.page("器件图片来源", "点击器件型号打开厂商资料，点击来源链接查看照片或正视参考图的依据。")
        for i,(item,tags) in enumerate(chunk):
            y=TOP-i*47
            doc.c.line(LEFT,y,RIGHT,y)
            _text(doc.c,LEFT+4,y-18,_join(tags)+"    "+item["brand"]+"    "+item["model"],460,12)
            if item.get("doc"):
                doc.c.linkURL(item["doc"],(LEFT,y-21,LEFT+460,y-2),relative=0)
            _text(doc.c,LEFT+4,y-35,item["author"]+"    "+item["license"],460,10)
            license=item["license"]
            if license.startswith("CC "):
                _,code,version=license.split()
                doc.c.linkURL("https://creativecommons.org/licenses/"+code.lower()+"/"+version+"/",(LEFT,y-42,LEFT+460,y-21),relative=0)
            elif license=="GPL-3.0":
                doc.c.linkURL("https://www.gnu.org/licenses/gpl-3.0.html",(LEFT,y-42,LEFT+460,y-21),relative=0)
            _text(doc.c,LEFT+475,y-18,item["view"]+(" · 正面投影" if item.get("panes") else " · 局部取景" if item["crop"] else " · 缩放"),550,11)
            _text(doc.c,LEFT+475,y-35,item["url"],RIGHT-LEFT-480,9)
            doc.c.linkURL(item["url"],(LEFT+475,y-44,RIGHT,y-3),relative=0)


def export_package(directory: Path, project: dict, analysis: dict, *, asset_root=None) -> list[str]:
    """在空目录写入三张 PDF 图纸和三份工作簿，不创建原生工程。"""
    export_tables(directory, project, analysis)
    idx = _Index(project, analysis, asset_root)
    for name, draw in zip(DRAWINGS, (_manifest, _layout, _electrical)):
        with (directory / name).open("xb") as output:
            c = canvas.Canvas(output, pagesize=PAGE)
            doc=_Drawing(c, idx, Path(name).stem)
            draw(doc)
            if draw in (_layout, _electrical):
                _credits(doc)
            c.save()
    return [*DRAWINGS, *TABLES]
