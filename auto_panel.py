"""按点表生成 24 V 控制柜。先分配设备与端子，按器件尺寸布盘，再由引擎求线槽路径。"""
from collections import defaultdict
from math import ceil

if __package__:
    from . import appearance,library,selection,mounting
    from .io_fixture import _clone
else:
    import appearance,library,selection,mounting
    from io_fixture import _clone


class LayoutError(ValueError):
    """电气候选组合在指定的安装面放不下。"""


def pack(blocks,span,margin=140):
    """控制器和侧接扩展、同一固定桥下的端子必须整体移动。"""
    rows=[];used=0
    for block in blocks:
        width=sum(d['w']+.01*(d['kind']=='terminal') for d in block)
        if width>span:raise LayoutError(f"安装板过窄，{block[0]['tag']} 组件至少需要 {ceil(width+margin)} mm 板宽")
        if not rows or used+width+22>span:
            rows.append([]);used=0
        rows[-1].append((block,width))
        used+=width+(22 if used else 0)
    return rows


class Cabinet:
    def __init__(self,need):
        self.need=need
        self.p=library.blank()
        self.p.update(fixture='assembled',number='CTRL',devices=[],library=[],extras=[],bridges=[],terminals=[])
        self.p['rules']['models']=['','']
        self.catalog={d['catalogId']:d for d in appearance.catalog_parts()}
        self.pins={};self.used=set()
        self.hdr={}
        self.term=defaultdict(list)
        self.dc={'+':[],'-':[]}
        self.power=[];self.control=[];self.door=[];self.accessories=0
        self.ducts=0

    def device(self,d):
        self.p['devices'].append(d)
        if d['order']=='HDR-60-24':
            for t in d['pins']:
                self.hdr[d['tag']+':'+t['no']]=(14,2.08) if t['no'] in ('5','6') else (16,1.31)
        for t in d['pins']:self.pins[d['tag']+':'+t['no']]=t
        return d

    def part(self,key,tag,role):
        d=_clone(self.catalog[key])
        d.update(tag=tag,circuit=role)
        if key=='mean-dr':d['order']='DR-15-24'
        item=appearance.catalog()[key]
        doc=selection.DATA.get(key,item['doc'])
        for t in d['pins']:
            t.update(capacity=1,source=f"{t['role']} · 每孔单线 · {doc}")
        if key in selection.CPU+selection.EXT or key=='mean-dr' or item.get('profile')=='plc':
            d.update(source=f"{d['order']} · {item['dimensionSource']} · {item['view']} · {doc}")
        if not any(x.get('catalogId')==key for x in self.p['library']):self.p['library'].append(_clone(d))
        return self.device(d)

    def edge(self,tag,label,x,y,ports,door=False):
        d=library.device('custom',tag,label,x,y,len(ports)*29,13,1,
            [(k,14+i*29,13,s) for i,(k,s) in enumerate(ports)],'door' if door else 'panel','接口')
        d.update(boundary=True,order='接口',model=label,brand='工程接口',supplier='现场自备',source='工程接线分界或柜体接地件')
        for t in d['pins']:t.update(source=d['source'])
        self.device(d)

    def wire(self,a,b,signal,color='绿色',area=.5,group='io',note=''):
        w=self.p['wires']
        if a in self.used or b in self.used or a==b:raise ValueError('接点重复分配 '+a+' / '+b)
        self.used.update((a,b))
        door=group=='door'
        w.append(dict(id=library.uid(),no=f'W{len(w)+1:03}',group=group,**{'from':self.pins[a]['id']},
                      to=self.pins[b]['id'],signal=signal,color=color,area=area,material='柔性多股铜线' if door else '多股铜线',
                      bundle=group.upper(),cable='',core='',note=note,stage='过门装配' if door else '柜内装配',
                      extraA=20,extraB=20,slack=150 if door else 0,included=False,confirmed=False,locked=False,via=[],lockPath=[]))
        if a in self.hdr or b in self.hdr:
            gauge,size=self.hdr.get(a) or self.hdr[b]
            w[-1].update(area=size,material=f'AWG{gauge} 多股铜线 ≥80℃',note='G1 端剥线 6 mm，全部铜丝进入端子')

    def tap(self,sign,port,label,area=.75):
        self.dc[sign].append((port,label,area))

    def ut(self,name,role,field=False):
        group=self.term[name]
        group_key=name if name in ('XP','XM') else 'signal'
        if name in ('XI','XO','XT') and role.endswith((' 0 V',' 24 V')):
            group_key='XM' if role.endswith(' 0 V') else 'XP'
        key='vcmp-pe' if name=='XPE' else self.need.parts.get(group_key,'vcmp-ut')
        d=self.part(key,f'{name}.{len(group)+1}',role)
        group.append(d)
        bottom=d['pins'][1]
        bottom.update(side='外侧')
        if field:bottom.update(role='现场接口',source=role+' · 柜外接入点 · '+bottom['source'])
        return d['tag']

    def through(self,tag,role,sign,port):
        terminal=self.ut(tag,role,True)
        if sign:self.tap(sign,terminal+':A',role)
        else:self.wire(port,terminal+':A',role,'橙色' if tag=='XO' else '绿色')
        return terminal+':B'

    def control_parts(self,cpu,extensions):
        parts=[];inputs=[]
        for j,k in enumerate([cpu,*extensions],1):
            tag=f'A{j}'
            parts.append(self.part(k,tag,'主控' if j==1 else '侧接扩展'))
            s7=selection.s7_limits(appearance.catalog()[k])
            if k=='s7-1200' or s7:
                self.tap('+','A1:X10.1','CPU 24 V')
                self.tap('-','A1:X10.2','CPU 0 V')
                self.fe='A1:X10.3'
                self.tap('-','A1:X10.6','输入公共 1M')
                if self.need.outputs:
                    for sign,port in [('+','A1:X12.1'),('-','A1:X12.2')]:
                        self.tap(sign,port,'输出组 '+self.pins[port]['role'],1.5)
                count=(s7 or selection.LIMITS[k])[0]
                inputs.extend('A1:X10.'+str(i) for i in range(7,7+count))
                if s7:
                    # AI 仅与本组公共端跨接，避开 1215C 的 2M 和两路 AQ。
                    first=4 if 'A1:X11.4' in self.pins else 1
                    self.ai_common=self.pins[f'A1:X11.{first}']['role']
                    tags=[self.ut('XAI','模拟输入短接') for _ in range(5)]
                    self.p['bridges'].append(dict(ids=[d['id'] for d in self.term['XAI']],
                                                  label='XAI.1–5',order='3030190'))
                    for i in range(3):
                        port=f'A1:X11.{first+i}'
                        self.wire(port,tags[i]+':A',self.pins[port]['role']+' 短接')
            elif k=='vcm-pmc':
                for sign,no,label in [('+','J4.1','板卡 24 V'),('-','J4.3','板卡 0 V'),('-','J3.9','输入公共')]:
                    self.tap(sign,'A1:'+no,label)
                if self.need.outputs:
                    self.tap('+','A1:J6.1','输出组 24 V',1.5)
                    self.tap('-','A1:J6.10','输出组 0 V',1.5)
                inputs.extend('A1:J3.'+str(i) for i in range(1,9))
            else:
                self.tap('+',tag+':+1',tag+' 24 V')
                self.tap('-',tag+':-1',tag+' 0 V')
                if j==1:self.fe='A1:FE'
                inputs.extend(f'{tag}:I{i}' for i in range(1,9 if j==1 else 17))
        self.control=[parts]
        return inputs

    def output(self,cpu,channel,dry=False):
        j,i,kind=channel
        if cpu=='s7-1200' or selection.s7_limits(appearance.catalog()[cpu]):return None,'A1:X12.'+str(i+2)
        if cpu=='vcm-pmc':return None,'A1:J6.'+str(i+1)
        first,last=('+','-') if kind=='ssr' else ('a','b')
        tag=f'A{j+1}:Q{i}'
        if not dry:self.tap('+',tag+first,tag+' 公共 24 V')
        return tag+first,tag+last

    def controls(self,cpu,ext,channels):
        need=self.need
        inputs=self.control_parts(cpu,ext)
        for i in range(need.start+need.stop):
            start=i<need.start
            role='启动' if start else '停止'
            tag=f'SB{i+1}'
            self.door.append(self.part(need.parts['button-no' if start else 'button-nc'],tag,role))
            a,b=('3','4') if start else ('1','2')
            x=self.ut('XD',tag+' 公共 24 V')
            y=self.ut('XD',tag+' '+role)
            self.tap('+',x+':A',tag+' 公共 24 V')
            self.wire(x+':B',tag+':'+a,tag+' 公共 24 V','红色',group='door')
            self.wire(tag+':'+b,y+':B',tag+' '+role,group='door')
            self.wire(y+':A',inputs.pop(0),tag+' '+role)
        for i,key in enumerate(need.lamps):
            tag=f'HL{i+1}'
            color=appearance.catalog()[key].get('facts',{}).get('color') or next(c for c,v in selection.LAMPS.items() if v==key)
            self.door.append(self.part(key,tag,color+'灯'))
            _,port=self.output(cpu,channels[i])
            x=self.ut('XD',tag+' 控制')
            y=self.ut('XD',tag+' 返回')
            self.wire(port,x+':A',tag+' 控制','橙色')
            self.wire(x+':B',tag+':X1',tag+' 控制','橙色',group='door')
            self.wire(tag+':X2',y+':B',tag+' 返回','蓝色',group='door')
            self.tap('-',y+':A',tag+' 返回')
        for i in range(1,need.di+1):
            tag=f'DI{i:02}'
            self.through('XI',tag+' 24 V','+',None)
            if need.pnp:self.through('XI',tag+' 0 V','-',None)
            self.through('XI',tag+' 输入',None,inputs.pop(0))
        for i,chan in enumerate(channels[len(need.lamps):],1):
            tag=f'DO{i:02}'
            common,switched=self.output(cpu,chan,need.contact)
            if need.contact:self.through('XO',tag+' COM',None,common)
            self.through('XO',tag+(' NO' if need.contact else ' 输出'),None,switched)
            if not need.contact:self.through('XO',tag+' 0 V','-',None)

    def feed(self,supply,fe):
        ac=bool(supply)
        ports=[('L','相线'),('N','中性线')] if ac else [('+','受保护 24 V'),('-','0 V')]
        ports.append(('PE','保护接地'))
        if fe:ports.append(('FE','功能接地'))
        self.edge('J0','交流进线' if ac else '直流进线',55,8,ports)
        if fe:self.wire('J0:FE',self.fe,'功能接地','粉色',1.5,'dc')
        self.edge('E1','柜体',190,8,[('PE','柜体接地')])
        self.edge('E2','安装板',239,8,[('PE','安装板接地')])
        earth=[('J0:PE','进线'),('E1:PE','柜体'),('E2:PE','安装板')]
        if self.door:
            self.edge('E3','柜门',46,36,[('PE','柜门接地')],True)
            self.pins['E3:PE'].update(y=0,direction='上')
            earth.append(('E3:PE','柜门'))
        src={'+':['J0:+'],'-':['J0:-']}
        if ac:
            q=self.part('vcmp-qf','QF1','单相进线保护')
            g=self.part(supply,'G1','24 V 控制电源')
            self.power=[[q],[g]]
            ports={
                'mean-dr':{'L':['L'],'N':['N'],'+':['+V'],'-':['-V'],'PE':[]},
                'vcmp-ndr':{'L':['TB1.3'],'N':['TB1.2'],'+':['TB2.3','TB2.4'],'-':['TB2.1','TB2.2'],'PE':['TB1.1']}
            }.get(supply) or appearance.catalog()[supply]['ports']
            for signal,color,at,end in [('L','棕色','1','2'),('N','蓝色','3','4')]:
                self.wire('J0:'+signal,'QF1:'+at,signal,color,2.5,'ac')
                self.wire('QF1:'+end,'G1:'+ports[signal][0],signal+' 经保护',color,
                          2.5 if supply=='vcmp-ndr' else 1.5,'ac')
            earth.extend(('G1:'+pin,'电源 FG') for pin in ports['PE'])
            src={sign:['G1:'+pin for pin in ports[sign]] for sign in ('+','-')}
        for i,(end,label) in enumerate(earth):
            if i%2==0:x=self.ut('XPE','保护接地')
            self.wire(end,x+(':A' if i%2==0 else ':B'),label+' PE','黄绿双色',2.5,'door' if end.startswith('E3') else 'ac')
        for sign,group,label,col in [('+','XP','24 V','红色'),('-','XM','0 V','蓝色')]:
            origins=src[sign]
            taps=self.dc[sign]
            for off in range(0,len(taps),5):
                tags=[self.ut(group,label) for _ in range(5)]
                ids=[d['id'] for d in self.term[group][-5:]]
                self.p['bridges'].append(dict(ids=ids,label=f'{group}.{off+1}–{off+5}',order='3030190'))
                for n,origin in enumerate(origins):
                    # 同一极性下每个并联输出端子各占分配排的一孔，不让多根线共压一孔。
                    desc=' 分段跨接' if off else ' 总线'+(f' {n+1}' if n else '')
                    self.wire(origin,tags[n]+':A',label+desc,col,1.5,'dc')
                for tag,(port,desc,area) in zip(tags,taps[off:off+5]):
                    self.wire(tag+':B',port,desc,col,area,'dc')
                origins=[tags[-1]+':A']

    def duct(self,face,x1,y1,x2,y2,thickness):
        self.ducts+=1
        if x1==x2:x1-=thickness/2;x2+=thickness/2
        else:y1-=thickness/2;y2+=thickness/2
        d=library.duct(f'D{self.ducts}',x1,y1,x2-x1,y2-y1,face)
        mounting.profile(d,mounting.DUCTS[thickness],40)
        self.device(d)

    def layout(self):
        need=self.need
        clusters=list(self.power)
        strips=[]
        for name in ('XPE','XP','XM','XAI','XD','XI','XO','XT'):
            parts=self.term[name]
            if not parts:continue
            per=5 if name in ('XP','XM','XAI') else (3 if name=='XI' and need.pnp else 2)
            limit=20//per*per
            dest=clusters if name in ('XPE','XP','XM') else strips
            for start in range(0,len(parts),limit):
                dest.append(parts[start:start+limit])
                self.accessories+=1
        # 先在可用板宽上试排整组器件。每档 50 mm，按占板面积比较，避免多余短排。
        thick=40 if len(self.p['wires'])<=55 else 60
        margin=2*max(70,thick+24)
        def row_size(row):
            h=max(d['h'] for block,_ in row for d in block)
            return h,43 if any(d['kind']=='power' for b,_ in row for d in b) else 28
        def arrange(width):
            available=width-margin
            lanes=[row for blocks in (clusters,self.control,strips) for row in pack(blocks,available,margin)]
            height=56+thick+sum(ceil(h+gap+28+thick) for h,gap in map(row_size,lanes))
            return width*ceil(height/25),width,lanes
        if need.width:
            if need.width<320:raise ValueError('安装板过窄，进线和竖线槽需要至少 320 mm。')
            _,width,lanes=arrange(need.width)
        else:
            low=max(450,ceil((margin+sum(d['w'] for b in self.control for d in b))/50)*50,
                    50*ceil((200+3*len(self.p['wires']))/50))
            _,width,lanes=min(arrange(w) for w in range(low,low+301,50))
        available=width-margin
        cols=min(4,(width-104)//86)
        rows=ceil(len(self.door)/cols)
        # 门上控制件靠中布置，上部预留操作铭牌空间，背面走线至左铰链。
        offset=round(max(0,(rows*68+44))) if rows else 0
        self.p['doorHeader']=offset
        for d in self.p['devices']:
            if d['face']=='door' and d.get('boundary'):d['y']+=offset
        for i,d in enumerate(self.door):
            n=min(cols,len(self.door)-i//cols*cols)
            d.update(x=round(width/2+((i%cols)-(n-1)/2)*86-d['w']/2,3),y=offset+73+(i//cols)*112-d['h']/2)
        axis=thick/2+6
        y=46+thick/2
        grooves=[y]
        for i,row in enumerate(lanes,1):
            high,clearance=row_size(row)
            cy=y+thick/2+clearance+high/2
            rail=library.rail(f'R{i}',cy-17.5)
            rail.update(x=thick+12,w=width-2*(thick+12))
            mounting.profile(rail,'0801733',7.5)
            self.device(rail)
            span=sum(w for _,w in row)
            gap=min(52,(available-span)/max(1,len(row)-1))
            x=(width-span-gap*(len(row)-1))/2
            for block,w in row:
                for d in block:
                    d.update(x=round(x,4),y=round(cy-d['h']/2,4))
                    x+=d['w']+(.01 if d['kind']=='terminal' else 0)
                x+=gap
            y=ceil(cy+high/2+28+thick/2)
            grooves.append(y)
        hinge=max(grooves[-1],offset+rows*112+30)
        if hinge!=grooves[-1]:
            hinge=max(hinge,grooves[-1]+thick+6)
            grooves.append(hinge)
        minimum=hinge+thick/2+10
        height=need.height or ceil(minimum/25)*25
        if height<minimum:raise LayoutError(f'按所选器件和散热净距，当前板宽需要高度至少 {ceil(minimum)} mm。')
        for y in grooves:self.duct('panel',axis,y,width-axis,y,thick)
        for x in (axis,width-axis):self.duct('panel',x,grooves[0],x,hinge,thick)
        if self.door:
            for y in [*range(offset+20,offset+rows*112,112),hinge]:
                self.duct('door',26,y,width-30,y,25)
            if hinge-(offset+rows*112+20)>40:self.duct('door',26,offset+rows*112+20,width-30,offset+rows*112+20,25)
            self.duct('door',26,offset+20,26,hinge,25)
        self.p.update(panel=dict(w=width,h=height),door=dict(w=width,h=height),depth=220,
                      entry=dict(x=width/2,y=height-5),hinge=dict(y=hinge,length=280))

    def finish(self):
        for name,pin in self.pins.items():
            if name not in self.used and pin['role']!='现场接口':
                pin['role']='备用'
        self.layout()
        for tag,brand,order,name,qty,model in [
            ('XP / XM / XAI' if self.term['XAI'] else 'XP / XM','Phoenix Contact','3030190','五位桥接件',len(self.p['bridges']),'FBS 5-5'),
            ('端子排','Phoenix Contact','3047028','端盖',self.accessories,'D-UT 2,5/10'),
            ('端子排','Phoenix Contact','3022276','端子排挡块',2*self.accessories,'CLIPFIX 35-5'),
            ('C01','通用','','柜体及接地件',1,f"安装面 {self.p['panel']['w']} × {self.p['panel']['h']} mm，净深 220 mm"),
            ('C01','通用','','线材、线号管、压接件及固定件',1,'按线材统计及实测长度配套')]:
            if qty:self.p['extras'].append(dict(tag=tag,brand=brand,order=order,name=name,qty=qty,model=model,
                                             unit='件' if order else '套',supplier='厂购',note=''))
        if __package__:from .circuits import bind
        else:from circuits import bind
        return bind(self.p)


def build(requirement,stock):
    spec=selection.parse(requirement,stock)
    if spec.branches:return assemble(spec,stock,None)
    excluded=set()
    errors=[]
    while True:
        try:
            choice=selection.select(spec,stock,excluded)
        except ValueError:
            if errors:raise LayoutError('所选组合放不下。'+'；'.join(dict.fromkeys(errors))) from None
            raise
        try:
            return assemble(spec,stock,choice)
        except LayoutError as exc:
            errors.append(str(exc))
            excluded.add(choice[0])


def assemble(spec,stock,choice):
    cab=Cabinet(spec)
    branches=spec.branches
    if branches:
        if branches>40 or spec.milliamps>500:raise ValueError('端子直流分配支持最多 40 路、单路 0.5 A，超出范围需重新选支路保护和导线。')
        cpu=None;ext=[];notes={}
        budget=ceil(branches*spec.milliamps*1.2/10)/100
        supply=selection.power_supply(spec,stock,budget)
        notes.update(selection.power_notes(spec,budget))
        for n in range(1,branches+1):
            for sign in ('+','-'):cab.through('XT',f'分路 {n} '+('24 V' if sign=='+' else '0 V'),sign,None)
        scope=f'{branches} 路 24 V 共电源分配，各路正负端独立引出。'
        title=f'24 V · {branches} 路直流分配柜'
    else:
        cpu,ext,channels,supply,budget,notes=choice
        cab.controls(cpu,ext,channels)
        model=cab.catalog[cpu]['model']
        title=f'{model} · {spec.inputs} 入 {spec.outputs} 出'
        scope=f"{spec.di} 路现场输入，{spec.do} 路现场输出，{spec.start+spec.stop} 只按钮，{len(spec.lamps)} 盏灯。"
        if ext:scope+=f'侧接 {len(ext)} 块 AUX 扩展，逐块供电。'
        if spec.di:scope+='输入按'+('三线 PNP' if spec.pnp else '两线干接点')+'。'
        if spec.do:scope+='输出为'+('无源常开触点。' if spec.contact else '24 V 开关量。')
    cab.feed(supply,cpu is not None and cpu!='vcm-pmc')
    p=cab.finish()
    scope+=f"进线 {spec.supply} V "+('AC' if supply else 'DC，外部限流保护')+f'，24 V 侧预估 {budget:g} A（含 20% 预留）。'
    checks=['外接端子 B 侧为接线分界。按实际负载、浪涌、电压降核对导线、分支保护和供电。']
    if spec.do or branches:
        checks.append(('每路按 ' if spec.load_known else '未给电流，暂按每路 ')+f'{spec.milliamps:g} mA 阻性负载估算。')
    if spec.contact:checks.append('无源触点负载电源外接，核对触点最小开关功率和电流。')
    if spec.pnp:checks.append(f'传感器按每只 {spec.sensor_ma:g} mA 预留。')
    if spec.stop:checks.append('停止按钮接普通数字输入，需控制逻辑处理，不具备安全急停功能。')
    if supply=='vcmp-ndr':checks.append('TB2 四端全部接线，两组同极性引线按相同截面和长度制作。')
    if supply and appearance.catalog()[supply].get('profile')=='dc-supply':
        checks.append('按原厂电源编号逐孔引出。并列同极性导线按相同截面和长度制作。')
    if supply:checks.append('复核 C16 分断能力、进线截面、下游过流保护和接地导通。')
    if cpu=='vcm-pmc':checks.append('主控预留 0.5 A，复核实际峰值，输入端电压不得超过 25 V。')
    if cpu=='s7-1200':checks.append('CPU 1214C 采用同系列实拍，按 DC/DC/DC 订货号核对端盖后的实物端子。')
    if cab.term['XAI']:checks.append(f'XAI 单独跨接未用模拟输入与 {cab.ai_common}。启用模拟量前拆除对应短接线。')
    p.update(title=title,scope=scope,checks=''.join(checks),criteria=dict(di=spec.inputs,do=spec.outputs,
             supply=spec.supply,budget=budget,cpu=cab.catalog[cpu]['order'] if cpu else ''))
    return p,scope,p['checks'],notes
