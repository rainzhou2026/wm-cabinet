"""从施耐德 Pro-face 产品规格页采集 Harmony XB5 整件及对应的门内外原图。"""
from io import BytesIO
import json
import re

from PIL import Image
from pypdf import PdfReader
from pypdf.errors import PyPdfError

if __package__:
    from . import appearance, vcm_door, oem_rules
else:
    import appearance, vcm_door, oem_rules


_SPEC = "https://www.proface.com/en/product/spec/{}"
_MANUAL = "https://download.se.com/files?p_Doc_Ref=BRU46063"
_AC_RANGES = {"M": (230, 240, 195, 264), "G": (110, 120, 100, 132)}
_COLORS = {"White": "白", "Black": "黑", "Green": "绿", "Red": "红",
           "Orange": "橙", "Yellow": "黄", "Blue": "蓝"}
# 原厂图中心取样，仅用于发现图片错配。灯罩和按钮的蓝色渲染差别较大。
_FACE_RGB = {"白": (255, 255, 255), "黑": (36, 37, 39), "绿": (16, 125, 42),
             "红": (200, 20, 34), "黄": (255, 255, 19), "橙": (255, 104, 1),
             "蓝": (48, 178, 254)}


def supports(code):
    """只接受已标定的整灯和单触点平头按钮的完整订货号。"""
    return isinstance(code, str) and bool(re.fullmatch(
        r"XB5(?:AV[BGM][13456]|AA[1-6][12])", code.strip().upper()))


def _product(data, code):
    # 页面中还有关联产品。只读取本页 ProductBean 下同一订货号的属性和图片。
    script = re.search(rb'<script\b[^>]*\bid="__NEXT_DATA__"[^>]*>(.*?)</script>', data, re.S)
    if not script:
        raise ValueError("施耐德规格页缺少产品数据")
    page = json.loads(script[1])["props"]["pageProps"]["contents"]["data"]
    product = page["specData"]["getProductDetailByCommercialRefResponse"]["ProductBean"]
    sale = product["commercializedProduct"]
    if (product["commercialReference"] == product["productId"] == code
            and sale.get("commStatus") == "18 - End of commercialisation"):
        raise ValueError("原厂已标明该订货号停止销售，未按同系列其他型号代入")
    if (product["commercialReference"] != code or product["productId"] != code
            or sale["brand"] != "Schneider Electric" or sale["commercialized"] is not True):
        raise ValueError("施耐德规格页的订货号、品牌或销售状态不符")
    fields = {}
    for group in product["characteristicCategories"]["category"]:
        if group["name"] not in ("Main", "Complementary"):
            continue
        for field in group["characteristics"]["characteristic"]:
            values = field["values"]["value"]
            if len(values) == 1 and values[0].get("visible") is True:
                fields[field["charKey"]] = " ".join(str(values[0]["value"]).split())
    return product, fields


def _pilot(code, color, fields):
    current = re.fullmatch(r"([1-9][0-9]{0,2}) mA", fields["D_CURRENT_CONSUMPTION"])
    if not current:
        raise ValueError("原厂规格缺少指示灯的工作电流")
    ma = int(current[1])
    rating = fields["A_SUPPLY_VOLTAGE"]
    limits = fields["A_SUPPLY_VOLTAGE_LIMITS"]
    if code[-2] == "B":
        if rating != "24 V AC/DC at 50/60 Hz" or not limits.startswith("19.2…30 V DC"):
            raise ValueError("施耐德指示灯直流电压范围不符")
        item = vcm_door._part(code, color + "色指示灯 24 V")
        item.update(profile="pilot", facts=dict(color=color, output_v=24, current_ma=ma),
                    electrical=f"LED 24 V AC/DC，{ma} mA，直流范围 19.2–30 V。本柜 X1 接 +24 V，X2 接 0 V。")
        return item

    low, high, minimum, maximum = _AC_RANGES[code[-2]]
    if (rating != f"{low}...{high} V AC at 50/60 Hz"
            or limits != f"{minimum}…{maximum} V AC"):
        raise ValueError("施耐德交流指示灯的额定电压或允许范围与订货号不符")
    voltage = f"{low}–{high} V AC"
    item = vcm_door._part(code, f"{color}色指示灯 {voltage}")
    item.update(profile="pilot-ac", facts=dict(color=color, input_v=low, current_ma=ma),
                electrical=f"LED {voltage}，50/60 Hz，{ma} mA，允许范围 {minimum}–{maximum} V AC。"
                           "X1、X2 为交流供电端子。",
                crop=[422, 243, 650, 960],
                # M、G 系列原厂 Rear 图上，两颗螺钉的中心为 (751,645)、(751,1049)。
                rows=[[(645-243)/960, ["X1/交流指示灯供电端 X1"], [(751-422)/650]],
                      [(1049-243)/960, ["X2/交流指示灯供电端 X2"], [(751-422)/650]]])
    return item


