"""整柜 A3 总览页。器件、跨区路径及桥接位置与交互图共用同一工程快照。"""
from math import hypot

from PIL import Image

if __package__:
    from .appearance import image_path, picture, product
    from .engine import size, world
else:
    from appearance import image_path, picture, product
    from engine import size, world


def _front(c, d, x, y, diameter):
    """仅在门外视图显示操作面，夹取原图的圆形区域。"""
    record = product(d)
    if not record or not record.get("faceImage"):
        return False
    path = image_path(record,"faceImage")
    with Image.open(path) as image:
        iw, ih = image.size
    sx, sy, sw, sh = record["faceCrop"]
    c.saveState()
    clip = c.beginPath()
    clip.circle(x, y, diameter / 2)
    c.clipPath(clip, stroke=0)
    c.drawImage(str(path), x - diameter * (.5 + sx / sw), y + diameter * (.5 - (ih - sy) / sh),
                iw * diameter / sw, ih * diameter / sh, mask="auto")
    c.restoreState()
    return True


def _tube(points, length, height, occupied):
    """从线头向内寻找可容纳完整线号的直线段，密排端子上的相邻线号错开。"""
    best, distance = None, 0
    for (x, y), (u, v) in zip(points, points[1:]):
        span = hypot(u-x, v-y)
        if span == 0:
            continue
        vertical = abs(v-y) > abs(u-x)
        w, h = (height, length) if vertical else (length, height)
        start = length / 2 + (2.6 if not distance else .6)
        # 极短引线也要能在端点旁标号。优先使标签完全落在线段上。
        offset = min(start, max(span / 2, start - 2))
        while True:
            cx, cy = x + (u-x)*offset/span, y + (v-y)*offset/span
            area = (cx - w/2, cy - h/2, cx + w/2, cy + h/2)
            hits = sum(1 for a, b, r, t in occupied if a < area[2] and b < area[3]
                       and r > area[0] and t > area[1])
            cost = hits * 1000 + max(0, offset + length/2 - span) * 10 + distance + offset
            if not best or cost < best[0]:
                best = cost, cx, cy, vertical
            if not hits or offset + length/2 + 3 > span or distance + offset > 55:
                break
            offset += 3
        distance += span
        if distance > 55 or best[0] < distance:
            break
    if best:
        return best[1:]


def _index(c, idx, view, text, x, top, width, height):
    """横向空白足够时标出整柜的实物位号，门内外同一器件只列一次。"""
    groups = {"安装板": {}, "柜门": {}, "现场": {}, "接线端子": {}}
    for item in view["items"]:
        d = idx.devices[item["id"]]
        if item["mode"] == "face" or d["kind"] in ("rail", "duct") or d.get("boundary"):
            continue
        key = {"panel": "安装板", "door": "柜门", "field": "现场"}[d["face"]]
        tag = d["tag"]
        if d["kind"] == "terminal":
            key, tag = "接线端子", tag.split(".")[0]
        groups[key].setdefault((tag, d["name"], d["model"]), []).append(d["tag"])

    count = sum(len(row) + 1.5 for row in groups.values() if row)
    step = min(26, (height-76)/max(1, count))
    y = top
    c.setFillGray(.06)
    for heading, items in groups.items():
        if not items:
            continue
        c.setStrokeGray(.46)
        c.setLineWidth(.55)
        c.line(x, y, x+width, y)
        text(c, x, y-step*.79, heading, width, min(12, step*.65))
        y -= step*1.4
        for (tag, name, model), tags in items.items():
            title = "、".join(tags)
            if len(tags) > 1 and all(t.rpartition(".")[2].isdigit() for t in tags):
                numbers = sorted(int(t.rpartition(".")[2]) for t in tags)
                if numbers == list(range(numbers[0], numbers[-1]+1)):
                    title = f"{tag}.{numbers[0]}–{tag}.{numbers[-1]}"
            line = min(step*.55, 10)
            text(c, x, y-step*.58, title + "    " + name, width*.51, line)
            text(c, x+width*.53, y-step*.58, model, width*.47, line, "right")
            y -= step
        y -= step*.1
    bridges = "、".join(dict.fromkeys(b["label"] for b in view.get("bridges", []) if b.get("label")))
    if bridges:
        c.setFillColor("#F6BD54")
        c.rect(x, y-16, 17, 5, fill=1, stroke=0)
        c.setFillGray(.06)
        text(c, x+24, y-17, "桥接片    " + bridges, width-24, 10)
        text(c, x, y-36, "按横条范围安装桥接片，各组之间断开。", width, 9.5)


