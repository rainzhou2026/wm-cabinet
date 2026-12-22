"""脉冲伺服柜。选型和端点来自配方；器件、布线、库存和校验共用工作台模型。"""
from pathlib import Path
from types import SimpleNamespace
import json
import re

if __package__:
    from . import auto_panel, circuits, hardware, library, mounting, oem_data, selection
else:
    import auto_panel, circuits, hardware, library, mounting, oem_data, selection

def recipe(text=''):
    base=Path(__file__).parent/'recipes'
    data=json.loads((base/'servo.json').read_text('utf-8'))
    s=re.sub(r'\s+','',hardware.clean(text))
    if not re.search(r'(双|两|二|(?<!\d)2)(?:个?轴|台伺服|伺服)',s):return data
    spec=json.loads((base/'dual.json').read_text('utf-8'))
    s=re.sub(r'(?<![A-Z0-9])([XY])(?=[:：=]?\d+(?:\.\d+)?(?:KW|W|千瓦|瓦))',r'\1轴',s)
    s=re.sub(r'[XY]轴?[、,，和与及/]*[XY]轴?(?:各|均|都是|均为|各为)(?=\d)', '两轴各',s)
    powers={}
    free=[]
    for clause in re.split(r'[,，;；、]|(?=[XY]轴)',s):
        axis=re.search(r'([XY])轴',clause)
        for value,unit in re.findall(r'(\d+(?:\.\d+)?)(KW|W|千瓦|瓦)',clause):
            power=float(value)*(1000 if unit in ('KW','千瓦') else 1)
            if power!=int(power) or str(int(power)) not in spec['motors']:
                raise ValueError('双轴支持分别指定 200 W 或 400 W 的单相脉冲轴')
            if axis:
                key=axis[1]
                if key in powers:raise ValueError(key+' 轴重复指定功率')
                powers[key]=int(power)
            else:free.append(int(power))
    if len(free)+len(powers)>2:raise ValueError('双轴最多指定两个功率')
    if not powers and len(free)==1:free*=2
    values=[powers[k] if k in powers else free.pop(0) if free else spec['defaults'][j] for j,k in enumerate('XY')]
    for clause in re.split(r'[,，;；、]|(?=[XY]轴)',s):
        axis=re.search(r'([XY])轴',clause)
        if not axis:continue
        allowed=spec['motors'][str(values['XY'.index(axis[1])])][:3]
        for code in re.findall(r'SV660PS[A-Z0-9]+|MS1H[A-Z0-9-]+|A9F742[0-9]+|01050202',clause):
            if (oem_data.resolve(code) or code) not in allowed:raise ValueError(axis[1]+' 轴规格与 '+code+' 不匹配')
    data.update(parts=spec['common'],axes=spec['axisIO'],example=spec['example'])
    data['extraDoor']=['断电进','断电回']
    for i,(axis,power) in enumerate(zip(data['axes'],values),1):
        drive,motor,breaker,amp=spec['motors'][str(power)]
        label=axis['label']+' 轴'
        axis.update(watts=power,amp=amp)
        for prefix,code,desc in [('U',drive,'伺服驱动'),('M',motor,'伺服电机'),('QF',breaker,'支路保护')]:
            data['parts'][prefix+str(i+(prefix=='QF'))]=[code,label+desc]
        for role,tag in [('ready','KA'+str(2*i-1)),('trip','KA'+str(2*i)),('alarm','KA'+str(4+i)),
                         ('run','HL'+str(2*i-1)),('fault','HL'+str(2*i))]:
            code,name=spec['roles'][role]
            data['parts'][tag]=[code,label+name]
    return data

def matches(text):
    if re.search(r'伺服|SERVO',text.upper()):return True
    profiles=oem_data.profiles()
    return any(profiles[code]['profile']=='servo' for code in oem_data.mentioned(text))

def required(data):
    return [v[0] for v in data['parts'].values()]+list(data['strips'].values())

