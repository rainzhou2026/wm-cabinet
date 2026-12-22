"""从 Phoenix Contact 的 UT 2,5 产品页核对彩色贯通端子和对应的原厂照片。"""
from html.parser import HTMLParser
from io import BytesIO
import json
import re
import unicodedata

from PIL import Image

if __package__:
    from . import appearance, oem_rules
    from .front_pdf import _projector
else:
    import appearance, oem_rules
    from front_pdf import _projector


# 同系列的 PE、FE 与灰色端子不在此表中。原图编号决定能否使用已有的投影坐标。
_VARIANTS = {
    "BU": ("3044089", "蓝", "blue",   "222646"),
    "RD": ("3045062", "红", "red",    "234558"),
    "BK": ("3045088", "黑", "black",  "237646"),
    "BN": ("3044077", "棕", "brown",  "233794"),
    "GN": ("3045091", "绿", "green",  "270472"),
    "OG": ("3045046", "橙", "orange", "231442"),
    "VT": ("3044078", "紫", "violet", "215800"),
    "WH": ("3045075", "白", "white",  "239492"),
    "YE": ("3045059", "黄", "yellow", "264428"),
}
ORDERS = {suffix: data[0] for suffix, data in _VARIANTS.items()}
_PRODUCT = "https://www.phoenixcontact.com/en-us/products/feed-through-terminal-block-ut-25-"
_MEDIA = "https://caas.phoenixcontact.com/caas/v1/stable/media/{}/full/b1500?format=jpg"


def resolve(code):
    if not isinstance(code, str) or len(code) > 90:
        return None
    text = unicodedata.normalize("NFKC", code).strip().upper()
    match = re.fullmatch(r"UT *2[,.]5 *([A-Z]{2})", text)
    for suffix, order in ORDERS.items():
        if text == order or (match and match[1] == suffix):
            return "UT 2,5 " + suffix, order


def supports(code):
    return resolve(code) is not None


class _Product(HTMLParser):
    """读本页标题、技术数据表和图片库，忽略同系列其他型号的链接。"""
    def __init__(self):
        super().__init__()
        self.title = self.tag = self.key = ""
        self.cells = []
        self.values = {}
        self.photos = {}

    def handle_starttag(self, tag, attrs):
        if tag == "table":
            self.key = ""
        if tag == "tr":
            self.cells = []
        if tag in ("title", "td"):
            self.tag, self.text = tag, []
        if tag == "div" and not self.photos:
            gallery = dict(attrs).get("data-pictures")
            if gallery:
                try:
                    self.photos = {p.get("altTag"): p.get("extraLargeSrc") for p in json.loads(gallery)}
                except (ValueError, AttributeError, TypeError) as exc:
                    raise ValueError("菲尼克斯原厂图库数据不完整") from exc

    def handle_data(self, data):
        if self.tag:
            self.text.append(data)

    def handle_endtag(self, tag):
        if tag == self.tag:
            value = " ".join("".join(self.text).split())
            self.tag = ""
            if tag == "title":
                self.title = value
            else:
                self.cells.append(value)
        if tag == "tr" and len(self.cells) == 2:
            # 合并表格首列时，官网在后续行用空单元格保留列位。
            self.key = self.cells[0] or self.key
            self.values.setdefault(self.key, set()).add(self.cells[1])


def _verify(page, model, order, color, url):
    if page.title != f"{model} - Feed-through terminal block - {order} | Phoenix Contact":
        raise ValueError("菲尼克斯产品页未能确认完整型号和订货号")
    if page.photos.get(f"Product photo Feed-through terminal block {model}") != url:
        raise ValueError("原厂照片与单片投影标定不符")
    checks = {
        "Number of connections": "2", "Potentials": "1", "Connection method": "Screw connection",
        "Width": "5.2 mm", "Height": "47.7 mm", "Depth on NS 35/7,5": "47.5 mm",
        "Nominal current": "24 A", "Screw thread": "M3", "Stripping length": "9 mm",
        "Tightening torque": "0.5 ... 0.6 Nm",
        "Flexible conductor cross-section (ferrule with plastic sleeve)": "0.14 mm² ... 2.5 mm²",
    }
    for key, value in checks.items():
        if page.values.get(key) != {value}:
            raise ValueError(f"原厂技术数据缺失或与 UT 2,5 不符 · {key}")
    if {s.split(" (")[0] for s in page.values.get("Color", ())} != {color}:
        raise ValueError("原厂颜色与端子型号不符")
    if "Plug-in bridge / FBS 5-5 / 3030190" not in page.values.get("List of bridges", ()):
        raise ValueError("原厂技术数据未能确认 FBS 5-5 五位桥接件")
    return [order, model, *(f"{key} {value}" for key, value in checks.items()),
            "Plug-in bridge / FBS 5-5 / 3030190"]


