"""从明纬 HDR 原厂规格书取得同一型号的封面实拍、输出参数和接线面。"""
from hashlib import sha256
from io import BytesIO
import re

from pypdf import PdfReader
from pypdf.errors import PyPdfError

if __package__:
    from .manual_lookup import _norm, _outputs
else:
    from manual_lookup import _norm, _outputs


# 只收录照片上输出电压、额定电流与表中型号一致的款式。第 4 页正视图
# 各排均按左到右的实际孔序、孔心相对外轮廓的位置记录，排除无编号开孔。
# 五个台阶分别投影，避免把侧壁和背景导轨带入接线面。
_FACES = {
    "HDR-15-5": dict(
        width=17.5, current=2.4,
        photo="5f116aceab172ab0e3c49e70a17692d2bd6006eee2983183320883a3da210085",
        rows=((.100, "1 2", (.455, .723)), (.900, "3 4", (.446, .714))),
        table=("1 +V 3 AC/N", "2 -V 4 AC/L"),
        quads=(
            ((224, 71), (288, 70), (289, 116), (225, 117)),
            ((239, 123), (301, 121), (301, 157), (239, 158)),
            ((251, 161), (313, 159), (315, 328), (252, 332)),
            ((241, 333), (304, 330), (304, 358), (241, 362)),
            ((230, 364), (292, 361), (292, 399), (230, 403)),
        ),
    ),
    "HDR-30-5": dict(
        width=35, current=3,
        photo="1b04b54442afbff1361d003a21ff49dc07248e71609b53bf6a6a72f2e46413d2",
        rows=((.087, "2 1", (.650, .804)), (.917, "4 3", (.393, .683))),
        table=("1 +V 3 AC/L", "2 -V 4 AC/N"),
        quads=(
            ((218, 77), (335, 75), (335, 122), (219, 124)),
            ((232, 128), (348, 125), (348, 158), (232, 161)),
            ((245, 164), (362, 161), (361, 325), (244, 330)),
            ((231, 331), (348, 326), (347, 352), (231, 358)),
            ((218, 359), (334, 354), (333, 390), (218, 396)),
        ),
    ),
    "HDR-60-24": dict(
        width=52.5, current=2.5,
        photo="cdbd606cb7e5299b8a654e6037f182f736383be9d0cb522bfc80cc3f14027ae9",
        rows=((.081, "1 2 3 4", (.323, .422, .521, .620)), (.921, "5 6", (.204, .396))),
        table=("1,2 -V 5 AC/L", "3,4 +V 6 AC/N"),
        quads=(
            ((184, 93), (358, 86), (359, 129), (185, 138)),
            ((197, 142), (371, 134), (372, 167), (198, 176)),
            ((209, 179), (383, 170), (385, 327), (211, 338)),
            ((200, 339), (374, 329), (374, 353), (201, 365)),
            ((190, 366), (362, 354), (363, 388), (191, 400)),
        ),
    ),
}

_SIGNALS = {
    "AC/L": ("L", "交流输入火线"), "AC/N": ("N", "交流输入中性线"),
    "+V": ("+", "直流正极"), "-V": ("-", "直流负极"),
}


def supports(code):
    return isinstance(code, str) and len(code) <= 90 and _norm(code) in _FACES


def _photo(page, expected):
    # 同尺寸换图也会使台阶和孔位偏移。只取已标定的原始 JPEG 流，跳过图标。
    for ref in page["/Resources"].get("/XObject", {}).values():
        obj = ref.get_object()
        if obj.get("/Subtype") == "/Image" and obj.get("/Width") == 512:
            data = obj.get_data()
            if data.startswith(b"\xff\xd8\xff") and sha256(data).hexdigest() == expected:
                return data
    raise ValueError("明纬封面实拍缺失或已变更，需重核正面坐标")


def _layout(page):
    text = page.extract_text(extraction_mode="layout", layout_mode_space_vertically=False)
    return text.translate({n: n - 0xf000 for n in range(0xf020, 0xf07f)})


def _terminals(page, series, face):
    lines = [_norm(line) for line in _layout(page).splitlines() if line.strip()]
    assignments = ("PIN NO. ASSIGNMENT PIN NO. ASSIGNMENT", *face["table"])
    order = [numbers for _, numbers, _ in face["rows"]]
    if (not any(line.endswith("CASE NO." + series) for line in lines)
            or "ADMISSIBLE DIN-RAIL:TS35/7.5 OR TS35/15" not in lines
            or [line for line in lines if re.fullmatch(r"\d+(?: \d+)+", line)] != order
            or "TERMINAL PIN NO. ASSIGNMENT" not in lines):
        raise ValueError("明纬机械图外壳、导轨或端子排列与标定不符")
    start = lines.index("TERMINAL PIN NO. ASSIGNMENT") + 1
    if lines[start:start+4] != [*assignments, "INSTALLATION MANUAL"]:
        raise ValueError("明纬端子编号或极性与原厂接线表不符")

    ports = {key: [] for key in ("L", "N", "+", "-", "PE")}
    labels = {}
    for line in lines[start+1:start+3]:
        for numbers, signal in re.findall(r"([\d,]+) (\S+)", line):
            key, role = _SIGNALS[signal]
            for no in numbers.split(","):
                ports[key].append(no)
                labels[no] = f"{no}/{signal} {role}"
    return [[y, [labels[n] for n in numbers.split()], list(xs)] for y, numbers, xs in face["rows"]], ports


