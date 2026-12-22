"""maxon ESCON 50/5 的 DC 接法。坐标以横放、螺钉端子朝下的安装面为准。"""

_MANUAL = ("https://www.maxongroup.com/medias/sys_master/root/9350561792030/"
           "409510-ESCON-50-5-Hardware-Reference-En.pdf")


def _row(y, start, pitch, pins):
    return [round(y / 84.5, 6), pins,
            [round((start + i * pitch) / 115, 6) for i in range(len(pins))]]


def catalog():
    # 图 2-2 中，含插头的外廓为 115 × 84.5。J1 至 J6 的插拔端子组间另有间隙。
    # 图 3-7 从配合面看 J4，缺口在上，1 号针在右上角。主图用 J4 丝印区定位。
    return {"vcma-escon": dict(
        group="运动控制与驱动", tag="U", kind="drive", name="四象限电流驱动器",
        brand="麦克森 maxon", model="ESCON 50/5", order="409510",
        size=[115, 84.5, 24], mount="螺钉",
        dimensionSource="原厂图 2-2 · 含插头，四个 M4 安装槽中心距 107 × 49 mm",
        dimensionUrl=_MANUAL + "#page=9",
        image="vcma-escon.jpg", crop=[48, 86, 1499, 1194],
        view="原厂手册封面，端子朝下，螺钉与侧面端号分层显示。左侧 J4 按图 3-7 在标牌区展开",
        author="maxon", license="厂商资料",
        url=_MANUAL + "#page=1", doc=_MANUAL + "#page=13",
        # 端号在进线面，需单独投影。左侧白底延伸到图外，使端号与上层螺钉同轴。
        panes=[
            dict(quad=[[625, 111], [1512, 662], [946, 1060], [65, 446]], span=[0, 0.89349]),
            dict(quad=[[36, 525], [920, 1169], [866, 1210], [-18, 557]], span=[0.89349, 0.959]),
            dict(quad=[[-18, 561], [864, 1208], [856, 1258], [-26, 606]], span=[0.959, 1]),
        ],
        rows=[
            _row(77.65, 12.5, 3.5, ["J1.-/Power GND 0 V", "J1.+/VCC +24 V"]),
            _row(77.65, 21, 3.5, ["J2.1/+M 线圈正端", "J2.2/−M 线圈负端",
                               "J2.3/DC 模式不接", "J2.4/电机电缆屏蔽"]),
            _row(77.65, 36.5, 3.5, ["J3.1/Hall 1", "J3.2/Hall 2", "J3.3/Hall 3",
                                 "J3.4/Hall +5 V 30 mA", "J3.5/Hall GND"]),
            _row(43.73, 7.42, 2.54, ["J4.9/NC", "J4.7/B−", "J4.5/A−",
                                     "J4.3/编码器 GND", "J4.1/NC"]),
            _row(46.27, 7.42, 2.54, ["J4.10/NC", "J4.8/B+", "J4.6/A+",
                                     "J4.4/NC", "J4.2/编码器 +5 V 70 mA"]),
            _row(77.65, 55.5, 3.5, ["J5.1/DigIN1 使能", "J5.2/DigIN2", "J5.3/DigIO3 就绪",
                                 "J5.4/DigIO4", "J5.5/信号 GND", "J5.6/辅助 +5 V 10 mA"]),
            _row(77.65, 78, 3.5, ["J6.1/AnIN1+ 电流指令", "J6.2/AnIN1− 指令参考",
                               "J6.3/AnIN2+", "J6.4/AnIN2−", "J6.5/AnOUT1",
                               "J6.6/AnOUT2", "J6.7/模拟 GND"]),
        ],
        connectorViews=[dict(name="J4 编码器插座 · 面向驱动器插座，缺口向上",
                             image="vcma-j4.jpg", url=_MANUAL + "#page=17")],
        electrical=("10–50 V DC。环境温度不高于 45 ℃ 时连续 5 A，峰值 15 A 短于 20 s。"
                    "按线圈和供电能力限流。J1、J2、J3、J5、J6 为 3.5 mm 插拔螺钉端子，适用 0.14–1.5 mm²。"
                    "J4 为 2×5 针、2.54 mm，接 DIN 41651 母头。J7 为 Micro-B 调试口。"
                    "ESCON Studio 选择 DC、电流控制，J5.1 高电平使能，J5.3 设置为就绪开集电极输出。"
                    "J6.1 与 J6.2 允许 ±10 V 差分输入。"),
    )}