def cabinet_sheet(doc):
    if __package__:
        from .production import LEFT, RIGHT, TOP, BOTTOM, _text, _wire_color
    else:
        from production import LEFT, RIGHT, TOP, BOTTOM, _text, _wire_color

    c, idx = doc.c, doc.idx
    view = idx.a["overview"]
    routes = view["routes"]
    wires = [wire for wire in idx.p["wires"] if routes.get(wire["id"])]
    note = (f"共 {len(idx.p['wires'])} 根线，图示 {len(wires)} 根。"
            "圆点表示接线位置，交叉处不相接。按两端线号查后页接点和端子表。"
            + ("柜门内外使用相同位号，现场器件局部放大。" if idx.p.get("fixture")=="voice" else "各路现场接口见端子表，桥接片以黄色横条表示。"))
    doc.page("整柜实物接线图", note)
    c.saveState()
    floor = BOTTOM + 31
    scale = min((RIGHT-LEFT) / view["w"], (TOP-6-floor) / view["h"])
    remaining = RIGHT-LEFT-scale*view["w"]
    sidebar = min(342, remaining-27) if remaining >= 240 else 0
    left = LEFT + (remaining - (sidebar+27 if sidebar else 0))/2
    top = (TOP - 6 + floor + scale * view["h"]) / 2

    def point(x, y):
        return left + scale*x, top - scale*y

    def box(x, y, w, h, gray=1, edge=None):
        c.setFillGray(gray)
        if edge is not None:
            c.setStrokeGray(edge)
            c.setLineWidth(.45)
        c.rect(x, y, w, h, fill=1, stroke=int(edge is not None))
        c.setFillGray(.06)

    occupied, plates, strips = [], [], []

    def label(text, x, y, width, height, font, vertical=False, edge=.38, clear=True):
        c.saveState()
        c.translate(x, y)
        if vertical:
            c.rotate(90)
        if clear:
            box(-width/2, -height/2, width, height, edge=edge)
        _text(c, -width/2+.7, -font*.32, text, width-1.4, font, "center")
        c.restoreState()
        if vertical:
            width, height = height, width
        occupied.append((x-width/2, y-height/2, x+width/2, y+height/2))

    for area in view["areas"]:
        x, y = point(area["x"], area["y"])
        w, h = scale*area["w"], scale*area["h"]
        box(x, y-h, w, h, .966, .45)
        title = area["label"]
        width = min(w-8, 11*len(title) + 10)
        label(title, x+5+width/2, y, width, 12, 9.5, edge=None)

    def layer(item):
        return idx.devices[item["id"]]["kind"] not in ("rail", "duct")

    for item in sorted(view["items"], key=layer):
        d = idx.devices[item["id"]]
        x, y = point(item["x"], item["y"])
        w, h = scale*item["w"], scale*item["h"]
        mid = x + w/2
        tag = item.get("tag", d["tag"])
        if item["mode"] == "face":
            diameter = min(w, h)
            if not _front(c, d, mid, y-h/2, diameter):
                c.circle(mid, y-h/2, diameter/2)
            plates.append((tag, mid, y-h/2-diameter/2-6, max(w, 23), 10, 8, False, None))
            continue
        if d.get("boundary"):
            box(x, y-h, w, h, 1, .3)
            name = tag + "  " + d["name"]
            above=d["pins"][0]["y"]>d["h"]/2
            plates.append((name, mid, y+5.5 if above else y-h-5.5, min(max(w, 36), 9*len(name)), 10, 8, False, None))
            dw, dh = size(d)
            for pin in d["pins"]:
                px, py = world(d, pin["x"], pin["y"])
                xx = x + w*(px-d["x"])/dw
                yy = y - h*(py-d["y"])/dh
                width = min(max(9, w/len(d["pins"])), 30)
                plates.append((pin["no"], xx, yy + (-6 if yy > y-h/2 else 6),
                               width, 8, 7, False, None))
            continue
        if not layer(item):
            box(x, y-h, w, h, .89, .62)
            if picture(c, d, idx.root, x, y-h, w, h):
                c.saveState()
                c.setFillAlpha(.45 if d["kind"] == "rail" else .72)
                box(x, y-h, w, h, .98)
                c.restoreState()
            continue
        box(x, y-h, w, h, 1, .45)
        if not picture(c, d, idx.root, x, y-h, w, h, exact=True):
            _text(c, x+1, y-h*.76, d["model"], w-2, 8, "center")
        if d.get("catalogId")=="vcma-escon" and not d["rotation"]:
            box(x+5*scale,y-49*scale,18*scale,8*scale,.17)
            for t in d["pins"]:
                if t["no"].startswith("J4."):
                    box(x+(t["x"]-.6)*scale,y-(t["y"]+.6)*scale,1.2*scale,1.2*scale,.92)
            plates.append(("J4",x+29*scale,y-45*scale,9,7,6))
        if d["kind"] == "terminal" and min(w, h) < 16:
            gap = min(18, max(w, h)*.29)
            narrow = min(7, min(w, h)*.93)
            strips.append((tag, mid, y-h/2, gap, narrow, narrow*.89, w < h))
        else:
            title = tag + "   " + d["model"] if not sidebar and w > 92 else tag
            width = min(w-1, max(20, 5.3*len(title) + 6))
            cy = y - h * (.62 if d["face"] == "door" else .5)
            if d.get("catalogId")=="vcma-escon":cy+=h*.25
            if d["face"]=="door":
                mid+=(-1 if d["pins"] and d["pins"][0]["x"]>d["w"]*.45 else 1)*(w/2+13)
            if d["face"]=="field" and d["pins"]:cy=y-h-5.5
            plates.append((title, mid, cy, width, 11, 8.5))

    c.setLineCap(1)
    c.setLineJoin(1)
    ends = []
    colors = {}

    def conductor(path, name, color, width):
        c.setStrokeColor(color)
        c.setLineWidth(width)
        c.drawPath(path)
        if name == "黄绿双色":
            c.saveState()
            c.setStrokeColor("#F2D340")
            c.setDash(2.3, 3.5)
            c.drawPath(path)
            c.restoreState()

    for wire in wires:
        diameter = wire.get("outerDiameter") or .8+(4*(wire.get("area") or .5)/3.14159)**.5
        stroke = min(1.65, max(.72, scale*diameter*.69))
        pts = [point(p["x"], p["y"]) for p in routes[wire["id"]]]
        path = c.beginPath()
        path.moveTo(*pts[0])
        for at in pts[1:]:
            path.lineTo(*at)
        color = _wire_color(wire)
        colors[wire["color"]] = color
        c.setStrokeColor("#FFFFFF")
        c.setLineWidth(stroke + .87)
        c.drawPath(path)
        conductor(path, wire["color"], color, stroke)
        for points in (pts, pts[::-1]):
            ends.append((wire["no"], color, points))
            x, y = points[0]
            occupied.append((x-2, y-2, x+2, y+2))

    # 让桥接条横跨各片的白色标记底板，再写位号。桥接组的名称集中在侧栏。
    for plate in plates:
        label(*plate)
    for _, x, y, width, height, _, vertical in strips:
        if vertical:
            width, height = height, width
        box(x-width/2, y-height/2, width, height, edge=.38)
    for bridge in view.get("bridges", []):
        a, y = point(bridge["x1"], bridge["y"])
        b, _ = point(bridge["x2"], bridge["y"])
        c.setStrokeColor("#F6BD54")
        c.setLineWidth(3.3)
        c.line(a, y, b, y)
    for strip in strips:
        label(*strip, clear=False)

    for number, color, points in ends:
        pos = _tube(points, 14, 5.9, occupied)
        if pos:
            x, y, vertical = pos
            label(number, x, y, 14, 5.9, 5.5, vertical, None)
        c.setStrokeGray(1)
        c.setLineWidth(.55)
        c.setFillColor(color)
        c.circle(*points[0], min(1.8, max(1.15, 1.35*scale)), fill=1)

    def keybox(y, title, rows, width):
        x,y=point(0,y)
        c.setStrokeGray(.4)
        c.line(x,y,x+scale*width,y)
        _text(c,x+3,y-14,title,scale*width-6,10)
        for i,(code,line) in enumerate(rows):
            _text(c,x+3,y-31-i*15,code,52,9)
            _text(c,x+57,y-31-i*15,line,scale*width-59,9)
    if idx.p.get("fixture")=="voice":
        keybox(492,"回路与设备",[
            ("A1 → U1","AO0 对 GND 发送电流指令，5 V 为预设零点。"),
            ("SB2","常闭触点串入使能，DI1 回读使能电平。"),
            ("HL2 / HL3","绿色表示运行指令，红色由驱动器故障输出点亮。"),
            ("K1","X2 接单端 TTL，X4 的 A、B、Z 送 A1 的 J10。"),
            ("J4 / K1","侧向端子按手册接线面展开。")],388)
        keybox(view["areas"][-1]["y"]+20,"现场电缆",[
            ("CB1","两芯屏蔽，电机为原厂侧照。"),
            ("L1 / L2","工程引线号，现场核对机械正向。"),
            ("CB2","五芯屏蔽，接 EM1 读头。"),
            ("SH1 / SH2","图示屏蔽层，现场端独立绝缘。"),
            ("B2","尺带无电气接点。")],288)
    if sidebar:
        _index(c, idx, view, _text, left+scale*view["w"]+27, top, sidebar, top-floor)

    # 图例只取本页绘制的线色，和逐线图共用配色。
    c.setStrokeGray(.45)
    c.setLineWidth(.6)
    c.line(LEFT, BOTTOM+21, RIGHT, BOTTOM+21)
    c.setFillGray(.06)
    _text(c, LEFT, BOTTOM+3, "线色", 33, 10)
    width = min(77, (RIGHT-LEFT-305) / max(1, len(colors)))
    for i, (name, color) in enumerate(colors.items()):
        x = LEFT + 34 + i*width
        path = c.beginPath()
        path.moveTo(x, BOTTOM+6)
        path.lineTo(x+14, BOTTOM+6)
        conductor(path, name, color, 2.7)
        _text(c, x+19, BOTTOM+3, name, width-21, 9)
    _text(c, RIGHT-265, BOTTOM+3, "UT 端子单片上下贯通，A 在上、B 在下。", 265, 9, "right")
    c.restoreState()
