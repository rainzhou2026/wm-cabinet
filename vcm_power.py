"""音圈柜交流进线、24 V 电源及单片螺钉端子。坐标对齐正视图中的紧固螺钉。"""

_NDR = "https://www.meanwell.com/Upload/PDF/NDR-120/"
_ABB = "https://www.acae.es/catalogos/abb/fiebdc/2cds252001r0164-s202-c16.pdf"
_UT = "https://www.phoenixcontact.com/en-us/products/"


def _terminal(pe):
    """每片两个螺钉只对应一个电位，A、B 是工程编号。"""
    if pe:
        doc = _UT + "ground-terminal-block-ut-25-pe-3044092"
        media, crop = "116466", [587, 662, 517, 216]
        top, bottom = [684, 700], [980, 751]
        start, end = [591, 790], [1075, 868]
    else:
        doc = _UT + "feed-through-terminal-block-ut-25-3044076"
        media, crop = "209542", [601, 656, 520, 225]
        top, bottom = [696, 694], [991, 745]
        start, end = [606, 782], [1088, 870]

    # 选取原厂成排照片中的一片。两侧斜肩分别投影，保持两个螺钉和中间桥接槽完整。
    def pane(a, b, y0, y1):
        return dict(quad=[a, [a[0]+24, a[1]-29], [b[0]+24, b[1]-29], b], span=[y0, y1])

    return dict(
        group="接线端子", tag="X", brand="菲尼克斯 Phoenix Contact", kind="terminal",
        name="保护接地端子" if pe else "螺钉贯通端子",
        model="UT 2,5-PE" if pe else "UT 2,5", order="3044092" if pe else "3044076",
        size=[5.2, 47.7, 47.5], mount="导轨", dimensionSource="本体深 46.9 mm，装至 NS 35/7.5 后深 47.5 mm",
        image="vcmp-pe.jpg" if pe else "vcmp-ut.jpg", crop=crop,
        view="原厂成排产品图，取单片", author="Phoenix Contact", license="厂商资料",
        url=f"https://caas.phoenixcontact.com/caas/v1/stable/media/{media}/full/b1500?format=jpg",
        doc=doc,
        rows=[[0.303 if pe else 0.306, ["A/上端 PE" if pe else "A/上端贯通"], [0.5]],
              [0.687 if pe else 0.693, ["B/下端 PE" if pe else "B/下端贯通"], [0.5]]],
        panes=[pane(start, top, 0, 0.225), pane(top, bottom, 0.225, 0.775),
               pane(bottom, end, 0.775, 1)],
        electrical=("A、B 为工程孔号，单片上下贯通。" +
                    ("接地脚接至已可靠接地的金属导轨。" if pe else "相邻各片独立，额定 24 A。") +
                    "单根软线带冷压端头 0.14–2.5 mm²，剥线 9 mm，M3 螺钉 0.5–0.6 N·m。"),
    )


def catalog():
    return {
        "vcmp-qf": dict(
            group="断路器与隔离", tag="QF", kind="custom", name="两极微型断路器",
            brand="ABB", model="S202-C16", order="2CDS252001R0164",
            size=[35, 88, 69], mount="导轨", dimensionSource="原厂尺寸",
            image="vcmp-qf.jpg", crop=[4, 48, 226, 487],
            view="原厂数据表第 1 页产品图", author="ABB", license="厂商资料",
            url=_ABB + "#page=1", doc=_ABB + "#page=2",
            rows=[[0.094, ["1/L 进线", "3/N 进线"], [0.25, 0.75]],
                  [0.884, ["2/L 出线", "4/N 出线"], [0.25, 0.75]]],
            panes=[
                dict(quad=[[70, 49], [226, 78], [219, 190], [68, 162]], span=[0, 0.24]),
                dict(quad=[[27, 180], [181, 209], [179, 295], [22, 265]], span=[0.24, 0.427]),
                dict(quad=[[17, 264], [170, 293], [153, 388], [2, 359]], span=[0.427, 0.628]),
                dict(quad=[[26, 363], [181, 392], [183, 444], [29, 412]], span=[0.628, 0.76]),
                dict(quad=[[69, 421], [221, 452], [222, 534], [70, 500]], span=[0.76, 1]),
            ],
            electrical=("2P，C16，Icn 6 kA。工程上进下出，左极 1–2 接 L，右极 3–4 接 N。"
                        "软线 0.75–25 mm²，硬线 0.75–35 mm²，紧固 2.8 N·m。"),
        ),
        "vcmp-ndr": dict(
            group="电源与变压器", tag="G", kind="power", name="24 V 5 A 导轨电源",
            brand="明纬 MEAN WELL", model="NDR-120-24", order="NDR-120-24",
            size=[40, 125.2, 113.5], mount="导轨", dimensionSource="原厂尺寸",
            image="vcmp-ndr.jpg", crop=[255, 121, 124, 358],
            view="原厂规格书第 1 页实拍", author="MEAN WELL", license="厂商资料",
            url=_NDR + "NDR-120-SPEC.PDF#page=1", doc=_NDR + "NDR-120-SPEC.PDF#page=4",
            manual=_NDR + "NDR%20DIN%20rail.pdf",
            rows=[[0.079, ["TB2.1/-V", "TB2.2/-V", "TB2.3/+V", "TB2.4/+V"],
                   [0.207, 0.367, 0.535, 0.693]],
                  [0.949, ["TB1.1/FG 保护接地", "TB1.2/AC N", "TB1.3/AC L"],
                   [0.364, 0.548, 0.738]]],
            panes=[
                dict(quad=[[270, 124], [378, 121], [378, 283], [270, 287]], span=[0, 0.46]),
                dict(quad=[[270, 287], [378, 283], [362, 468], [255, 478]], span=[0.46, 1]),
            ],
            electrical=("230 V AC 输入时典型电流 1.3 A，典型浪涌 35 A。明纬安装手册列出每个 C16 最多接 5 台。"
                        "TB1.1 接 PE。TB2 四个输出端均接线，合计 24 V、5 A。"
                        "建议用耐温至少 80 ℃ 的 AWG 18、16、14 或 12 铜线，接线五根起载流量按手册表值的 80% 计。"
                        "剥线 5 mm，紧固 7.5 kgf·cm。上方留 40 mm，下方留 20 mm，左右各留 5 mm。"),
        ),
        "vcmp-ut": _terminal(False),
        "vcmp-pe": _terminal(True),
    }