def _part(code, fields):
    # 同系列同结构才复用已标定的孔位、接点行与裁切框。端子组合须与原厂数据相符。
    pilot = code.startswith("XB5AV")
    color_name = (fields["D_CAP_OPERATOR_OR_LENS_COLOR"] if pilot
                  else fields["A_OPERATOR_PROFILE"].partition(" ")[0])
    color = _COLORS[color_name]
    required = dict(D_RANGE="Harmony XB5", D_DEVICE_PRESENTATION="Complete product",
                    D_SHAPE_OF_SIGNALING_UNIT_HEAD="Round", D_MOUNTING_DIAMETER="22.5 mm",
                    D_WIDTH="30 mm", D_HEIGHT="42 mm")
    if pilot:
        required.update(D_PRODUCT_OR_COMPONENT_TYPE="Pilot light", D_DEPTH="54 mm",
                        D_TERMINALS_DESCRIPTION_ISO_1="(X1-X2)PL", D_LIGHT_SOURCE_COLOR=color_name,
                        D_BULB_BASE="Integral LED")
        item = _pilot(code, color, fields)
    else:
        no = code.endswith("1")
        contact, label = ("NO", "常开") if no else ("NC", "常闭")
        required.update(D_PRODUCT_OR_COMPONENT_TYPE="Push-button", D_DEPTH="52 mm",
                        A_OPERATOR_PROFILE=color_name + " flush, unmarked", A_TYPE_OF_OPERATOR="spring return",
                        D_CONTACTS_COMPOSITION="1 " + contact,
                        D_TERMINALS_DESCRIPTION_ISO_1="(13-14)NO" if no else "(21-22)NC")
        if "DC-13, 0.5 A at 24 V," not in fields.get("A_ELECTRICAL_SERVICE_LIFE", ""):
            raise ValueError("原厂规格缺少 24 V DC 触点使用条件")
        item = vcm_door._part(code, f"{color}色瞬动按钮（{label}）", contact=contact)
        item.update(profile="button-" + contact.lower(), facts=dict(color=color))
    if (not fields["A_CONNECTIONS_TERMINALS"].startswith("Screw clamp terminals,")
            or any(fields.get(k) != v for k, v in required.items())):
        raise ValueError("施耐德规格页的安装尺寸、电气参数或端子与已标定结构不符")
    return item


def _view(product, code, side):
    # 只采用官方列出的同型号正、背视图。保留原始大小写，下载站区分大小写。
    pattern = re.compile(rf"{code}_(?:360_)?{side}(?:_2022|_recolored)?", re.I | re.ASCII)
    refs = [pic["pictureDocumentReference"] for pic in product["pictures"]["picture"]]
    matches = [ref for ref in refs if pattern.fullmatch(ref)]
    if len(matches) != 1:
        raise ValueError("施耐德该型号未提供可标定的门内外产品图")
    return vcm_door._ASSET.format(matches[0])


