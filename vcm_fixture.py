"""单轴音圈振动台。电气连线逐根指定，现场长度及未给出的机构参数保留为空。"""

if __package__:
    from . import appearance, library
    from .io_fixture import _clone
else:
    import appearance, library
    from io_fixture import _clone


def notes(p):
    return [
        ('样柜设计条件','供电与防护','单相 230 V，L、N 进入 QF1 两极，PE 直接进入接地端子。核对预期短路电流、进线载流量、上级保护与隔离，确认 C16 / 6 kA 适用。导轨、安装板、柜壳、柜门逐点测保护导通。'),
        ('供电与控制','G1 / A1','24 V 合计 5 A，J4 与 J6 独立接电。A1 数字输入上限 25 V，含波动核对，禁止提高输出补偿压降。上方留 40 mm，下方 20 mm。按实际峰值、再生能量、热负荷复核支路保护、制动吸收和通风。强电、线圈线和反馈线分槽或加隔板。'),
        ('端子排','固定桥件','普通 UT 单片 A/B 相通。XP.1–5、XM.1–5 分别用五位桥，X3.1–2、X4.1–2 各用二位桥。XPE 在同一接地导轨。线表只列导线，桥件见物料清单。'),
        ('驱动设定','U1 / M1','ESCON Studio 选 DC 电流模式，J5.1 高有效。J6.1 对 J6.2 的 0、5、10 V 对应负向、零、正向电流。先建立零指令再使能，A1 检出故障时撤使能。J5.3 设 Ready 反相，故障时导通点亮红灯，驱动失电不能靠灯判断。控制板未接 Ready，绿灯表示运行指令。'),
        ('硬件停机','SB1 / SB2','SB1 启动指令，SB2 常闭触点直接串断使能，DI1 监视使能回路。断开后控制程序应锁存，复位按钮不能自行再起动。普通停止不具备安全急停功能，须按机构风险确定独立安全回路。'),
        ('电机参数','M1','样选行程 6.4 mm，连续力 1.8 N，25 ℃ 时 2.7 Ω、4.2 W，理论热限约 1.25 A RMS。不得按驱动器 5 A 设线圈电流。核实负载、振幅、频率、导向、温升和电流纹波。L1/L2 为引线编号，核对正向。'),
        ('反馈电平','B1 / K1','U1 J4.2 供 5 V、70 mA。EM1 120 LPI 空载最大 33 mA。K1 下排 X2 接单端 TTL，上排 X4 接 24 V，A/B/Z 送 A1 J10；J10.1 的 24 V 不接读头。X2.8 悬空。'),
        ('转换器开关','PU210 §4','DIL2 位 6、7、8 开，内部 TTL 开关 1–3 开。DIL2 位 5 开、4 和 3 关，保持正交信号。DIL1 位 1–6 全关，输出 HTL。确认实机支持内部开关。'),
        ('现场端接','CB1 / CB2','电机与反馈使用独立屏蔽线，屏蔽引流在柜内接 X2.3、X3.7，现场端绝缘。TTL 只适合短线，含 CB2、WE1 和 K1 输入在内的每路电容不得超过 100 pF。读头电源纹波小于 100 mVpp。长距离改选差分链路。现场线长待测。'),
        ('模拟指令','A1 J11 / U1 J6','AO0 由 PWM 经低通滤波产生。先实测 5 V 零点稳定时间和目标频率下的幅值、相位。超出带宽时需要快速指令接口。核对控制器断电、信号断线和停止后再使能的行为。'),
        ('机械与控制','样件核对','按实物复核选型。尺带按 120 LPI、4 英寸、索引距左端 2 英寸预选。按四倍频约 52.9 µm/计数，按实际精度核定。未假设独立限位。尚未配置控制程序、调试电流环或实测振动。')
    ]