def _projection(suffix):
    """1500 像素原图中最前一片的起点、两处斜肩、终点及相邻片位移。"""
    if suffix == "BU":
        edge, dx, dy = [[512, 804], [600, 715], [889, 767], [983, 890]], 23, -28
    elif suffix == "VT":
        edge, dx, dy = [[495, 782], [585, 693], [881, 746], [980, 871]], 24, -30
    else:
        edge, dx, dy = [[492, 818], [576, 731], [856, 781], [949, 899]], 23, -28
    other = [[x + dx, y + dy] for x, y in edge]
    stops = [0, 0.225, 0.775, 1]
    panes = [dict(quad=[edge[i], other[i], other[i+1], edge[i+1]], span=stops[i:i+2])
             for i in range(3)]
    x, y = edge[0][0], other[1][1]
    return [x, y, other[-1][0] - x, edge[-1][1] - y], panes


def _check_photo(data, center, rows):
    source, _, _ = _projector(center["quad"])
    start, end = center["span"]
    try:
        with Image.open(BytesIO(data), formats=("JPEG",)) as photo:
            if (photo.mode != "RGB" or photo.size != (1500, 1500)
                    or photo.getexif().get(274, 1) != 1):
                raise ValueError("原厂端子照片的格式或尺寸已变化，需重新标定投影")
            # 同一 URL 可能换图。两处螺钉孔都应比孔口两边的绝缘外壳暗。
            for y, _, positions in rows:
                sx, sy = map(round, source(positions[0], (y - start) / (end - start)))
                hole = sum(photo.getpixel((sx, sy)))
                if any(sum(photo.getpixel((sx + 34*i, sy + 6*i))) < hole + 45 for i in (-1, 1)):
                    raise ValueError("原厂端子照片与螺钉孔位置不符")
    except OSError as exc:
        raise ValueError("无法读取原厂端子照片") from exc


def verify(code, fetch):
    """同一型号技术数据表同时核实导轨包络和单根带绝缘套管形端头的工艺。"""
    identity = resolve(code)
    if not identity:
        raise ValueError("未识别的 UT 2,5 彩色端子型号或订货号")
    model, order = identity
    suffix = model[-2:]
    _, color, english, media = _VARIANTS[suffix]
    doc = _PRODUCT + suffix.lower() + "-" + order
    url = _MEDIA.format(media)
    page = _Product()
    page.feed(fetch(doc).decode("utf-8"))
    page.close()
    fields = _verify(page, model, order, english, url)
    crop, panes = _projection(suffix)
    rows = [[0.306, ["A/上端贯通"], [0.5]], [0.693, ["B/下端贯通"], [0.5]]]
    item = dict(
        group="接线端子", tag="X", kind="terminal", profile="feed-through",
        name=f"{color}色螺钉贯通端子", brand="菲尼克斯 Phoenix Contact", model=model, order=order,
        aliases=[model.replace(",", ".")], facts={"color": color, "current_a": 24},
        mount="导轨", size=[5.2, 47.7, 47.5], dimensionSource="原厂单片尺寸，深度含 NS 35/7.5 导轨",
        doc=doc, manual=doc + "?type=pdf", author="Phoenix Contact", license="厂商资料",
        url=url, image=f"phoenix-{order}.jpg", crop=crop, panes=panes,
        view="原厂成排产品图，取单片投影，接点按螺钉中心标定",
        rows=rows,
        evidence=[dict(url=doc, match=fields)],
        audit=dict(reference=f"{model} · 连接数据和尺寸表，含 NS 35/7.5 导轨，A、B 为上下贯通工程孔号",
                   terms=[dict(range=[0.14, 2.5], method="单根软线带绝缘套管形端头，剥线 9 mm，M3 螺钉 0.5–0.6 N·m")]),
        electrical=("A、B 为工程孔号，单片上下贯通，额定 24 A。相邻片独立，可用 FBS 5-5"
                    "（3030190）桥接五片。单根软线带绝缘冷压端头 0.14–2.5 mm²，"
                    "剥线 9 mm，M3 螺钉 0.5–0.6 N·m。"),
    )
    return oem_rules.attach(item)


def check_local(item, expected):
    """补核旧档案时保留原图，仅复核标定参数和实物螺钉孔。"""
    model, _ = resolve(expected["order"])
    suffix = model[-2:]
    if (item["url"] != _MEDIA.format(_VARIANTS[suffix][3])
            or (item["crop"], item["panes"]) != _projection(suffix)):
        raise ValueError("原厂端子照片或投影标定已变化")
    path = appearance.image_path(item)
    if not path:
        raise ValueError("缺少已入库的端子原图")
    _check_photo(path.read_bytes(), item["panes"][1], item["rows"])


def discover(code, fetch):
    item = verify(code, fetch)
    data = fetch(item["url"])
    _check_photo(data, item["panes"][1], item["rows"])
    return item, {item["image"]: data}