def _validate_image(data, item, rear):
    with Image.open(BytesIO(data), formats=("JPEG",)) as picture:
        if (picture.size != (1500, 1500) or picture.mode != "RGB"
                or picture.getexif().get(274, 1) != 1):
            raise ValueError("施耐德原厂产品图的尺寸或方向已变更")
        picture.load()
        if not rear:
            color = item["facts"]["color"]
            rgb = _FACE_RGB[color]
            if item["kind"] == "lamp" and color == "蓝":
                rgb = (21, 69, 177) if "_front_recolored" in item["faceUrl"].lower() else (45, 0, 127)
            x, y, width, height = item["faceCrop"]
            actual = picture.getpixel((x + width // 2, y + height // 2))
            if any(abs(a-b) > 40 for a, b in zip(actual, rgb)):
                raise ValueError("施耐德操作面与该型号的颜色不符")
            return
        # 亮色螺钉两侧为深色接点块，避免原厂改版后仍将旧端点套到新图上。
        x, y, width, height = item["crop"]
        for fy, _, positions in item["rows"]:
            sx, sy = round(x + positions[0] * width), round(y + fy * height)
            margin = round(width * 0.14)
            if min(picture.getpixel((sx, sy))) < 80 or any(
                    max(picture.getpixel((sx + dx, sy))) > 75 for dx in (-margin, margin)):
                raise ValueError("施耐德背图与螺钉标定位置不符")


def check_local(item, expected):
    """补核现有器件前，核对原图与螺钉、颜色标定，避免再次下载原图。"""
    for key in ("image", "faceImage"):
        path = appearance.image_path(item,key)
        if not path:
            raise ValueError("找不到已入库的施耐德原图")
        _validate_image(path.read_bytes(),expected,key=="image")


def _installation(data):
    # BRU46063 的同一页还列有弹簧端子规格，只按 01 版螺钉端子的图表取值。
    try:
        pdf = PdfReader(BytesIO(data))
        pages = {n: re.sub(r"\s+", "", pdf.pages[n-1].extract_text()).replace(",", ".").replace("…", "...")
                 for n in (2, 3, 5)}
    except (PyPdfError, IndexError, ValueError) as exc:
        raise ValueError("施耐德安装说明 BRU46063 无法读取") from exc
    checks = {2: ["BRU46063_01", "XB5App", "Ø22.3mm", "+0.4", "1...6mm", "X=40", "301.18"],
              3: ["BRU46063_01", "XB5App", "ZB5AZ905", "2.2Nm±0.2"],
              5: ["BRU46063_01", "NO34NC12X1X2", "ZBV•••ZBE•••", "mm²", "0.34...1.5",
                  "N.m0.8...1.2", "L=6.8mm"]}
    for page,fields in checks.items():
        if any(s not in pages[page] for s in fields):
            raise ValueError(f"安装说明 BRU46063 第 {page} 页的开孔、端号或端接规格未核实")
    return [dict(url=_MANUAL,pages=[n],match=values) for n,values in checks.items()]


def verify(code, fetch):
    """只获取整件规格和关联安装说明。复核已有型号时沿用本地原图。"""
    if not supports(code):
        raise ValueError("不支持该施耐德订货号")
    code = code.strip().upper()
    data = fetch(_SPEC.format(code))
    try:
        product, fields = _product(data, code)
        item = _part(code, fields)
        refs = product["documentReferences"]["reference"]
        if not any(vcm_door._ASSET.format(r["reference"]) == item["dimensionUrl"] for r in refs):
            raise ValueError("未核实该型号的施耐德安装尺寸图")
        item.update(imageUrl=_view(product, code, "rear"), faceUrl=_view(product, code, "front"))
        # 360_Rear 图和普通 Rear 图的物体比例不同，两类均须校验每颗螺钉。
        if item["profile"] == "pilot-ac" and "_360_rear" in item["imageUrl"].lower():
            item["crop"] = [396, 346, 552, 815]
            item["rows"] = [[y, row[1], [.508]] for y, row in zip((.425, .842), item["rows"])]
        wire = fields["A_CONNECTIONS_TERMINALS"]
        if not any(r["reference"] == "BRU46063" for r in refs):
            item["manualIssue"] = "已查到型号，原厂未关联可核对的安装说明 BRU46063"
            return item
        if "1 x 0.22...2 x 2.5 mm² without cable end" not in wire:
            raise ValueError("已查到型号，未核实螺钉端子的导线截面")
        block = "ZBV" if item["kind"] == "lamp" else "ZBE"
        method = block+" 铜线剥长或端头接触长度 6.8 mm，紧固 0.8–1.2 N·m"
        if item["profile"] == "pilot":
            method += "，本柜 X1 接正极"
        item["manual"] = _MANUAL + "#page=5"
        item["audit"] = dict(reference="Harmony XB5 · BRU46063_01 第 2、3、5 页 · 固定螺母 2.2 ± 0.2 N·m",
                             link=item["manual"],terms=[dict(range=[0.34,1.5],method=method)])
        product_fields = [fields[k] for k in ("D_RANGE","D_MOUNTING_DIAMETER","D_WIDTH","D_HEIGHT","D_DEPTH",
                                             "D_TERMINALS_DESCRIPTION_ISO_1","A_CONNECTIONS_TERMINALS")]
        item["evidence"] = [dict(url=item["doc"],match=[code,*product_fields]), *_installation(fetch(_MANUAL))]
        return oem_rules.attach(item)
    except (AttributeError, KeyError, TypeError, IndexError, json.JSONDecodeError) as exc:
        raise ValueError("施耐德产品规格不完整，无法核实型号、端子及安装尺寸") from exc


def discover(code, fetch):
    """读取整件资料，返回目录记录和两个视图的原始 JPEG。"""
    item = verify(code, fetch)
    code = item["order"]
    files = {}
    existing = vcm_door.catalog().get(code.lower())
    for key, url, side in (("image", "imageUrl", "rear"), ("faceImage", "faceUrl", "face")):
        if existing and existing[url] == item[url]:
            continue
        item[key] = f"oem-{code.lower()}-{side}.jpg"
        image = fetch(item[url])
        try:
            _validate_image(image, item, side == "rear")
        except OSError as exc:
            raise ValueError("施耐德产品图文件无效") from exc
        files[item[key]] = image
    return item, files
