# WM Cabinet · 电控柜设计工作台

用浏览器在本机完成电控柜选型、二维布盘、三维预览和逐线追踪。可按库存计算采购缺口，导出 PDF 图纸、Excel 清单和 EPLAN 任务文件。

[提交问题](https://github.com/rainzhou2026/wm-cabinet/issues) · [参与开发](CONTRIBUTING.md) · [MIT 许可证](LICENSE)

## 公开版与完整交接包的区别

从 GitHub 下载 ZIP 或克隆仓库后，请按[快速启动](#快速启动)运行公开版。只有完整交接包中才有 `00_会话与交接.html`。收到交接包后，请先完整解压，再用浏览器打开该文件。

| 内容 | GitHub 公开版 | 完整交接包（单独交付） |
| --- | --- | --- |
| 程序与安装 | 源码、启动脚本、自动化测试和[打包脚本](build_package.py) | 源码、启动脚本和已构建的 Python 安装包（`.whl`） |
| 器件库 | 内置 64 条档案，运行 `setup_demo.py` 后共 **82 条**。附端子示意图、参数和厂商资料链接 | **102 条**档案，附产品图片及厂商资料核对记录 |
| 工程与导出 | 在本机按配方生成样柜，不含历史工程和导出文件 | **7 个**已保存工程、**6 套**导出成果 |
| 双轴伺服柜 | 可交互追线、按库存生成采购清单、查看待核对事项 | 另附整柜实物接线图（PNG）和采购清单（XLSX，含「现场核对」工作表） |
| 项目资料 | 使用说明、开发示例和[贡献指南](CONTRIBUTING.md) | 会话记录、需求和开发进度、原始任务书与附件、后续开发说明及待办事项 |

两个版本都为订货号 `AKX00032` 保留了两条档案，「品牌库」只列出其中一条。因此公开版安装示例后显示 81 款，完整交接包显示 101 款。

## 快速启动

安装 Python 3.10 或以上版本，推荐 Python 3.12。在解压后的源码目录执行以下命令。

### Windows PowerShell

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe setup_demo.py
.\.venv\Scripts\python.exe server.py --open
```

以后可双击「启动工作台.bat」。

### macOS 和 Linux

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python setup_demo.py
.venv/bin/python server.py --open
```

启动后打开[双轴伺服接线图](http://127.0.0.1:8765/?sample=dual&view=front)，点击任意导线追踪两端，再查看[现场核对项](http://127.0.0.1:8765/?sample=dual&view=issues)和[采购清单](http://127.0.0.1:8765/?sample=dual&view=procure)。按 Ctrl+C 停止服务。

`setup_demo.py` 将单轴和双轴配方所需的 18 个补充器件及指示灯核对记录安装到本地 `workspace/catalog/`，保留已有档案。工程和导出文件保存在 `workspace/`，默认不提交到 Git。查找新型号时可访问厂商网站。

> 示例用于设计讨论和软件测试。器件图按端子坐标绘制，位置为示意。图纸与选型须经电气专业人员复核，现场条件和联锁功能仍需实测。工作台不向硬件下发命令。EPLAN 原生适配器尚未完成实机验证。

## 高低压成套配电柜

启动服务后，在主工作台顶部点击「高低压成套柜」，或打开[低压柜](http://127.0.0.1:8765/switchgear.html)、[高压柜](http://127.0.0.1:8765/switchgear.html?family=KYN28A-12)、[箱式变电站](http://127.0.0.1:8765/switchgear.html?layout=box)示例。首次打开显示示例，保存后在成套柜页面点击「打开」即可继续编辑。

| 方案 | 系列与范围 | 可配置内容 |
| --- | --- | --- |
| 低压 | GGD、GCK、GCS、MNS，380 V 或 400 V | 进线、出线、计量、母联、电容补偿和预留柜 |
| 高压 | KYN28A-12、环网柜（RMU），6 kV 或 10 kV | 进线、出线、计量、电压互感器、预留柜，以及中置柜母联或环网单元 |
| 箱变 | 高压柜列、T1 变压器和低压柜列 | 分别选取两侧系列，点击一次图上方的接口切换柜列 |

1. 点击「新建方案」，选择系列、系统电压、母线方案和出线柜数量。也可在原工作台「按需求配柜」中输入 `10 kV KYN28A-12 双进线带母联，出线柜 × 4`，打开识别结果后核对示例值。仅传递匹配到的模板参数。
2. 在柜列中增删、复制或移动柜位，填写柜号、回路、尺寸和器件型号。一次系统图、正视图、三维预览和二次功能图随选择更新。缺少外形尺寸时采用等宽示意。抽屉分区仅作示意。
3. 在「柜列与母排」填写材质、排宽、排厚和贯通总根数。通长按柜列净宽乘总根数估算，未计分段断口、弯折、搭接、支路及损耗。
4. 在「清单报价」录入单价，按 Tab 连续输入。缺少数量或单价的行不计入小计。点击「方案核对」定位重复柜号、进线缺失、母联位置和待确认参数。
5. 工程单独保存到 `workspace/switchgear/`。可导入或导出 JSON、下载当前图纸 SVG、打印为 PDF，也可导出包含柜列明细、母排估算、清单报价和核对表的 Excel。导出的工作簿同时保存在 `workspace/exports/`。

本模块用于方案比较及询价。图纸只表达功能与布置，不提供施工接线、保护整定、载流量校核或型式验证。型号、开断能力、短路条件、温升、绝缘、联锁和接地须由专业人员按项目条件及厂家资料复核。可查阅 [GB/T 7251.2-2023](https://openstd.samr.gov.cn/bzgk/std/newGbInfo?hcno=93B59D18CAE8639321A3954D967AEA83) 和 [GB/T 3906-2020](https://openstd.samr.gov.cn/bzgk/std/newGbInfo?hcno=074ACACFFF9618BF5F3E922120A87E5B) 的适用范围。

## 许可与素材

原创代码与器件示意图按 [MIT](LICENSE) 发布。前端依赖保留 [Three.js](web/vendor/THREE-LICENSE) 和 [Lucide](web/vendor/LUCIDE-LICENSE) 各自的许可。产品型号及资料链接用于识别和核对，厂商图片、手册、EPLAN 软件及授权宏未随仓库分发。原始参考资料的链接和署名保留在器件定义中。

## 单轴音圈电机控制柜

[打开整柜实物接线图](http://127.0.0.1:8765/?sample=voice&view=front) 或选择「打开 → 音圈电机控制柜」。左侧是门外操作面和门内接线面，右侧为安装板，下方为放大的现场接线。滚轮缩放，点线或右侧记录追踪两端。柜门按开门后的视角排列，按钮和灯具的接线示意图按背面螺钉位置标示接点。电机使用示意图，J4 和 PU210 的侧向端子按手册展开。导轨与配线槽沿用通用贴图。

- 预选单相 230 V。ABB S202-C16 经两极保护给明纬 NDR-120-24 供电。接地走 XPE。需按现场短路电流、进线载流量、24 V 分支保护、热负荷和回馈能量核定保护与散热。
- [Arduino AKX00032](https://docs.arduino.cc/resources/datasheets/AKX00032-datasheet.pdf#page=17) 通过 J11 给 [maxon ESCON 50/5](https://www.maxongroup.com/medias/sys_master/root/9350561792030/409510-ESCON-50-5-Hardware-Reference-En.pdf#page=13) 发送模拟电流指令。按 5 V 零指令预选，需配置驱动器并实测带宽和失电行为。SB2 串入使能，DI1 回读使能电平。HL2 表示运行指令，HL3 由驱动器输出控制，未回传 Ready。SB2 为普通停止，安全急停回路须按机构风险单独确定。
- 预选 [Moticont LVCM-016-013-01](https://www.moticont.com/lvcm-016-013-01.htm)，L1/L2 为工程号，机械正向须实测。[US Digital EM1](https://www.usdigital.com/products/encoders/incremental/components/modules/em1/) 从驱动器编码器口取 5 V。A、B、Z 经 [motrona PU210](https://www.motrona.com/fileadmin/files/bedienungsanleitungen/Pu210_e.pdf#page=6) 转换后进入 J10。选用尺带的长度、索引和安装间距须与实物匹配。拨码、限流、模拟指令、屏蔽接法和信号电容限值见发图清单。
- 46 条柜内连接、11 条过门连接和 9 条现场连接共 66 条，其中含现场电缆的两条屏蔽引流。端子排 A 在上、B 在下。同一片 UT 上下贯通，四组固定桥接单列在接线工作簿中。端子表单列 10 个本配置不接点。柜内端接与过门余量为估算，现场段留空待测。

## 按需求和现有硬件配柜

[打开按需求配柜](http://127.0.0.1:8765/?view=configure) 或[查看带库存的试算示例](http://127.0.0.1:8765/?view=configure&example=io)。示例中的库存仅用于试算。点预览图可放大、查线号、追踪导线两端或保存整柜 PNG。创建草稿时保存为独立工程。

1. 写明进线、现场点数、输入输出类型、单路工作电流、柜门操作件和安装板净尺寸。可以写「单相 220 V，6 路输入，4 路输出，每路输出 80 mA，启停按钮，2 盏指示灯」。现场点数与柜门占用分开计算。纯配电可写「24 V 直流分配 6 路，每路 100 mA」。
2. 每行填完整型号或订货号和数量，如 `NDR-120-24 1`、`3044076 12`。也可拖入或粘贴多张清晰铭牌照，校对候选及数量后加入库存。照片仅在本机内存中处理，工程只保留确认的型号和数量。Mac 使用系统 Vision，其他系统需本机可用的 Tesseract，也可直接输入型号。
3. 「原厂资料与适用性」列出选用、兼容备选、不适用和待匹配原因。默认向指定原厂网站查询可检索的型号，可关闭联网。程序从本地接点库选件，另检索原厂规格书和产品页，能解析时复核电压、电流及点数。只查到型号、未建立安装尺寸和接点的设备不抵扣。联网查询不会上传照片、库存数量或需求原文。创建时等查询结束后写入结果。可取消等待后编辑需求，或跳过未返回的查询直接存草稿。
4. 「采购缺口」按订货号合并，预留甲供和现场自备后抵扣库存。导轨和带盖线槽按 2 m 原料排料，段间预留 3 mm，按整根计数。柜壳、辅材按规格和套数列出。导出后在物料清单中查采购缺口、硬件适用性和厂家资料。工程内的「已有硬件与采购」只重算库存，重新选型时用「按需求配柜」。

### 双轴伺服与回路核对

[双轴配柜](http://127.0.0.1:8765/?view=configure&example=dual) · [整柜实物接线图](http://127.0.0.1:8765/?sample=dual&view=front) · [核对记录](http://127.0.0.1:8765/?sample=dual&view=issues) · [采购缺口](http://127.0.0.1:8765/?sample=dual&view=procure)

[双轴配方](recipes/dual.json)按单相 220/230 V 供电，每轴可选 200 W 或 400 W，默认 X 轴 400 W、Y 轴 200 W。两轴独立选取驱动、电机、支路保护及预制线，分别使用 CPU 1215C 的 PTO1、PTO2。图中展开两组 CN1 针脚。采购表按完整订货号合并数量，控制电缆按共槽十芯中最长一芯含余量的长度整根下料。

SB4 接 I0.7，PLC 须在允许上电且检测到新按下时才给 KA7 单次脉冲，KA8 将 KM1 释放状态反馈到 I1.0。KA2、KA4 串联切断 KM1 自保持。运行中任一轴报警或失去就绪时，PLC 须停两轴脉冲、撤使能并锁存故障。SB2 为普通停止，外部急停链、断电复归、超程和负载按现场核对表逐轴试验。配柜不会下发 PLC 程序或驱动参数。

### 单轴伺服与回路核对

[单轴伺服配柜](http://127.0.0.1:8765/?view=configure&example=servo) · [展开接线图](http://127.0.0.1:8765/?sample=servo&view=front) · [采购缺口](http://127.0.0.1:8765/?sample=servo&view=procure)

[伺服配方](recipes/servo.json)登记单相 220 V、单轴 400 W 脉冲定位的订货号、控制点、过门线和附件。控制器采用 [西门子 CPU 1212C DC/DC/DC](https://www.ad.siemens.com.cn/productportal/prods/s7-1200_plc_easy_plus/06-IO/01-CPU/01-wiring.html)，驱动器采用[汇川 SV660PS2R8I](https://portal-file.inovance.com/owfile/ProdDoc/SC/PS00001482_PDF_EN/C00/SV660P%20Series%20Servo%20Drive%20Hardware%20Guide-EN-C00.PDF#page=60)。CN1 正视图标出实际用针，XS.1–4 转接 PLC 和屏蔽线，XS.5–6 分配报警反馈和指示。上电 SB4 和断电 SB5 控制 KM1，KA2 报警切断自保持。SB2 用于普通停止。工程按外部隔离、剩余电流保护和急停链供电。需核验 TN/TT、保护配合、接地、超程保护和电机行程。调试时核对 ALM 报警导通、报警撤销使能和断电恢复禁止自动启动。项目未下发 PLC 程序或驱动参数。

配柜时保存选型对应的端子对和桥接关系。「回路模板」按位号、型号、安装面、端号、层和侧别比对，保留已接导线，补回空闲接点间的缺线。改接、额外接线和桥接片变动单列。旧工程按原配柜需求尝试还原。

[伺服柜校验页](http://127.0.0.1:8765/?sample=servo&view=issues) 可展开查看型号依据、端接要求和现场核对记录。已核对的器件以完整订货号在 [standards](standards) 中复用，按当前资料库核对型号、图纸来源、包络、孔位和端子，再按本次工程重算安装净距、导线两端的线规与工艺、桥接件和整缆路径。缺少依据的型号仍提示补充资料。导轨和线槽按原厂节距与计划切头列名义槽心，实测首槽后按排料表修正。

实测数据只保存在当前工程。修改相关安装位置、接线或路径会让对应的旧记录失效。预制线按整根录一次柜外长度，各芯共用结果，不进裁线表。采购清单附现场核对、按型号核对、型材槽位、接线表和桥接片。

### 原厂查型与自动入库

工作台对缺少端接依据的已有型号也会尝试补查，按完整订货号保存核对记录。资料规则中的 `audit` 要求型号、尺寸、端子覆盖和线规与 `evidence` 原文匹配。原厂 EDZ 中的产品图和零件 XML 可作为来源。图纸或端子定义变化时，已存的对应核对记录失效。资料不足或不支持的系列会显示原因。

[打开入库试算](http://127.0.0.1:8765/?view=configure&example=oem) · [浏览本机已入库器件](http://127.0.0.1:8765/?view=imported)

在「按需求配柜」填写库存、确认铭牌识别结果，或在需求中指定完整型号。开启「自动查原厂资料并入库」后，工作台先匹配本机档案，再按缺失的订货号查询。也可以从「品牌库 → 原厂查型」单独入库。点「查看端子」核对接线正视图、每个端子的用途与坐标，门件另有操作面。图上坐标以接线面左上角为原点，X 向右、Y 向下，单位为 mm。

- 明纬 HDR 电源从原厂规格书读取额定输出、尺寸和端子表，并分区校正封面照片。当前核对过的实拍型号是 [HDR-60-24](https://www.meanwell.com/Upload/PDF/HDR-60/HDR-60-SPEC.PDF#page=4)、HDR-15-5 和 HDR-30-5。封面铭牌不同的电压版本不能共用这张照片。
- 施耐德 Harmony XB5 平头按钮和指示灯从整件规格页核对触点、开孔尺寸和正背面图。例如 [XB5AVB6](https://www.proface.com/en/product/spec/XB5AVB6) 与 [XB5AVG6](https://www.proface.com/en/product/spec/XB5AVG6) 同为蓝灯，后者为交流供电，排除在 24 V DC 输出之外。
- 菲尼克斯 [UT 2,5 BU](https://www.phoenixcontact.com/en-us/products/feed-through-terminal-block-ut-25-bu-3044089) 等九种彩色贯通端子可按型号或订货号查找。原厂成排照片取单片投影。A、B 是同一片上、下两端的工程编号。

只有安装尺寸、电气定义、原厂图片和已标定的接线位置都吻合才会入库。其他系列在有查询渠道时显示原厂资料和未入库原因。新增档案含规格依据、原图、正视校正参数和端子坐标，随数据目录保存在 `workspace/catalog`，重新启动和关闭联网后仍可使用。迁移工程时保留该目录。公开版源码包含采集程序、预置库、配方和资料规则。联网入库时获取的厂商图片保存在本机，不随 GitHub 仓库分发。

新增规格可在数据目录的 `profiles/*.json` 增加规则，无需修改程序。[断路器系列](profiles/breakers.json)展示了如何用 `variants` 同时替换订货后缀、额定值、原厂链接和规格证据。每个订货号只能出现一次。新增厂商时在安装目录 [trusted-hosts.txt](profiles/trusted-hosts.txt) 登记厂家 HTTPS 域名并重启。不同外形、针脚或接口须分别标定，图像变更或资料无法核实时保留待核原因。原厂证据比对通过后才能按已有配方使用，新增控制方式还需要独立的兼容性和回路定义。

通用方案支持外供受保护的 24 V DC 或单相 220/230 V AC 转 24 V DC，未指定进线时按外供 24 V。支持两线触点或三线 PNP 输入、24 V 开关量或常开干接点输出、独立按钮和红、绿、白、蓝、橙色指示灯。缺少电流时按每路 50 mA 阻性负载、每只 PNP 传感器 20 mA 预估，电源预算加 20%。接线到 XI、XO 或 XT 端子 B 侧为现场分界。应复核实际负载与浪涌、接地、过流保护、端子位置、散热和线槽容量。急停、安全回路、变频、独立模拟量及多轴驱动需按专用电路设计。原单轴音圈和 Opta 回读保留各自的回路约束。

控制器可在 [CPU 1214C DC/DC/DC](https://cache.industry.siemens.com/dl/files/302/109977302/att_1307432/v1/s71200_system_manual_en-US.pdf#page=1138)、[Portenta Machine Control](https://docs.arduino.cc/resources/datasheets/AKX00032-datasheet.pdf)、[Opta](https://docs.arduino.cc/resources/datasheets/AFX00001-AFX00002-AFX00003-datasheet.pdf) 和 [D1608E / S 扩展](https://docs.arduino.cc/resources/datasheets/AFX00005-AFX00006-datasheet.pdf)中按接口、负载和可用空间选配。西门子主控图为示意图，按订货号核对端盖内端子。交流电源可选 [DR-15-24](https://www.meanwell.com/Upload/PDF/DR-15/DR-15-SPEC.PDF) 或 [NDR-120-24](https://www.meanwell.com/Upload/PDF/NDR-120/NDR%20DIN%20rail.pdf)。每个 NDR-120-24 的 TB2 四个接点分别接入正、负分配排。

[三维布线](http://127.0.0.1:8765/?sample=voice&view=3d) 按单芯绝缘外径绘制，选线后可在属性中输入实测外径。留空按等效铜芯直径加 0.8 mm 估算，密排端子按孔距限制显示直径。线束出口分芯排列，选中高亮不改变线径。显示直径不参与载流量和裁线长度计算。

## 查看 Opta 回读柜

[打开整柜实物接线图](http://127.0.0.1:8765/?sample=opta&view=front)。工作台内可从「打开 → Opta 回读柜」创建独立样柜，在底栏点「整柜实物接线」。点击导线或右侧记录高亮两端，滚轮缩放、拖动平移。「线号」显示两端线号和端号，「保存整柜 PNG」保存全部走线。工作台计算长度使用槽中心线，图上平行展开仅用于辨认导线，交叉处不连接。

- 外部稳压 24 V DC SELV 进线以 J0 为界，F1、F2、F3 分别对模块、机械输出、固态输出供电，在柜外设置熔断保护。M 接公共 0 V，FE 单独引入。熔断器规格需根据接入点短路电流和启动浪涌确定。A1 与 A2 用侧面 AUX 插接，各自独立接电源。所有回读输入设为数字模式。
- A1 为 [Arduino Opta Lite AFX00003](https://docs.arduino.cc/resources/pinouts/AFX00001-AFX00002-AFX00003-full-pinout.pdf#page=3)，A2 为 [D1608S AFX00006](https://docs.arduino.cc/resources/datasheets/AFX00005-AFX00006-datasheet.pdf)。A1 四组机械触点分别经 X6–X9 接入 A2 每组四个输入。24 V 下每组约 16.48 mA，拆掉任一路可能低于[主机手册](https://docs.arduino.cc/resources/datasheets/AFX00001-AFX00002-AFX00003-datasheet.pdf)规定的最低负载。A2 八路固态输出的正端接受保护的正电源，负端逐一接到 A1 的 I1–I8。
- X1–X9 使用 [Phoenix Contact PTFIX 6X2,5-NS35A](https://www.phoenixcontact.com/en-us/products/distributor-terminal-block-ptfix-6x25-ns35a-bu-3273134)，每块六孔共电位。正视上排 1–3、下排 4–6，均从左至右。孔号、机械触点 a/b 和重复电源孔后缀 1/2 为工程编号。端子功能按厂商资料，图上接入位置按正面照片或参考图标定。
- 安装板 320 × 380 mm。50 根线共 100 个已接端点，余下 16 个为重复电源孔和分配块余孔。电气 PDF 首页含整柜图和 50 根线的端点对照，后附器件逐点图、走向、端子表和图片出处。

## 复现 VCM 样柜

1. 无存档时首次启动进入[多端子接线样柜](http://127.0.0.1:8765/?sample=wired)。这个链接使用独立浏览器暂存区。常规入口优先恢复原暂存或打开最近工程。「打开 → 多端子样柜」创建 26 根线的独立示例，「基础样柜」保留原 5 根线的示例。「新建」进入空白工程。在「工程设置」中改尺寸、过门点和进线口。
2. 拖入器件，或点击器件后编辑坐标。滚轮缩放，拖空白处平移，F 定位。⌘/Ctrl + D 复制，+ Z 撤销，+ Shift + Z 重做，+ S 保存。双视图联动选中，三维可拖动旋转、开关柜门与隐藏外壳。封闭后的干涉按矩形包络和柜深计算。
3. 依次点两个端子完成接线，可跨安装板、柜门与现场切换。选线可改线号、余量与必经线槽。现场段留空时不计算下料长。回路模板按已核对型号与端点角色匹配，两次应用只保留一组线。演示模板新增返回线后须填写线材及余量。
4. 保存 R01，在「保存」右侧下拉另存 R02。切到柜门，选 H1，把 X 从 132 改到 232。点击 W017 或打开下方接线表，路径 820 → 920 mm，两端各 20 mm、活动余量 150 mm，下料 1010 → 1110 mm。变更记录列出 H1 和 W017，R01 可独立重开。选工程树 D5，点「断开线槽」，在校验中定位受影响的线，再撤销。
5. 「导出生产包」可选三份 Excel 或六件套。已有保存版本且正在编辑时，选「导出已保存的 R01 六件套，保留暂存更改」可保留当前试摆。未核实线长不入裁线表。现场反馈在底栏登记。正式版先替换演示资料、完成核对及负责人登记。已派生的来源版和正式版禁止覆盖，可另存改型。浏览器暂存用于恢复未保存编辑，正式存档使用「保存」。

## 核对器件接线

在底栏点「器件接线图」，或直接打开 [A1 接线图](http://127.0.0.1:8765/?sample=wired&view=connections)。在右上角切换器件，移到板卡的接线行即可查看接点位置。点击导线可返回布盘定位。导出的《电气与端子图》先按器件展开全部接点，后附逐线走向和端子排索引。

VCM-IO 的 A1 上排为 01 至 10，下排为 11 至 20，14 个接点已接，09、10、17 至 20 备用。G1 从直流输出开始。X1 同层同号的内外侧在本样柜中一一贯通。信号、角色、极性及编号用于软件演示，实际控制板、驱动器和光栅尺须按型号与手册核实。默认不根据照片或端子数量补线。未接点显示「未接待核」，确认留空的接点可把角色改为「备用」。

## 建库与改型

「品牌库」可按品牌、类别、名称、型号或订货号筛选，点击眼睛查看大图、图片来源、许可和可用的产品资料。拖放可指定位置，点击导轨件优先使用导轨空位。运行 `python draw_symbols.py` 可根据端子定义重新绘制示意图。器件数据见 [catalog.json](web/catalog.json) 和 [伺服示例器件](recipes/servo-parts.json)。

点击选中器件的属性缩略图可放大外观、关联正面 PNG 或 JPEG，或恢复内置图。照片请裁到器件边缘，按零度安装方向拍摄。位置和旋转由工程给出，孔位和接点须按器件资料填写。带 STL 的器件三维优先显示 STL。内置 [8 类拟真图集](web/parts.png) 由内置图像生成工具生成，按 [图集坐标](web/parts.json) 取图，未按实物型号确认。迁移工程时请一并保留 workspace/assets 内的照片。

器件库底部导入按钮可下载标准端子排与自研控制板示例 JSON，格式见 [数据字段](web/schema.d.ts)。可自建器件，通过「端子」编辑端子号、层、内外侧、角色和容量，在「孔位、开孔与宏」填写加工数据及关联文件，完成后点「存入工程器件库」。替换按端子号、层与侧别匹配，不唯一或缺失时保留原导线等待重选。STL 按包络缩放显示，STEP 保留文件关联，不自动识别端子。工程内库和回路规则随版本保存。

## EPLAN 原生验证

「生成 EPLAN 工程」在本机输出 `job.json`、分页与逐对象缺项。原生阶段依赖目标 Windows 环境。本版按 [EPLAN 2026 .NET 说明](https://www.eplan.help/en-us/infoportal/content/api/2026/EplanApiDotNet.html) 和 [签名说明](https://www.eplan.help/en-us/infoportal/content/api/2026/Signing_EPLAN_assembies.html) 编写。先在开发机、使用机分别检测，核对目标版本、API 许可、签名、Pro Panel、基础项目与表格。PowerShell 示例中的目录变量由目标机实际路径提供。

```powershell
.\eplan\Probe.ps1 -Role Developer -DataRoot $dataRoot
.\eplan\Probe.ps1 -Role Runtime -DataRoot $dataRoot
# 在 VS 2022 开发者 PowerShell 中，目标为 .NET Framework 4.8.1 x64
msbuild .\eplan\Adapter.csproj "/p:EplanBin=$platformBin"
.\eplan\bin\CabinetAdapter.exe $variantBin $templateZw9 $macroRoot .\eplan\m0.json $outputRoot
```

- M0 用不含多线原理图、已配置端子图、连接清单与物料报表的 .zw9。宏目录应有 A 变体 Device.ema，单功能带部件，1 脚在抓点朝下，连接定义点在其下 25 mm。Strip.ema 为 X1 单层端子 01、02、03，内侧朝上，距抓点 X 分别 0、50、100 mm，Y 为 0。三维用预设测试布局或 Layout.ema，需部件、安装面、接点和路径网络。
- 在独立输出目录查看 result.json，核对 .zw1 恢复、TEST01 从 01 改接 03、重开与重出报表、H1 移动 10 mm 后逐线路径和长度。退出码 3 表示连接与备份已回读、三维布线未完成。
- M3 替换参数 m0.json 为导出的 job.json，宏根目录对应包含 assets 的数据目录。使用无既有布局的基础项目，三维宏抓点取未旋转包络左上角，条料宏以水平向右为基准，门上宏取关门朝向。仅支持匹配的单功能与端子排宏，跨页中断点、连接定义点须预设。复杂多功能宏、任意跨页自动走线和安装面自动吸附尚未实现。

## 验证与依赖

在 Windows 11 上，公开版可按配方生成双轴样柜，完整交接包中的 7 个工程均可读取。在 Microsoft Edge 中打开两版双轴接线图，均显示 178 根导线。抽查时，点击线号或图中的导线都能追踪到两端。样柜仍有 14 项待现场核对。

在已安装依赖并运行过 `setup_demo.py` 的虚拟环境中执行以下命令。前端测试使用 Node.js 22 或更新版本。

```sh
python -B -m unittest discover -s tests -v
node --test tests/*.test.mjs
```

运行依赖 openpyxl（MIT）、ReportLab（BSD）及其图像依赖 Pillow。前端附 Three.js r180（MIT）与 Lucide 图标（ISC，许可见 web/vendor）。重建安装包需 setuptools 和 wheel。缺少 pypdf 时会跳过 PDF 回读测试。EPLAN、Pro Panel、API 开发与运行许可及授权宏未随包分发，费用、建库校核和实装成本待询价。