def check(req,data):
    s=hardware.clean(req).replace(' ','')
    dual=bool(data.get('axes'))
    if dual:s=re.sub(r'(双|两|二|(?<!\d)2)(?:个?轴|台伺服|伺服)','',s)
    if (re.search(r'三菱|欧姆龙|松下|基恩士|台达|双伺服|[两二三四五六七八九十2-9]台伺服|三相|3相|3PH|多轴|双轴|(?:[零两二三四五六七八九十02-9]|\d{2,})(?:个)?轴|音圈|总线|OPTA|步进|变频|ETHERCAT|PROFINET|模拟量|安全|急停|(?<![A-Z])STO(?![A-Z])|防爆|抱闸|限位|超程|绝对值|回零|原点|光栅|不需要|不要|不含|取消|直流进线|24V(?:DC|直流)?(?:进线|供电)|2[23]0V(?:DC|直流)|(?:DC|直流)2[23]0V|\d+(?:路|点|DI|DO)|安装板|柜宽|柜高',s)
        or any(float(v) not in (220,230,24) for v in re.findall(r'(\d+(?:\.\d+)?)(?:V|伏)',s))
        or not dual and any(float(v)*(1000 if u in ('KW','千瓦') else 1)!=400 for v,u in re.findall(r'(\d+(?:\.\d+)?)(KW|W|千瓦|瓦)',s))):
        raise ValueError('支持单相 220/230 V 脉冲定位，单轴 400 W 或双轴各 200/400 W。所填电源、轴数或附加要求需另配回路。')
    orders=set(required(data))
    codes=list(oem_data.mentioned(req))+selection.PART_CODE.findall(hardware.clean(req))
    for code in codes:
        if (oem_data.resolve(code) or code) not in orders:
            raise ValueError('与伺服端点表不匹配的指定器件 · '+code)
    model_text=re.sub(r'6ES7\s+(?=\d)','6ES7',hardware.clean(req))
    for code in re.findall(r'(?:6ES7\d{3}-[A-Z\d-]+|SV\d{3}[A-Z0-9-]+|MS1[A-Z0-9-]+|A9F\d+|12\d\dC|S7-?\d{4}|LC1D[A-Z0-9]+|\d{7,})',model_text):
        if code=='SV660P':continue
        if (oem_data.resolve(code) or code) not in orders and not (re.fullmatch(r'12\d\dC|S7-?\d{4}',code) and any(
                code.replace('-','') in oem_data.profiles().get(k,{}).get('model','').upper().replace('-','') for k in orders)):
            raise ValueError('当前伺服回路不匹配指定型号 · '+code)

