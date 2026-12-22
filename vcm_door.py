"""施耐德 Harmony XB5 柜门整件。接线视图从门内看，操作面从门外看。"""

_ASSET = "https://download.se.com/files?p_Doc_Ref={}&p_File_Type=rendition_1500_jpg"


def _part(order, name, *, contact=None):
    key = order.lower()
    if contact:
        # 接点取自厂家背图的螺钉中心。块上只印个位，ISO 端号见整件数据表。
        no = contact == "NO"
        x = 0.181 if no else 0.832
        first, second = ("3/常开 NO · ISO 13", "4/常开 NO · ISO 14") if no else (
            "1/常闭 NC · ISO 21", "2/常闭 NC · ISO 22")
        rows = [[0.423, [first], [x]], [0.852, [second], [x]]]
        crop, front = [280, 74, 940, 1353], [314, 505, 914, 914]
        rear_ref, front_ref = "Rear", "Front"
        electrical = "弹簧复位，1 " + contact + "，无源触点，无极性。本柜接 24 V DC 控制回路。"
    else:
        # 交直流通用灯，本柜统一将正电位接 X1。
        rows = [[0.425, ["X1/指示输入 +24 V"], [0.508]],
                [0.842, ["X2/指示返回 0 V"], [0.508]]]
        crop, front = [396, 346, 552, 815], [396, 580, 556, 556]
        rear_ref, front_ref = ("360_rear", "360_front") if order == "XB5AVB1" else (
            "360_Rear_2022", "front_recolored")
        electrical = "LED 24 V AC/DC，18 mA，直流范围 19.2–30 V。本柜 X1 接 +24 V，X2 接 0 V。"
    drawing = "633_Dimension_10_TI" if contact else "633_Dimension_40_TI"
    return {
        "group": "柜门操作与指示", "tag": "SB" if contact else "HL",
        "brand": "施耐德 Schneider Electric", "model": "Harmony " + order,
        "name": name, "order": order, "kind": "custom" if contact else "lamp",
        "face": "door", "mount": "面板开孔", "size": [30, 42, 52 if contact else 54],
        "holes": [{"x": 15, "y": 23, "d": 22.5}], "faceSize": [30, 30],
        "dimensionSource": "原厂规格表及尺寸图 · 孔 Ø22.5 mm，门厚 1–6 mm，门外基准面至尾端 43 mm，孔轴纵向位置按图估读",
        "dimensionUrl": _ASSET.format(drawing), "electrical": electrical,
        "rows": rows, "view": "施耐德原厂产品图 · 门内接线面与门外操作面",
        "image": f"vcmd-{key}-rear.jpg", "crop": crop,
        "faceImage": f"vcmd-{key}-face.jpg", "faceCrop": front,
        "imageUrl": _ASSET.format(f"{order}_{rear_ref}"),
        "faceUrl": _ASSET.format(f"{order}_{front_ref}"),
        "author": "Schneider Electric", "license": "厂商资料",
        "url": f"https://www.se.com/us/en/product/{order}/",
        "doc": f"https://www.proface.com/en/product/spec/{order}",
    }


def catalog():
    """按整套订货号索引，返回独立的器件、图像和端子数据。"""
    return {item["order"].lower(): item for item in (
        _part("XB5AA31", "绿色瞬动按钮（常开）", contact="NO"),
        _part("XB5AA42", "红色瞬动按钮（常闭）", contact="NC"),
        _part("XB5AVB1", "白色指示灯 24 V"),
        _part("XB5AVB3", "绿色指示灯 24 V"),
        _part("XB5AVB4", "红色指示灯 24 V"),
    )}
