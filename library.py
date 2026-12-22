"""本机演示库。尺寸与接点只用来验证软件，未绑定实物型号。"""
from datetime import date
from uuid import uuid4


def uid():
    return uuid4().hex


def device(kind, tag, name, x, y, w, h, d, pins=(), face='panel', mount='导轨'):
    def pin(no, px, py, role, side='内侧'):
        return dict(id=uid(), no=no, layer='1', side=side, role=role, x=px, y=py,
                    direction='上' if py == 0 else '下', source='演示接点', capacity=1)
    return dict(id=uid(), tag=tag, kind=kind, name=name, model='DEMO-'+tag.rstrip('0123456789'),
                order='EX-'+kind.upper(), brand='演示', supplier='现场自备' if face == 'field' else '厂购',
                face=face, x=x, y=y, w=w, h=h, d=d, rotation=0, mount=mount, holes=[],
                cutout=None, pins=[pin(*p) for p in pins], circuit='', version='1.0',
                source='演示数据 · 尺寸和接点待核实', confirmed=False, macro='', macro3d='', modelFile='')


def equipment():
    a = device('board','A1','运动控制板',84,108,156,176,58,[
        ('01',42,176,'供电'),('02',114,0,'控制'),('03',110,176,'采集')],mount='螺钉')
    a['supplier']='甲供'
    a['holes']=[dict(x=x,y=y,d=4) for x in (8,148) for y in (8,168)]
    u = device('drive','U1','音圈驱动器',266,98,126,200,138,[
        ('A',34,0,'控制'),('B',94,0,'供电'),('C',36,200,'反馈'),('D',94,200,'线圈')])
    g = device('power','G1','直流电源',420,110,100,168,105,[
        ('001',30,168,'供电'),('002',70,168,'供电'),('IN',50,0,'电源输入')])
    x = device('terminal','X1','接线端子排',100,390,240,90,48,[
        ('01',30,0,'反馈'), ('02',60,0,'线圈'), ('03',90,90,'指示输出'),
        ('04',120,90,'指示返回'), ('05',150,0,'备用'), ('06',180,0,'备用'),
        ('01',30,90,'反馈','外侧'), ('02',60,90,'线圈','外侧')])
    h = device('lamp','H1','柜门指示灯',132,350,56,56,70,[
        ('1',28,56,'指示输入'),('2',46,56,'指示返回')],face='door',mount='面板开孔')
    h['holes']=[dict(x=28,y=28,d=22)]
    m = device('motor','M1','音圈电机',237,205,126,90,94,[
        ('线圈',32,0,'线圈','外侧'), ('光栅尺',96,0,'反馈','外侧')],face='field',mount='现场')
    for dev,group in zip([a,u,g,x,h,m],['控制','驱动','电源','外部接口','指示','反馈']):
        dev['circuit']=group
    return [a,u,g,x,h,m]


def duct(tag,x,y,w,h,face='panel'):
    item=device('duct',tag,'配线槽',x,y,w,h,45,face=face,mount='螺钉')
    item['model']='演示 32 × 45'
    return item


def rail(tag,y):
    item=device('rail',tag,'DIN 导轨',76,y,448,35,8,mount='螺钉')
    item['model']='演示 TS 35'
    return item


def blank():
    return dict(schemaVersion=1,id=uid(),number='NEW-001',title='未命名工程',
                cabinet='C01',revision='R01',parent='',date=date.today().isoformat(),
                status='草稿',units='mm',panel=dict(w=600,h=700),door=dict(w=600,h=700),
                depth=260,hinge=dict(y=548,length=260),entry=dict(x=430,y=680),
                devices=[],wires=[],feedback=[],reviewer='',
                library=equipment()+[rail('R1',165),duct('D1',40,42,520,32),duct('D2',24,58,32,586)],
                rules=dict(id='door-indicator',version='1.0',models=['DEMO-X','DEMO-H'],
                           roles=[['指示输出','指示输入'],['指示返回','指示返回']],numbering='独立编号'))