class Axis(auto_panel.Cabinet):
    def __init__(self,data):
        keys={code:hardware.identity(code) for code in required(data)}
        missing=[k for k,v in keys.items() if not v]
        if missing:raise ValueError('缺少已核对的原厂档案，请在按需求配柜中联网查型 · '+'、'.join(missing))
        super().__init__(SimpleNamespace(parts={k:keys[v] for k,v in data['strips'].items()}))
        self.spec=data
        self.parts={tag:self.part(keys[code],tag,role) for tag,(code,role) in data['parts'].items()}
        self.p.update(axisType='servo',number='SERVO-400',title='单轴伺服控制柜 · 400 W',
                      panel=dict(w=900,h=730),door=dict(w=900,h=730),depth=300,doorHeader=112,
                      hinge=dict(y=655,length=380),entry=dict(x=790,y=710),feedbackExit=140)
        self.edge('J0','单相进线',727,11,[('L','火线'),('N','中性线'),('PE','保护接地')])
        self.edge('E1','柜体',674,11,[('PE','柜体接地')])
        self.edge('E2','安装板',841,11,[('PE','安装板接地')])
        self.edge('E3','柜门',133,166,[('PE','柜门接地')],True)

    def strip(self,name,label,n,bridge=None):
        for _ in range(n):self.ut(name,label)
        if bridge:
            self.p['bridges'].append(dict(ids=[d['id'] for d in self.term[name][-n:]],label=name+' · '+label,order=bridge))

    def connect(self):
        for name,label in [('XL','进线 L'),('XN','进线 N')]:self.strip(name,label,2,'3030161')
        self.strip('XAI','AI 接 2M',3,'3030174')
        self.strip('XS','控制线截面转换',4)
        self.strip('XS','报警反馈及指示',2,'3030161')
        self.strip('XH','自保持上端',2,'3030161')
        self.strip('XH','自保持下端',2,'3030161')
        self.strip('XPE','保护接地',5)
        for row in self.spec['taps']:self.tap(*row)
        self.controls()
        self.finish_wiring()

    def controls(self):
        for a,b,port,signal in self.spec['door']:
            left=self.ut('XD',signal)
            right=self.ut('XD',signal)
            lamp=a.startswith('HL')
            if lamp:
                if port:self.wire(port,left+':A',signal,'橙色')
                self.tap('-',right+':A',signal+' 0 V')
            else:
                self.tap('+',left+':A',signal+' 24 V')
                self.wire(right+':A',port,signal,'绿色')
            self.wire(left+':B',a,signal,'橙色' if lamp else '红色',.5,'door')
            self.wire(b,right+':B',signal+' 返回','蓝色' if lamp else '绿色',.5,'door')
        for signal in self.spec.get('extraDoor',('断电进','断电回','上电进','上电回')):self.ut('XD',signal)
        for row in self.spec['lines']:self.wire(*row)

    def finish_wiring(self):
        for sign,name,label,color,origins in [('+','XP','24 V','红色',['G1:3','G1:4']),('-','XM','0 V','蓝色',['G1:1','G1:2'])]:
            for off in range(0,len(self.dc[sign]),5):
                self.strip(name,label,5,'3030190')
                tags=[d['tag'] for d in self.term[name][-5:]]
                self.p['bridges'][-1]['label']=f'{name}.{off+1}–{off+5}'
                for origin,tag in zip(origins,tags):
                    self.wire(origin,tag+':A',label+(' 跨接' if off else ' 总线'),color,1.5 if off else 1.31,'dc')
                for tag,(port,signal,area) in zip(tags,self.dc[sign][off:off+5]):
                    self.wire(tag+':B',port,signal,color,area,'dc')
                origins=[tags[-1]+':A']
        drives=[tag for tag,d in self.parts.items() if d['kind']=='drive']
        cn1={t['id']:tag for tag in drives for t in self.parts[tag]['pins'] if t['no'].startswith('CN1:')}
        for w in self.p['wires']:
            drive=cn1.get(w['from']) or cn1.get(w['to'])
            if drive:
                w.update(cable=drive+'-CN1' if len(drives)>1 else 'CN1',material='AWG24 屏蔽双绞线',
                         note='HDB44P 焊线侧，屏蔽两端接地，驱动侧接插头金属屏蔽壳')
        for i,drive in enumerate(drives):
            for pin,end,color,core in self.spec['field']:
                feedback=pin=='CN2'
                label=('XY'[i]+' 轴 ') if len(drives)>1 else ''
                self.wire(drive+':'+pin,f'M{i+1}:'+end,label+('编码器反馈' if feedback else '电机 '+end),color,
                          None if feedback else .52,'enc' if feedback else 'field')
                if not feedback:self.p['wires'][-1]['outerDiameter']=1.7
                self.p['wires'][-1].update(cable='CB'+str(i*2+1+feedback),core=core,material='原厂预制线',stage='现场接线',
                                          note='整根选购 3 m，核对路径，不按单芯下料')
        # 同排端子分层引出再折向侧槽，保留真实端点和弯折长度。
        leads={'G1:1':-12,'G1:2':-16,'G1:3':-20,'G1:4':-24,'G1:5':20,'G1:6':13,
               'KM1:A1':6,'KM1:A2':-6,'U1:PE2':13,'U1:PE':7}
        for drive in drives:leads.update({drive+':PE2':13,drive+':PE':7})
        for name,t in self.pins.items():
            if name in leads:t['leadY']=leads[name]
            if name not in self.used:t.update(role='本配置不接')
            if name.partition(':')[0] in drives:t.update(direction='左' if ':CN' in name else '右')
            if name in ('KM1:A1','KM1:A2','KM1:13','KM1:14'):t.update(direction='左')
            if name.startswith('G1:'):t.update(direction='左' if t['no'] in '1234' else '右')
        for tag,brand,order,name,qty,model,note in self.spec['extras']:
            self.p['extras'].append(dict(tag=tag,brand=brand,order=order,name=name,qty=qty,model=model,note=note,
                                         unit='根' if tag.startswith('CB') else '件' if order else '套',supplier='厂购'))

    def rail(self,no,x,w,cy,blocks):
        rail=library.rail('R'+str(no),cy-17.5)
        rail.update(x=x,w=w)
        mounting.profile(rail,'0801733',7.5)
        self.device(rail)
        span=sum(d['w']+.01 for block in blocks for d in block)
        gap=min(24,(w-span-18)/max(1,len(blocks)-1))
        if gap<0:raise ValueError(rail['tag']+' 导轨空间不足')
        x+=(w-span-gap*(len(blocks)-1))/2
        for block in blocks:
            for d in block:
                d.update(x=round(x,4),y=round(cy-d['h']/2,4))
                x+=d['w']+.01
            x+=gap

    def arrange(self):
        t=self.term
        d=self.parts
        self.rail(1,52,208,155,[t['XP'],t['XM'],t['XAI']])
        self.rail(2,52,208,352,[[d['A1']],[d['KA1']],[d['KA2']]])
        self.rail(3,52,208,552,[t['XD'],t['XS'],t['XH'],t['XPE'][3:]])
        self.rail(4,400,100,155,[[d['G1']]])
        self.rail(5,688,160,155,[[d['QF1']],[d['QF2']],t['XL'],t['XN']])
        self.rail(6,784,66,352,[t['XPE'][:3]])
        d['KM1']['auxDuct']=True
        self.rail(7,715,110,552,[[d['KM1']]])
        d['U1'].update(x=450-d['U1']['w']/2,y=400-d['U1']['h']/2)
        for channel,x1,x2,ys in [('control',28,285,[60,240,465,655]),('power',663,872,[60,240,465,655])]:
            for y in ys:self.duct('panel',x1,y,x2,y,40)
            for x in (x1,x2):self.duct('panel',x,ys[0],x,ys[-1],40)
            for item in self.p['devices']:
                if item['kind']=='duct':item.setdefault('channel',channel)
        # 接触器线圈、辅助触点单独走下部横槽，避开驱动端子。进出接触器时横跨动力槽。
        self.duct('panel',285,570,605,570,25)
        self.p['devices'][-1]['channel']='aux'
        self.duct('panel',605,510,605,600,25)
        self.p['devices'][-1]['channel']='aux'
        for i,tag in enumerate(['SB4','SB5','SB1','SB2','SB3','HL1','HL2']):
            part=d[tag]
            part.update(x=90+i*120-part['w']/2,y=185-part['h']/2)
        for y in (132,244,655):self.duct('door',26,y,870,y,25)
        self.duct('door',26,132,26,655,25)

def build(req):
    data=recipe(req)
    check(req,data)
    if data.get('axes'):
        if __package__:from .dual_panel import build_pair
        else:from dual_panel import build_pair
        return build_pair(req,data)
    c=Axis(data)
    c.connect()
    c.arrange()
    c.p['criteria']=dict(supply=230 if '230' in req else 220,inputs=5,outputs=5)
    return (circuits.bind(c.p),'单轴 400 W · 单相交流进线，24 V 控制，PNP 脉冲 + 方向。普通启停、故障复位、运行和故障灯。',
            '按 TN/TT 进线，核对上级隔离、B 型剩余电流保护与外部急停链。ALM 设为报警导通，KA2 断开 KM1 自保持，PLC 检测报警须撤销 S-ON 并锁存，失电恢复禁止自动启动。核对短路电流、保护配合及 PE 连续性，确认电机负载与行程保护、3 m 线长、PTO 频率和驱动 DI/DO 参数。SB2 为普通停止。',{})