def _specification(code, fetch):
    if not supports(code):
        raise ValueError("未找到与该完整型号一致的明纬实拍标定")
    code = _norm(code)
    series = code.rsplit("-", 1)[0]
    face = _FACES[code]
    doc = f"https://www.meanwell.com/Upload/PDF/{series}/{series}-SPEC.PDF"
    data = fetch(doc)
    if not data.startswith(b"%PDF-"):
        raise ValueError("明纬未返回 PDF 规格书")
    try:
        pages = PdfReader(BytesIO(data)).pages
        if len(pages) < 4:
            raise ValueError("明纬规格书缺少机械图或接线表")
        spec = _layout(pages[1])
        facts = _outputs(spec, code)
        if (not facts or facts["current_a"] != face["current"]
                or facts["output_v"] * facts["current_a"] != facts["power_w"]):
            raise ValueError("明纬规格表的型号或额定输出与实拍不符")
        size = [face["width"], 90, 54.5]
        dimensions = "*".join(map(str, size))
        if f"DIMENSION {dimensions}MM (W*H*D)" not in _norm(spec):
            raise ValueError("明纬规格表外形尺寸与正面标定不符")
        rows, ports = _terminals(pages[3], series, face)
        photo = _photo(pages[0], face["photo"])
    except (PyPdfError, KeyError, IndexError, TypeError, AttributeError) as exc:
        raise ValueError("明纬规格书结构变化，无法核实端子和原厂照片") from exc

    # 斜拍使两排螺钉孔可见面高度不同，按孔心反投影结果分配端子排高度。
    stops = [0, .176, .249, .751, .836, 1] if series == "HDR-15" else [0, .156, .249, .751, .864, 1]
    panes = [dict(quad=[list(p) for p in quad], span=stops[i:i+2]) for i, quad in enumerate(face["quads"])]
    name = code.lower() + ".jpg"
    item = dict(
        brand="明纬 MEAN WELL", model=code, order=code, name="导轨电源", tag="G",
        group="电源与变压器", kind="power", mount="导轨", size=size, profile="dc-supply",
        facts=facts, ports=ports, rows=rows, image=name, crop=None, panes=panes,
        view="原厂封面实拍，按台阶校正正面", author="MEAN WELL", license="厂商资料",
        url=doc + "#page=1", doc=doc + "#page=4",
        manual="https://www.meanwell.com/Upload/PDF/HDR%20DIN%20rail%20power%20supply.pdf",
        dimensionSource="原厂规格书第 2 页外形尺寸，第 4 页机械图孔心标定及端子表",
        electrical=(f"直流 {facts['output_v']:g} V，{facts['current_a']:g} A，{facts['power_w']:g} W。"
                    "TS35/7.5 或 TS35/15 导轨，输入朝下、输出朝上。"
                    "散热净距上 40、下 20、左右各 5 mm。"
                    + ("同极输出端子分流接线。" if len(ports["+"]) > 1 else "")),
    )
    return item, {name: photo}


def _installation(item, fetch):
    """按同一系列的 I/P、O/P 两列核对力矩，端号由各型号机械图提供。"""
    if __package__:
        from . import oem_rules
    else:
        import oem_rules
    code, link = item["order"], item["manual"]
    series = code.rsplit("-", 1)[0]
    try:
        pages = PdfReader(BytesIO(fetch(link))).pages
        cover, wiring = [_norm(_layout(pages[i])).replace("- ", "-") for i in range(2)]
    except (PyPdfError, IndexError, KeyError, TypeError) as exc:
        raise ValueError("明纬安装说明缺页或无法解析") from exc
    clearance = "5MM LEFT AND RIGHT, 40MM ABOVE AND 20MM BELOW"
    if code + " INPUT:" not in cover or clearance not in cover:
        raise ValueError("HDR 安装说明未覆盖该型号或净距发生变化")
    input_kg = "5 KGF-CM (4.4 LB-IN)" if series == "HDR-15" else "5.1~6.9 KGF-CM (4.5~6 LB-IN)"
    torque = series+" "+input_kg+" 5 KGF-CM (4.4 LB-IN)"
    fields = ["INPUT TERMINALS AT THE BOTTOM AND OUTPUT ON THE TOP", "USE COPPER WIRE ONLY",
              "AWG 18 16 14", "DE-RATED TO 80%", "AT LEAST 80°C", "LENGTH IS 6MM",
              "MODEL I/P O/P", torque]
    normalized = re.sub(r"\s*-\s*", "-", wiring)
    if any(field not in normalized for field in fields):
        raise ValueError("HDR 原厂安装方向、导线、剥线长度或紧固扭矩未核实")
    face = _FACES[code]
    spec = [code, "*".join(map(str, item["size"]))+"MM", *face["table"]]
    item["evidence"] = [dict(url=item["doc"],pages=[2,4],match=spec),
                        dict(url=link,pages=[1,2],match=[code,clearance,*fields])]
    awg = {"18":.823,"16":1.31,"14":2.08}
    tension = "约 0.49" if series=="HDR-15" else "0.50–0.68"
    item["audit"] = dict(reference="明纬 "+series+" 机械图第 4 页，HDR 安装说明第 1–2 页，4–6 线按推荐电流的 80% 核算",
                         link=link+"#page=2",clearance=[5,40,0,20],terms=[
                             dict(match=face["rows"][0][1],awg=awg,method="直流输出朝上，≥80 ℃ 铜线剥 6 mm，约 0.49 N·m"),
                             dict(match=face["rows"][1][1],awg=awg,method="交流输入朝下，≥80 ℃ 铜线剥 6 mm，"+tension+" N·m")])
    return oem_rules.attach(item)


def discover(code, fetch):
    item, files = _specification(code, fetch)
    return _installation(item, fetch), files


def verify(code, fetch):
    return discover(code, fetch)[0]