def sample():
    p = blank()
    p.update(title='单轴音圈电机振动台',number='VCM-001')
    a,u,g,x,h,m = equipment()
    p['devices'] = [rail('R1',173),rail('R2',418),
                    duct('D1',24,58,32,586),duct('D2',544,58,32,586),
                    duct('D3',40,42,520,32),duct('D4',40,329,520,32),
                    duct('D5',40,532,520,32),duct('D6',40,628,520,32),
                    duct('D7',40,532,520,32,'door'), a,u,g,x,h,m]
    def wire(no,dev1,n1,dev2,n2,signal,color,stage='柜内装配'):
        return dict(id=uid(), no=no, **{'from':dev1['pins'][n1]['id']}, to=dev2['pins'][n2]['id'],
                    signal=signal,color=color,area=0.75,material='演示线材',bundle='B01',cable='',core='',note='',
                    stage=stage,extraA=20,extraB=20,slack=150 if dev2 is h else 0,
                    included=False,confirmed=False,locked=False,via=[],lockPath=[])
    p['wires'] = [wire('W001',g,0,a,0,'电源','红色'),wire('W002',a,1,u,0,'控制','绿色'),
                  wire('W016',u,2,x,0,'反馈','橙色'),wire('W017',x,2,h,0,'运行指示','蓝色','过门装配'),
                  wire('W018',x,6,m,1,'光栅反馈','紫色','现场接线')]
    p['wires'][-1].update(cable='CB1',core='01',note='现场示意，端接方式待核实',area=None,extraB=None)
    return p


