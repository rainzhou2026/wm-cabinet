"""共用隔离和驱动上电回路，按轴生成独立的脉冲、报警、反馈和电机连接。"""
from collections import Counter

if __package__:
    from . import circuits,servo_panel
else:
    import circuits,servo_panel


def dq(n):
    return 'A1:X12.'+str(n+3)


def di(n):
    return 'A1:X10.'+str(n+7)


def address(n):
    return f'Q{n//8}.{n%8}'


class Pair(servo_panel.Axis):
    def __init__(self,data):
        super().__init__(data)
        self.axes=data['axes']
        w,h=1120,970
        watt=' + '.join(str(a['watts'])+' W' for a in self.axes)
        self.p.update(number='SERVO-DUO',title='双轴伺服控制柜 · '+watt,
                      airGuide=dict(x=500,y=516,w=140,h=2,d=170),panel=dict(w=w,h=h),door=dict(w=w,h=h),hinge=dict(y=905,length=380),
                      entry=dict(x=970,y=950),feedbackExit=195)
        for d in self.p['devices']:
            if d.get('boundary') and d['face']=='panel':d['x']+=w-900
            if d['tag']=='E3':d['x']=107

    def drive(self,n,axis):
        label=axis['label']+' 轴 '
        u=f'U{n}:'
        q=f'QF{n+1}:'
        for phase,strip,color,pole,terminal in [('L','XK','棕色',1,1),('N','XT','蓝色',3,2)]:
            self.wire(f'{strip}.{n}:B',q+str(pole),label+'支路 '+phase,color,1.5,'ac')
            self.wire(q+str(pole+1),u+'L'+str(terminal),label+'驱动 '+phase,color,1.5,'ac')
        for off,pin in enumerate(('PE','PE2')):
            self.wire(u+pin,f'XPE.{2*n-1+off}:B',label+pin,'黄绿双色',2.5,'ac')
        for k,pin,name,color in [('pulse',41,'PULSE+ 脉冲','青色'),('direction',37,'SIGN+ 方向','紫色'),
                                 ('enable',33,'S-ON 使能','橙色'),('reset',8,'ALM-RST 复位','绿色')]:
            point=axis[k]
            signal=address(point)+' · '+label+name
            tap=self.ut('XS',signal)
            self.wire(dq(point),tap+':A',signal,color,.5,'axis')
            self.wire(tap+':B',u+'CN1:'+str(pin),signal,color,.205,'axis')
        for pin,role in [(35,'PULLHI'),(11,'COM+'),(6,'S-RDY-'),(26,'ALM-')]:
            tap=self.ut('XS',label+role)
            self.tap('-',tap+':A',label+role+' 0 V',.5)
            self.wire(tap+':B',u+'CN1:'+str(pin),label+role+' 0 V','蓝色',.205,'axis')
        ready,trip,alarm=f'KA{n*2-1}:',f'KA{n*2}:',f'KA{n+4}:'
        for relay,name in [(ready,'就绪'),(trip,'联锁'),(alarm,'报警')]:
            self.tap('+',relay+'A1',label+name+'线圈')
        self.tap('+',ready+'11',label+'就绪公共')
        self.tap('+',alarm+'11',label+'报警公共')
        self.strip('XR',label+'报警线圈分接',2,'3030161')
        for origin,pin,role,color in [(ready+'A2',7,'S-RDY+ 就绪','青色'),(f'XR.{2*n-1}:A',1,'ALM+ 报警','橙色')]:
            tap=self.ut('XS',label+role)
            self.wire(origin,tap+':A',label+role,color,.5,'axis')
            self.wire(tap+':B',u+'CN1:'+str(pin),label+role,color,.205,'axis')
        self.strip('XJ',label+'就绪输入与指示',2,'3030161')
        self.wire(ready+'14',f'XJ.{2*n-1}:A',label+'就绪触点')
        self.wire(f'XJ.{2*n-1}:B',di(axis['ready']),f"I0.{axis['ready']} · "+label+'就绪')
        # 输出光耦同时带两只 9 mA 线圈，分开的触点保证切电与 PLC 故障输入互不占用。
        for j,relay in enumerate((trip,alarm)):
            self.wire(relay+'A2',f'XR.{2*n-1+j}:B',label+'报警线圈负端','橙色')
        self.strip('XF',label+'报警反馈与指示',2,'3030161')
        self.wire(alarm+'14',f'XF.{2*n-1}:A',label+'故障常开触点','橙色')
        self.wire(f'XF.{2*n-1}:B',di(axis['alarm']),f"I0.{axis['alarm']} · "+label+'报警','橙色')

    def connect(self):
        for strip,name in [('XL','总开关 L'),('XN','总开关 N'),('XK','接触器后 L'),('XT','接触器后 N'),
                           ('XH','自保持上端'),('XH','自保持下端')]:
            self.strip(strip,name,2,'3030161')
        self.strip('XAI','未用 AI 接 3M',3,'3030174')
        self.strip('XPE','保护接地',7)
        # 切断驱动主电源后 PLC 仍有电，报警须由 PLC 在反馈消失前锁存。
        for phase,color,idx,strip,g,feed,load,out in [
                ('L','棕色',1,'XL',5,'1L1','2T1','XK'),('N','蓝色',3,'XN',6,'3L2','4T2','XT')]:
            self.wire('J0:'+phase,'QF1:'+str(idx),'进线 '+phase,color,2.5,'ac')
            self.wire('QF1:'+str(idx+1),strip+'.1:A','总开关 '+phase,color,2.5,'ac')
            self.wire(strip+'.1:B','G1:'+str(g),'控制电源 '+phase,color,2.08,'ac')
            self.wire(strip+'.2:B','KM1:'+feed,'驱动总线 '+phase,color,2.5,'ac')
            self.wire('KM1:'+load,out+'.1:A','接触器后 '+phase,color,2.5,'ac')
        for i,(src,desc) in enumerate([('J0','进线'),('E1','柜体'),('E2','安装板')],1):
            self.wire(src+':PE',f'XPE.{i}:A',desc+' PE','黄绿双色',2.5,'ac')
        self.wire('XPE.5:B','XPE.6:A','两导轨等电位连接','黄绿双色',2.5,'ac')
        self.wire('E3:PE','XPE.6:B','柜门接地','黄绿双色',2.5,'door')
        self.wire('A1:X10.3','XPE.7:A','CPU 功能地','粉色',1.5,'dc')
        self.wire('A1:X10.5','XPE.7:B','传感器电源 M 接机壳地','粉色',1.5,'dc')
        for pin,desc in enumerate(('3M 模拟公共','AI0 接 3M','AI1 接 3M'),4):
            self.wire('A1:X11.'+str(pin),f'XAI.{pin-3}:A',desc,'灰色')
        for sign,pin,name in [('+','X10.1','CPU L+'),('-','X10.2','CPU M'),
                              ('+','X12.1','输出组 4L+'),('-','X12.2','输出组 4M'),('-','X10.6','输入组 1M')]:
            self.tap(sign,'A1:'+pin,name,1.5)
        for n,axis in enumerate(self.axes,1):self.drive(n,axis)
        # SB4 给 PLC 请求，KA7 仅在新的允许沿上短时闭合。KM1 自保持由 SB5 或任一轴故障直接断开。
        self.tap('+','KA2:11','驱动上电联锁供电')
        self.wire('KA2:12','KA4:11','两轴报警常闭串联','红色',.75)
        self.tap('-','KM1:A2','接触器线圈回流',1)
        self.wire(dq(8),'KA7:A1','Q1.0 · 驱动上电单次脉冲','橙色')
        self.tap('-','KA7:A2','上电脉冲回流')
        self.tap('+','KM1:21','KM1 释放反馈公共',1)
        # KM1 辅助触点最小切换电流 5 mA，先带 9 mA 线圈，再由镀金触点接 4 mA PLC 输入。
        self.wire('KM1:22','KA8:A1','KM1 释放反馈 NC','绿色',1)
        self.tap('-','KA8:A2','释放反馈线圈回流')
        self.tap('+','KA8:11','释放反馈触点供电')
        self.wire('KA8:14',di(8),'I1.0 · KM1 释放反馈')
        self.spec['door']=self.spec['door'][:3]+[['SB4:3','SB4:4',di(7),'I0.7 驱动上电请求 NO']]
        for n,axis in enumerate(self.axes,1):
            for lamp,strip in [(2*n-1,'XJ'),(2*n,'XF')]:
                desc=axis['label']+(' 就绪' if strip=='XJ' else ' 报警信号')
                self.spec['door'].append([f'HL{lamp}:X1',f'HL{lamp}:X2',f'{strip}.{2*n}:B',desc])
        self.spec['door'].extend([['HL5:X1','HL5:X2','','控制电源'],
                                  ['HL6:X1','HL6:X2',dq(9),'Q1.1 · PLC 总故障锁存']])
        self.tap('+','XD.17:A','控制电源白灯')
        self.spec['lines']=[
            ['KA4:12','XD.21:A','两轴报警断开','红色',.75,'io'],
            ['XD.21:B','SB5:1','驱动断电 NC','红色',.75,'door'],
            ['SB5:2','XD.22:B','断电按钮返回','红色',.75,'door'],
            ['XD.22:A','XH.1:A','自保持上端','红色',.75,'io'],
            ['XH.1:B','KA7:11','上电脉冲触点供电','红色',.75,'io'],
            ['KA7:14','XH.3:A','驱动上电瞬动','橙色',.75,'io'],
            ['XH.2:A','KM1:13','自保持触点进线','红色',1,'io'],
            ['KM1:14','XH.4:A','自保持触点出线','橙色',1,'io'],
            ['XH.3:B','KM1:A1','主接触器线圈','橙色',1,'io']]
        self.controls()
        self.finish_wiring()
        self.accessories_for_pair()

    def accessories_for_pair(self):
        from copy import deepcopy
        parts=self.p['extras']
        codes={x['order']:x for x in parts if x['order']}
        for order,count in Counter(b['order'] for b in self.p['bridges']).items():
            item=codes[order]
            item.update(qty=count,tag=' / '.join(dict.fromkeys(self.tag_for(b['ids'][0]) for b in self.p['bridges'] if b['order']==order)),
                        note='按桥接片表各段对应的位数安装')
        strips=len(self.term)+2  # XPE 和 XS 各跨两条导轨
        codes['3047028'].update(qty=strips,note='每段端子排一片')
        codes['3022276'].update(qty=2*strips,note='每段端子排两侧各一件')
        codes['3201364'].update(qty=20,tag='U1 / U2 柜内端')
        codes['S6-C8'].update(qty=2,tag='U1 / U2 CN1')
        for i in (1,2):
            item=next(x for x in parts if x['tag']==f'CB{i}')
            item['note']='X 轴 · '+item['note']
            parts.append(dict(deepcopy(item),tag=f'CB{i+2}',note=item['note'].replace('X 轴','Y 轴')))
        parts.append(dict(tag='BP1',brand='按图配制',order='',name='驱动导风板及支架',model='宽 140 × 深 170 × 厚 2 mm',
                          unit='套',supplier='厂购',qty=1,note='两排驱动间，左上角 X500 Y516 mm。SV660P 硬件手册 C00 第 22 页要求配导风板，尺寸为本柜设计值。'))
        for x in parts:
            if x['tag']=='C01' and 'CN1' in x['model']:
                x.update(tag='W01',model='AWG24 五对总屏蔽双绞线，每轴独立 1 根，见整缆裁切表')
            elif x['tag']=='C01':
                x['model']=x['model'].replace('900 × 730','1120 × 970')

    def tag_for(self,uid):
        return next(d['tag'].split('.')[0] for d in self.p['devices'] if d['id']==uid)

    def arrange(self):
        t,d=self.term,self.parts
        def parts(*tags):return [[d[k]] for k in tags]
        self.rail(1,60,295,155,[t['XP'],t['XM'],t['XAI']])
        self.rail(2,60,295,355,[*parts('A1'),t['XS'][:10]])
        self.rail(3,55,305,560,[*parts('KA1','KA2','KA3','KA4','KA5','KA6','KA7'),t['XR'],t['XF'],t['XJ'],t['XS'][10:]])
        self.rail(4,60,295,782,[*parts('KA8'),t['XD'],t['XH'],t['XPE'][5:]])
        self.rail(5,515,110,155,parts('G1'))
        self.rail(6,790,270,155,[*parts('QF1'),t['XL'],t['XN']])
        self.rail(7,790,270,355,parts('QF2','QF3'))
        self.rail(8,790,270,560,[t['XPE'][:5]])
        self.rail(9,790,270,782,[*parts('KM1'),t['XK'],t['XT']])
        d['KM1']['auxDuct']=True
        for n,y in enumerate((375,660),1):
            u=d[f'U{n}']
            u.update(x=570-u['w']/2,y=y-u['h']/2)
        for zone,x1,x2 in [('control',32,384),('power',758,1088)]:
            ys=[60,248,458,665,905]
            for y in ys:self.duct('panel',x1,y,x2,y,40)
            for x in (x1,x2):self.duct('panel',x,ys[0],x,ys[-1],40)
            for duct in self.p['devices']:
                if duct['kind']=='duct':duct.setdefault('channel',zone)
        for dims in [(384,819,701,819),(701,736,701,860)]:
            self.duct('panel',*dims,25)
            self.p['devices'][-1]['channel']='aux'
        buttons=['SB4','SB5','SB1','SB2','SB3','HL5','HL1','HL2','HL3','HL4','HL6']
        for i,tag in enumerate(buttons):
            part=d[tag]
            part.update(x=74+i*97-part['w']/2,y=185-part['h']/2)
        for y in (132,244,905):self.duct('door',26,y,1094,y,40)
        self.duct('door',26,132,26,905,40)


def build_pair(req,data):
    c=Pair(data)
    c.connect()
    c.arrange()
    axes=data['axes']
    c.p['requirement']=req
    c.p['criteria']=dict(supply=230 if '230' in req else 220,inputs=9,outputs=10,axes=axes)
    scope='双轴独立脉冲定位 · '+ '，'.join(f"{a['label']} 轴 {a['watts']} W" for a in axes)+'。PTO1 Q0.0/1、PTO2 Q0.2/3。独立使能与复位。分轴显示就绪和报警，HL6 总故障由 PLC 锁存。'
    checks='现场核对进线与外部急停保护、两轴负载及行程、接地、四根预制线长度。ALM 设为报警导通，PLC 须捕获报警或运行中就绪丢失并锁存，停两轴 PTO、撤使能。KA7 只响应释放后新按下的 SB4，复位不触发上电。'
    return circuits.bind(c.p),scope,checks,{}
