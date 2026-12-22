"""整柜实物接线图。位置来自工程坐标，接线来自同一版布线结果。"""
from collections import Counter

if __package__:
    from .engine import size, world
    from .appearance import picture
else:
    from engine import size, world
    from appearance import picture


def cabinet_sheet(doc):
    if __package__:
        from .production import LEFT, RIGHT, TOP, BOTTOM, _text, _wire_color
    else:
        from production import LEFT, RIGHT, TOP, BOTTOM, _text, _wire_color

    c, idx = doc.c, doc.idx
    panel, wires = idx.p["panel"], idx.p["wires"]
    routes = idx.a["routes"]
    items = [d for d in idx.p["devices"] if d["face"] == "panel"]
    note = (f"安装板正视    {panel['w']} × {panel['h']} mm      "
            "按线头编号查右表，两端圆点表示接入位置，线槽内交叉处不连接。")
    if len(wires) > 50:
        note += "    右表列出前 50 根，完整记录见《接线与线号》。"
    missing = sum(not routes.get(w["id"], {}).get("front") for w in wires)
    if missing:
        note += f"    {missing} 根无安装板路径，见接线表。"
    doc.page("整柜实物接线图", note)

    table = RIGHT - 529
    scale = min((table - LEFT - 17) / panel["w"], (TOP - BOTTOM) / panel["h"])
    pw, ph = panel["w"] * scale, panel["h"] * scale
    left, top = (LEFT + table - 17 - pw) / 2, (TOP + BOTTOM + ph) / 2

    def point(x, y):
        return left + x * scale, top - y * scale

    def box(x, y, w, h, tone, edge=None):
        c.setFillGray(tone)
        if edge is not None:
            c.setStrokeGray(edge)
            c.setLineWidth(.45)
        c.rect(x, y, w, h, stroke=int(edge is not None), fill=1)
        c.setFillGray(.06)

    c.saveState()
    box(left, top - ph, pw, ph, .95, .32)
    frame = c.beginPath()
    frame.rect(left, top - ph, pw, ph)
    c.clipPath(frame, stroke=0)
    labels = []
    for d in sorted(items, key=lambda d: d["kind"] not in ("rail", "duct")):
        x, y = point(d["x"], d["y"])
        w, h = [n * scale for n in size(d)]
        kind = d["kind"]
        if d.get("boundary"):
            _text(c, left + 4, y - h * .66, d["tag"] + "   进线分界", x - left - 18, 10, "center")
            for pin in d["pins"]:
                px, py = point(*world(d, pin["x"], pin["y"]))
                box(px - 12, py, 24, h, 1, .48)
                _text(c, px - 11, py + h / 2 - 3, pin["no"], 22, 10, "center")
            continue
        if kind in ("rail", "duct"):
            box(x, y - h, w, h, .86, .61)
            if picture(c, d, idx.root, x, y - h, w, h):
                c.saveState()
                c.setFillAlpha(.27 if kind == "rail" else .65)
                box(x, y - h, w, h, .96)
                c.restoreState()
            continue

        box(x + 1.7, y - h - 1.7, w, h, .68)
        box(x, y - h, w, h, .99, .36)
        if not picture(c, d, idx.root, x, y - h, w, h):
            _text(c, x + 1, y - h * .65, d["model"], w - 2, 9, "center")
        module = d.get("catalogId") in ("opta-03", "opta-variants")
        labels.append((d["tag"] + ("   " + d["order"] if module else ""), x + w / 2, y - h * (.36 if module else .5), w, module))

    ends = []
    c.setLineCap(1)
    c.setLineJoin(1)
    for wire in wires:
        pts = routes.get(wire["id"], {}).get("front")
        if not pts:
            continue
        path = c.beginPath()
        path.moveTo(*point(pts[0]["x"], pts[0]["y"]))
        for q in pts[1:]:
            path.lineTo(*point(q["x"], q["y"]))
        color = _wire_color(wire)
        for stroke, width in (("#FFFFFF", 2.35), (color, 1.24)):
            c.setStrokeColor(stroke)
            c.setLineWidth(width)
            c.drawPath(path)
        for key, q in (("from", pts[0]), ("to", pts[-1])):
            pid = wire[key]
            if pid in idx.pins and idx.pins[pid][0]["face"] == "panel":
                ends.append((wire["no"], color, *idx.pins[pid], *point(q["x"], q["y"])))

    for tag, x, y, width, module in labels:
        w, h = min(width - 2, 92 if module else 21), 15 if module else 12
        box(x - w / 2, y - h / 2, w, h, 1, .32)
        _text(c, x - w / 2 + 1, y - h * .25, tag, w - 2, h * .79, "center")

    for number, color, d, pin, x, y in ends:
        c.saveState()
        c.translate(x, y)
        if d.get("boundary"):
            c.translate(22, 8)
        else:
            # 里排输入和 FE 的线号管向面板中心排，不遮挡外排端子。
            inner = ((d.get("catalogId") == "opta-variants" and pin["no"].startswith("I"))
                     or pin["no"] == "FE")
            side = 1 if pin["y"] < d["h"] / 2 else -1
            c.rotate(-d["rotation"])
            c.translate(0, (-1 if inner else 1) * side * 10.3)
            c.rotate(90)
        box(-7.1, -3.15, 14.2, 6.3, 1)
        _text(c, -6.8, -1.85, number, 13.6, 5.45, "center")
        c.restoreState()
        c.setStrokeGray(1)
        c.setLineWidth(.7)
        c.setFillColor(color)
        c.circle(x, y, 2.05, fill=1)
    c.restoreState()

    c.saveState()
    groups = Counter(w.get("group","其他") for w in wires)
    names = {"power": "电源", "emr": "机械触点", "ssr": "固态输出"}
    summary = "     ".join(f"{names.get(k, k)}  {v}" for k, v in groups.items())
    _text(c, table, TOP - 15, "线号与接点", 132, 15)
    _text(c, table + 140, TOP - 14, f"{summary}      共 {len(wires)} 根", 389, 11, "right")

    for col in range(2):
        x, y = table + 271 * col, TOP - 26
        widths = (53, 59, 59, 87)
        def line(values, baseline, font):
            u = x
            for value, width in zip(values, widths):
                _text(c, u + 3, baseline, value, width - 6, font, "center")
                u += width
        box(x, y - 22, 258, 22, .88)
        line(("线号", "本端", "对端", "信号"), y - 14.8, 10.5)
        y -= 22
        for i, wire in enumerate(wires[25 * col:25 * (col + 1)]):
            if i % 2:
                box(x, y - 19.5, 258, 19.5, .958)
            c.setFillColor(_wire_color(wire))
            c.rect(x + 2, y - 14, 2.6, 9, fill=1, stroke=0)
            c.setFillGray(.05)
            line((wire["no"], idx.point(wire["from"]), idx.point(wire["to"]),
                  wire["signal"]), y - 13.3, 10.5)
            y -= 19.5

    y = TOP - 548
    c.setStrokeGray(.4)
    c.setLineWidth(.6)
    c.line(table, y, RIGHT, y)
    _text(c, table, y - 21, "接线核对", 180, 13)
    y -= 42
    checks = []
    for d in items:
        if d.get("boundary") and {"F1", "F2", "F3", "M", "FE"} <= {p["no"] for p in d["pins"]}:
            checks.append((d["tag"] + "   进线", "F1、F2、F3 为外部受保护的 +24 V 分支。M 为公共 0 V，FE 单独引入。"))
        if d.get("catalogId") == "opta-variants":
            checks.append((d["tag"] + "   输入", "里排上侧 I1–I10，下侧 I11–I16。按面板孔位错排读取，勿与外排混接。"))
            checks.append((d["tag"] + "   输出", "固态输出有极性。Q+ 为正电源侧，Q− 为负载侧，AUX 口不供电。"))
    if any((d.get("catalogId") or "").startswith("ptfix-") for d in items):
        checks.append(("分配端子", "每块六孔同电位。正视上排从左至右为 1、2、3，下排为 4、5、6，每孔一线。"))
    if any((d.get("catalogId") or "").startswith("ptfix-") and not d.get("photoFile") for d in items):
        checks.append(("图像来源", "Opta 采用厂商正面产品照，PTFIX 采用按厂商图生成的正视参考图。"))
    for label, detail in checks[:5]:
        _text(c, table, y, label, 79, 10.5)
        _text(c, table + 81, y, detail, 448, 10.5)
        y -= 18
    c.restoreState()