def wired_sample():
    """独立的软件演示样柜，沿用样柜安装面，端子功能和线材均为演示定义。"""
    p = sample()
    p.update(title='多端子接线样柜', number='VCM-IO')
    parts = {d['tag']: d for d in p['devices'] if d['pins']}
    a, u, g, x, h, m = (parts[tag] for tag in ('A1', 'U1', 'G1', 'X1', 'H1', 'M1'))
    for d in parts.values():
        d.update(pins=[], source='软件演示定义，未关联实物型号')
    g['source'] = '软件演示电源，以直流输出为回路起点'
    x['source'] = '软件演示贯通端子排，同层同号的内外侧一对一贯通，不同号相互独立'

    contacts = {}

    def row(d, xs, y, roles, start=1, side='内侧'):
        for i, (px, role) in enumerate(zip(xs, roles, strict=True), start):
            no = str(i) if d is h else f'{i:02}'
            pin = dict(id=uid(), no=no, layer='1', side=side, role=role, x=px, y=y,
                       direction='上' if y < d['h']/2 else '下', source=d['source'], capacity=1)
            d['pins'].append(pin)
            name = d['tag'] + ':' + no + (side if d is x else '')
            contacts[name] = pin['id']

    # 图集只用于对齐两排接点的图形位置。编号、功能与连接在此独立定义。
    board_x = (26, 37, 48, 59, 70, 84, 94, 105, 116, 126)
    row(a, board_x, 12, ['供电正', '供电返回', '控制输出+', '控制输出-', '使能输出', '使能返回',
                         '就绪输入', '就绪返回', '备用', '备用'])
    row(a, board_x, 164, ['位置输入+', '位置输入-', '故障输入', '故障返回', '指示输出', '指示返回',
                          '备用', '备用', '备用', '备用'], 11)
    drive_x = range(14, 113, 14)
    row(u, drive_x, 0, ['供电正', '供电返回', '控制输入+', '控制输入-', '使能输入', '使能返回',
                        '就绪输出', '就绪返回'])
    row(u, drive_x, 200, ['位置输出+', '位置输出-', '故障输出', '故障返回',
                          '光栅输入+', '光栅输入-', '线圈输出+', '线圈输出-'], 9)
    row(g, (26, 42, 57, 73), 0, ['控制板供电', '控制板返回', '驱动供电', '驱动返回'])
    row(g, (26, 42, 57, 73), 168, ['备用'] * 4, 5)
    strip_x = (38, 72, 106, 139, 172, 205)
    row(x, strip_x, 0, ['光栅反馈+', '光栅反馈-', '指示接入', '指示回线', '线圈+', '线圈-'])
    row(x, strip_x, 90, ['光栅反馈+', '光栅反馈-', '指示输出', '指示返回', '线圈+', '线圈-'], side='外侧')
    row(h, (12, 44), 56, ['指示输入', '指示返回'])
    row(m, (22, 46, 78, 102), 0, ['光栅反馈+', '光栅反馈-', '线圈+', '线圈-'], side='外侧')

    # 本样柜的器件库与现有实例使用相同端子定义，替换器件时按号、层、侧匹配。
    for item in p['library']:
        if item['tag'] in parts:
            d = parts[item['tag']]
            item.update(source=d['source'], pins=[dict(t, id=uid()) for t in d['pins']])

    p['wires'] = []

    def connect(n, start, end, signal, color, cable='', core=''):
        door = end.startswith('H1:')
        stage = '现场接线' if cable else ('过门装配' if door else '柜内装配')
        p['wires'].append(dict(id=uid(), no=f'W{n:03}', **{'from': contacts[start]}, to=contacts[end],
                               signal=signal, color=color, material='软件演示线材', area=None if cable else 0.75,
                               bundle=cable or ('B02' if door else 'B01'), cable=cable, core=core,
                               note='现场段长度及端接方式待核实' if cable else '', stage=stage,
                               extraA=20, extraB=None if cable else 20, slack=150 if door else 0,
                               included=False, confirmed=False, locked=False, via=[], lockPath=[]))

    connect(1, 'G1:01', 'A1:01', '控制板供电', '红色')
    connect(2, 'G1:02', 'A1:02', '控制板返回', '黑色')
    connect(3, 'G1:03', 'U1:01', '驱动供电', '红色')
    connect(4, 'G1:04', 'U1:02', '驱动返回', '黑色')
    connect(5, 'A1:03', 'U1:03', '驱动控制+', '绿色')
    connect(6, 'A1:04', 'U1:04', '驱动控制-', '白色')
    connect(7, 'A1:05', 'U1:05', '使能', '蓝色')
    connect(8, 'A1:06', 'U1:06', '使能返回', '灰色')
    connect(9, 'U1:07', 'A1:07', '就绪', '橙色')
    connect(10, 'U1:08', 'A1:08', '就绪返回', '灰色')
    connect(11, 'U1:09', 'A1:11', '位置反馈+', '紫色')
    connect(12, 'U1:10', 'A1:12', '位置反馈-', '白色')
    connect(13, 'U1:11', 'A1:13', '故障', '黄色')
    connect(14, 'U1:12', 'A1:14', '故障返回', '灰色')
    connect(15, 'X1:02内侧', 'U1:14', '光栅反馈-', '白色')
    connect(16, 'X1:01内侧', 'U1:13', '光栅反馈+', '紫色')
    connect(17, 'X1:03外侧', 'H1:1', '运行指示', '蓝色')
    connect(18, 'X1:01外侧', 'M1:01', '光栅反馈+', '紫色', 'CB1', '01')
    connect(19, 'X1:04外侧', 'H1:2', '指示返回', '灰色')
    connect(20, 'X1:02外侧', 'M1:02', '光栅反馈-', '白色', 'CB1', '02')
    connect(21, 'A1:15', 'X1:03内侧', '运行指示', '蓝色')
    connect(22, 'A1:16', 'X1:04内侧', '指示返回', '灰色')
    connect(23, 'U1:15', 'X1:05内侧', '线圈+', '红色')
    connect(24, 'U1:16', 'X1:06内侧', '线圈-', '黑色')
    connect(25, 'X1:05外侧', 'M1:03', '线圈+', '红色', 'CB2', '01')
    connect(26, 'X1:06外侧', 'M1:04', '线圈-', '黑色', 'CB2', '02')
    return p