def voice_sample():
    p=library.blank()
    p.update(number='VCM-AXIS',fixture='voice',title='单轴音圈电机振动台',panel=dict(w=480,h=584),
             door=dict(w=480,h=584),depth=260,hinge=dict(y=411,length=300),entry=dict(x=245,y=580),
             devices=[],library=[],extras=[],stock='',bridges=[],
             requirement='单轴音圈电机振动台，单相 230 V 输入、24 V 控制，线圈电流指令、ABZ 光栅反馈、启动与停止、三色状态指示。样选硬件，实际负载、振幅、频率、间距和库存未提供。')
    p['rules']['models']=['','']
    ds=p['devices']
    for i,(x,y,width) in enumerate(((43,143,394),(208,331,220),(43,487,394)),1):
        d=library.rail(f'R{i}',y-17.5)
        d.update(x=x,w=width,d=7.5,model='NS 35/7.5',brand='通用',order='',source='镀锌钢导轨，按安装长度切割，固定孔按实物')
        ds.append(d)
    ducts=[(20,23,440,20),(20,247,440,38),(20,411,440,38),(20,559,440,26),
           (20,23,28,536),(460,23,28,536)]
    # 门上三排线槽，左侧向铰链汇集。
    for i,(x,y,w,h) in enumerate(ducts+[(24,176,360,20),(24,293,360,30),(24,411,360,30),(24,176,28,235)],1):
        d=library.duct(f'D{i}',x-w/2 if w<h else x,y if w<h else y-h/2,w,h,'panel' if i<=6 else 'door')
        d.update(d=35 if i<=6 else 25,brand='通用',model=f"开口配线槽 {min(w,h)} × {35 if i<=6 else 25}",order='',source='线槽按布置预留，订货前核实规格、分隔与孔距')
        ds.append(d)
    parts={d['catalogId']:d for d in appearance.catalog_parts()}
    def put(key,tag,x,y,circuit):
        d=_clone(parts[key])
        d.update(tag=tag,x=round(x-d['w']/2,4),y=round(y-d['h']/2,4),circuit=circuit)
        if not any(e.get('catalogId')==key for e in p['library']):
            p['library'].append(_clone(d))
        ds.append(d)
        return d
    def boundary(tag,name,x,y,width,pts,face='panel'):
        d=library.device('custom',tag,name,x,y,width,12,1,[(k,dx,12,role) for k,dx,role in pts],face=face,mount='接口')
        d.update(boundary=True,model=name,brand='工程接口',order='接口',supplier='现场自备',source='工程接线分界，随柜体或外部供电提供')
        for t in d['pins']:t.update(source=d['source'])
        ds.append(d)
    boundary('J0','230 V 进线',48,0,86,[('L',10,'相线'),('N',40,'中性线'),('PE',74,'保护接地')])
    boundary('E1','柜壳接地点',355,96,26,[('PE',13,'柜壳 PE')])
    boundary('E2','安装板接地点',393,96,26,[('PE',13,'背板 PE')])
    boundary('E3','柜门接地点',51,362,26,[('PE',13,'门跨接 PE')],'door')
    put('vcmp-qf','QF1',69,143,'交流总开关')
    put('vcmp-ndr','G1',165,143,'24 V 控制电源')
    put('vcm-pmc','A1',317,331,'单轴振动控制')
    drive=put('vcma-escon','U1',122,331,'电流控制')
    drive['holes']=[dict(x=x,y=y,d=4.5) for x in (4,111) for y in (14,63)]
    drive['source']+=' · 安装槽中心按图 2-2，背板通孔 4.5 mm 按 M4 螺栓预选，紧固方式待核。'
    put('vcm-pu','K1',390,487,'TTL 转 HTL')
    sets=[('XPE',105,143,3,'保护接地'),('XP',229,143,5,'+24 V'),('XM',300,143,5,'0 V'),
          ('X1',75.2,487,10,'柜门线束'),('X2',169,487,3,'电机'),('X3',267,487,7,'光栅尺'),('X4',220,487,2,'使能反馈')]
    for tag,x,y,n,circuit in sets:
        strip=[put('vcmp-pe' if tag=='XPE' else 'vcmp-ut',f'{tag}.{k+1}',x+k*5.21,y,circuit) for k in range(n)]
        if tag in ('XP','XM','X3','X4'):
            count=5 if tag in ('XP','XM') else 2
            p['bridges'].append(dict(ids=[d['id'] for d in strip[:count]],label=tag if count==5 else tag+'.1–2',order='3030190' if count==5 else '3030161'))
        for d in strip:
            d['pins'][1]['side']='外侧'
    for tag,key,x,y,role in [('HL1','xb5avb1',159,230,'电源'),('HL2','xb5avb3',246,230,'运行指令'),('HL3','xb5avb4',333,230,'故障'),
                             ('SB1','xb5aa31',202.5,346,'启动'),('SB2','xb5aa42',289.5,346,'停止')]:
        put(key,tag,x,y,role)
    put('vcm-coil','M1',170,190,'振动台线圈')
    put('vcm-em','B1',310,190,'光栅读头')
    put('vcm-lin','B2',310,218,'透射尺带')
    for i,x in [(1,210),(2,360)]:
        boundary(f'SH{i}',f'CB{i} 屏蔽层',x,194,28,[('SH',14,'现场端绝缘')],'field')
        ds[-1].update(source='电缆本体，现场端绝缘，不接电机或读头')
        ds[-1]['pins'][0].update(y=0,source=ds[-1]['source'])
    for d in ds:
        if d['face']=='field':d['viewSlot']=d['tag']
    pins={d['tag']+':'+t['no']:t for d in ds for t in d['pins']}
    for key in ('E1:PE','E2:PE'):
        pins[key].update(y=0,direction='上')
    for key in ('U1:J4.2','U1:J4.3'):
        pins[key]['direction']='左'
    def wire(group,a,b,signal,color,area=.5,cable='',core='',note='',material='多股铜线'):
        stage={'field':'现场接线','door':'过门装配'}.get(group,'柜内装配')
        w=dict(id=library.uid(),no=f"W{len(p['wires'])+1:03}",group=group,signal=signal,color=color,area=area,material=material,
               bundle=group.upper(),cable=cable,core=core,note=note,stage=stage,extraA=20,extraB=20,slack=150 if group=='door' else 0,
               included=False,confirmed=False,locked=False,via=[],lockPath=[])
        w.update({'from':pins[a]['id'],'to':pins[b]['id']})
        p['wires'].append(w)
    for a,b,s,c in [('J0:L','QF1:1','L','棕色'),('J0:N','QF1:3','N','蓝色'),('J0:PE','XPE.1:A','进线 PE','黄绿双色'),
                    ('QF1:2','G1:TB1.3','L 经保护','棕色'),('QF1:4','G1:TB1.2','N 经保护','蓝色'),
                    ('XPE.1:B','G1:TB1.1','电源 FG','黄绿双色'),('XPE.2:A','E1:PE','柜壳 PE','黄绿双色'),
                    ('XPE.3:A','E2:PE','背板 PE','黄绿双色')]:
        wire('ac',a,b,s,c,2.5)
    wire('door','XPE.2:B','E3:PE','柜门等电位','黄绿双色',2.5,note='独立柔性保护跨接，端部压接，核对截面和弯曲寿命')
    for a,b,s,c in [('G1:TB2.1','U1:J1.-','驱动 0V','蓝色'),('G1:TB2.4','U1:J1.+','驱动 +24V','红色'),
                    ('G1:TB2.2','XM.1:A','控制 0V','蓝色'),('G1:TB2.3','XP.1:A','控制 +24V','红色')]:
        wire('dc',a,b,s,c,1.5)
    for side,plus,minus,role in [('1:B','A1:J4.1','A1:J4.3','板卡'),('2:B','A1:J6.1','A1:J6.10','输出组'),('3:B','K1:X4.2','K1:X4.1','转换器')]:
        wire('dc','XP.'+side,plus,role+' 24V','红色',.75)
        wire('dc','XM.'+side,minus,role+' 0V','蓝色',.75)
    for n,(a,b,s,c) in enumerate([
        ('XP.4:B','HL1:X1','白灯电源','红色'),('XM.4:B','HL1:X2','白灯 0V','蓝色'),
        ('A1:J6.3','HL2:X1','绿灯 DO1','绿色'),('XM.5:B','HL2:X2','绿灯 0V','蓝色'),
        ('XP.5:B','HL3:X1','红灯电源','红色'),('U1:J5.3','HL3:X2','故障下拉','粉色'),
        ('XP.2:A','SB1:3','启动公共','红色'),('A1:J3.1','SB1:4','启动 DI0','绿色'),
        ('A1:J6.2','SB2:1','使能 DO0','橙色'),('X4.1:B','SB2:2','停止 NC','橙色')],1):
        wire('io',a,f'X1.{n}:A',s,c)
        wire('door',f'X1.{n}:B',b,s,c,.5,'WD1',f'{n:02}','柔性过门线束，线号两端套管')
    wire('io','X4.1:A','U1:J5.1','驱动 EN','橙色')
    wire('io','X4.2:A','A1:J3.2','使能回读 DI1','橙色')
    wire('io','A1:J3.9','U1:J5.5','使能参考地','蓝色')
    wire('axis','A1:J11.1','U1:J6.1','电流指令 AO0','紫色',.34,'WC1','1','与指令参考成对绞合')
    wire('axis','A1:J11.2','U1:J6.2','指令参考','灰色',.34,'WC1','2','差分负输入接 AO 公共端')
    for n,(k,s,c) in enumerate([(1,'线圈 L1','棕色'),(2,'线圈 L2','黑色'),(4,'屏蔽引流','灰色')],1):
        wire('axis',f'U1:J2.{k}',f'X2.{n}:A',s,c,.75 if k!=4 else None,'WM1',str(n) if k!=4 else 'SH','DC 电机模式，J2.3 不接')
        if k!=4: wire('field',f'X2.{n}:B',f'M1:L{n}',s,c,.75,'CB1',str(n),'屏蔽层引流至 X2.3:B，现场端绝缘，核实正向')
    for n,s,c in [(2,'5V','红色'),(3,'编码器地','黑色')]:
        wire('enc',f'U1:J4.{n}','X3.3:A' if n==2 else 'X3.1:A',s,c,.081,'WJ4',str(n),'IDC 10 位，AWG28 经转接压接到端子适配截面，余芯独立绝缘')
    for n,k,s,c in [(2,9,'输入地','黑色'),(4,7,'A','青色'),(5,5,'B','紫色'),(6,3,'Z','橙色'),(7,1,'屏蔽引流','灰色')]:
        wire('enc',f'X3.{n}:A',f'K1:X2.{k}',s,c,.25 if n!=7 else None,'WE1',str(n) if n!=7 else 'SH','PU210 单端 TTL 输入，X2.8 不接')
    for n,k,s,c in [(3,2,'A','青色'),(5,3,'B','紫色'),(7,4,'Z','橙色')]:
        wire('enc',f'K1:X4.{n}',f'A1:J10.{k}',s+' · HTL',c,.34,'WE2',s,'参考 K1 X4.1 与 A1 J4.3 的公共 0V')
    for n,k,s,c in [(1,1,'读头 GND','黑色'),(3,4,'读头 5V','红色'),(4,3,'A','青色'),(5,5,'B','紫色'),(6,2,'Z','橙色')]:
        wire('field',f'X3.{n}:B',f'B1:{k}',s,c,.25,'CB2',str(k),'按 EM1 针号制作，屏蔽层引流接 X3.7:B，远端绝缘，短线实测波形')
    for i,end in [(1,'X2.3:B'),(2,'X3.7:B')]:
        wire('field',end,f'SH{i}:SH','屏蔽引流','灰色',None,f'CB{i}','SH','仅柜内端接，现场端绝缘',material='随缆屏蔽层')
    used={w[k] for w in p['wires'] for k in ('from','to')}
    for name,t in pins.items():
        if t['id'] not in used:
            if t['role']=='NC' or name in ('U1:J2.3','K1:X2.8','K1:X2.2','K1:X2.4','K1:X2.6','A1:J10.1'):
                t.update(role='本配置不接',capacity=0)
            else:
                t['role']='备用'
    def extra(tag,brand,order,name,qty=1,note='',model=''):
        p['extras'].append(dict(tag=tag,brand=brand,order=order,model=model or order,name=name,qty=qty,unit='件',supplier='厂购',note=note))
    extra('XP、XM','Phoenix Contact','3030190','五位桥接件',2,model='FBS 5-5')
    extra('X3、X4','Phoenix Contact','3030161','两位桥接件',2,model='FBS 2-5')
    extra('端子排','Phoenix Contact','3047028','端盖',len(sets),model='D-UT 2,5/10')
    extra('端子排','Phoenix Contact','3022276','端子排挡块',len(sets)*2,'每组两端各一件，适配 NS35/7.5','CLIPFIX 35-5')
    extra('C01','通用','','金属柜体、安装板及门接地件',1,'板面 480 × 584 mm，净深 260 mm；核实防护与散热','单门箱体')
    extra('U1 J4','3M','89110-0101','编码器 IDC 母座',1,'配 1.27 mm 10 芯排线，核对防反插方向')
    extra('WJ4','通用','','10 芯排线和过渡线束',1,'AWG28 到 0.25 mm² 过渡端接','1.27 mm 排线')
    extra('B1','US Digital','CON-LC5','EM1 配套 5 芯接插件',1,'22–26 AWG，随插壳配 5 只压接端子。核对 1 脚方向。https://www.usdigital.com/products/accessories/connectors/con-lc5/')
    extra('U1','maxon','','驱动器配套插拔端子',1,'核对驱动器是否随附','J1/J2/J5/J6 插头套件')
    for tags,desc,spec,note in [
        ('CB1、WM1','线圈屏蔽线','2 × 0.75 mm² + 屏蔽','核对拖链行程和弯曲寿命'),
        ('CB2','光栅屏蔽线','5 × 0.25 mm² + 屏蔽','选低电容柔性线，核对每通道总电容'),
        ('WE1','读头柜内信号线','4 × 0.25 mm² + 屏蔽','K1 输入侧，短线敷设'),
        ('WD1','柔性过门线束','10 × 0.5 mm²','另设 2.5 mm² 黄绿柔性跨接'),
        ('WC1','模拟指令双绞线','2 × 0.34 mm²','与驱动功率线分开')
    ]:
        extra(tags,'通用','',desc,1,note+'，长度按实际路由及端接余量核定',spec)
        p['extras'][-1]['unit']='套'
    extra('C01','通用','','走线及安装辅材',1,'按线材统计和实测长度配线，另配屏蔽夹、冷压头、进线接头、线号管、分隔板和紧固件','分立线及安装辅料')
    if __package__:from .circuits import bind
    else:from circuits import bind
    return bind(p)
