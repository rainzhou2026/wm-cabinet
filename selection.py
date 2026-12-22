"""以回路需求生成控制器候选，与实际持有量一起比较。电流为预选预算。"""
from dataclasses import dataclass,field
from math import ceil
import re

if __package__:
    from . import oem_data
    from .appearance import catalog
    from .hardware import clean
else:
    import oem_data
    from appearance import catalog
    from hardware import clean

OPTA=('opta-03','opta-01','opta-02')
CPU=(*OPTA,'s7-1200','vcm-pmc')
EXT=('opta-variants','opta-dig')
# 额定点数、空载预算 A。PMC 的 0.5 A 为本工程预留，非铭牌额定值。
LIMITS={'s7-1200':(14,10,.5),'vcm-pmc':(8,8,.5),**{k:(8,4,2.2/24) for k in OPTA}}
S7_DOC='https://cache.industry.siemens.com/dl/files/302/109977302/att_1307432/v1/s71200_system_manual_en-US.pdf#page=1138'
OPTA_DOC='https://docs.arduino.cc/resources/datasheets/AFX00001-AFX00002-AFX00003-datasheet.pdf#page=7'
DATA={'s7-1200':S7_DOC,**{k:OPTA_DOC for k in OPTA}}
LAMPS={'白':'xb5avb1','绿':'xb5avb3','红':'xb5avb4','橙':'xb5avb5','蓝':'xb5avb6'}


def s7_limits(item):
    """只接入已标定的单组 24 V 晶体管输出、双 AI 接口。"""
    if item.get('profile')!='plc' or item.get('interface')!='s7-1200-dc-dc-dc':return None
    facts=item.get('facts',{})
    di,do,ma=(facts.get(k) for k in ('di','do','current_ma'))
    if (facts.get('input_v')!=24 or facts.get('ai')!=2 or
            not all(type(n) is int and 0<n<=16 for n in (di,do)) or
            not isinstance(ma,(int,float)) or not 0<ma<=5000):return None
    ao=facts.get('ao',0)
    if ao not in (0,2):return None
    # 1215C 的 X11 前三针是模拟输出，只有 3M、AI 0、AI 1 可短接。
    analog=('2M','AQ 0','AQ 1','3M','AI 0','AI 1') if ao else ('2M','AI 0','AI 1')
    pins=dict(label.split('/',1) for _,labels,_ in item['rows'] for label in labels)
    expected={f'X{block}.{i+1}' for block,n in ((10,6+di),(11,len(analog)),(12,2+do)) for i in range(n)}
    if pins.keys()!=expected or any(pins[f'X11.{i}']!=role for i,role in enumerate(analog,1)):return None
    if (pins['X12.1'],pins['X12.2'])!=(('4L+','4M') if ao else ('3L+','3M')):return None
    return di,do,ma/1000


def _check_parts(text,table):
    """通用回路无法适配指定器件时，避免静默换型。"""
    for code in oem_data.mentioned(text):
        if oem_data.profiles()[code]['profile'] in ('plc','servo','relay','breaker','motor','contactor'):
            if not any(d['order']==code and s7_limits(d) for d in table.values()):
                raise ValueError(code+' 未入库或未建立通用 24 V 接线规则，不能用其他型号代替。')
    compact=text.replace(' ','')
    for key,item in table.items():
        if key in CPU+EXT or key in ('opta-pmc','vcmp-qf'):continue
        if item.get('profile')=='plc':
            if s7_limits(item):continue
        elif (item.get('profile') not in ('servo','relay','breaker','motor','contactor') and
              item['group'] not in ('PLC 与扩展','接触器与继电器','断路器与隔离','运动控制与驱动','控制板与远程 I/O')):continue
        for value in (item['order'],item['model'],*item.get('aliases',[])):
            code=clean(value).replace(' ','')
            if code and any(re.search(r'(?<![A-Z0-9])'+re.escape(needle)+r'(?![A-Z0-9])',source)
                            for needle,source in ((clean(value),text),(code,compact))):
                raise ValueError(value+' 未建立通用 24 V 回路接线规则，不能用其他型号代替。')
    unknown=re.search(r'A9[FDA]\d{5}|LC1D\d{2}BD|SV\d{3}[A-Z0-9-]*|PLC-RSC[A-Z0-9/.-]*|中间继电器|驱动器',compact)
    if unknown:raise ValueError(unknown[0]+' 不能直接接入通用 24 V 开关量回路。')


@dataclass
class Need:
    di:int
    do:int
    start:int
    stop:int
    lamps:list
    supply:int
    contact:bool
    pnp:bool
    milliamps:float
    load_known:bool
    sensor_ma:float
    width:int
    height:int
    text:str
    branches:int=0
    output_type:str='out'
    parts:dict=field(default_factory=dict)

    @property
    def inputs(self):return self.di+self.start+self.stop
    @property
    def outputs(self):return self.do+len(self.lamps)


def _chinese(m):
    s=m[0].replace('两','二')
    n='零一二三四五六七八九'
    if '十' in s:
        a,b=s.split('十')
        return str((n.index(a) if a else 1)*10+(n.index(b) if b else 0))
    return str(n.index(s))


_LEVEL=r'(?:(?:DC|直流)?24V(?:DC|直流)?)?'
_SIGNAL=re.compile(r'(?P<ssr>固态(?:继电器)?|SSR)|(?P<source>PNP|源型|晶体管)|(?P<dry>(?:常开)?(?:干接点|干触点|无源(?:触点)?|机械触点|(?:机械)?继电器))')


def _signals(text,di,do):
    """就近绑定前置、后置及括号内的信号类型，防止输出类型改写输入接线。"""
    if re.search(r'常闭(?!按钮|按键)|(?<![A-Z])NC(?![A-Z])',text):
        raise ValueError('当前仅支持常开输出，常闭触点需补充对应端子图。')
    if re.search(r'光耦|漏型|开集电极|推挽|双向输出|双向触点',text):
        raise ValueError('该信号接口尚未建模，请核对输入输出类型和接线图。')
    for decl in re.finditer(r'(?:输入|输出|DI|DO)(?:类型|方式|形式|模式)(?:为|是|:|=)?',text):
        if not _SIGNAL.match(text,decl.end()):
            raise ValueError('未识别输入或输出类型，请明确干接点、PNP 或固态输出。')
    for label in re.findall(r'(?:输入|输出|DI|DO)\(([^)]*)\)',text):
        if not _SIGNAL.search(label) and not re.search(r'24V|每路|电流|数字量|开关量|\d+(?:MA|A|路|点)',label):
            raise ValueError(f'未识别信号类型“{label}”，请明确输入和输出接口。')
    inputs=set()
    outputs=set()
    for m in _SIGNAL.finditer(text):
        after=re.match(r'(?:型|信号)?(输入|DI|传感器|采集|输出|DO)',text[m.end():])
        before=re.search(r'(输入|DI|输出|DO)(?:\d+(?:路|点)?)?(?:类型|方式|形式|模式)?(?:为|是|:|=)?\(?$',text[:m.start()])
        if after or before:
            is_input=(after or before)[1] in ('输入','DI','传感器','采集')
        elif m[0] in ('晶体管','源型') or m.lastgroup=='ssr' or (do and not di):
            is_input=False
        elif di and not do:
            is_input=True
        else:
            raise ValueError(f'请写明“{m[0]}”对应输入还是输出。')
        if is_input and (m.lastgroup=='ssr' or m[0] in ('晶体管','源型')):
            raise ValueError('当前输入仅支持两线干接点或三线 PNP 传感器。')
        (inputs if is_input else outputs).add(m.lastgroup)
    if len(inputs)>1:raise ValueError('当前无法混接两线干接点和三线 PNP 输入，请分别设计。')
    if len(outputs)>1:raise ValueError('当前无法混接多种输出类型，请分别设计。')
    return 'source' in inputs,next(iter(outputs),'out')


# 位置匹配时一次消费“数量+对象”或“对象+数量”，相邻点数不再交叉借用。
_TYPES={
    'branches':r'(?:(?:DC)?24V(?:DC|直流)?)?(?:电源)?(?:配电|分配|分支供电|分路供电)(?:柜|箱)?(?:输出)?',
    'di':_LEVEL+r'(?:(?:PNP|干接点|干触点|无源|开关量|数字量|数字|传感器|开关)(?:信号)?)?(?:输入|DI(?![A-Z]))|PNP传感器|干接点采集|开入|入(?=\d|[,、。]|$)',
    'do':_LEVEL+r'(?:(?:PNP|源型|(?:常开)?(?:干接点|干触点)|无源|机械触点|(?:固态|机械)?继电器|晶体管|开关量|数字量|数字|固态|SSR)(?:信号)?)?(?:输出|DO(?![A-Z]))|开出|出(?=\d|带|含|启停|[,、。]|$)',
    'pair':r'(?:启停|启动停止)(?:按钮|按键)?',
    'start':r'(?:[红绿黑蓝白黄橙]色?)?(?:启动(?:按钮|按键)?|常开按钮)|[绿黑蓝白黄橙]色?按钮',
    'stop':r'(?:[红绿黑蓝白黄橙]色?)?(?:停止(?:按钮|按键)?|常闭按钮)|红色?按钮',
    'button':r'按钮|按键',
    **{key:c+r'色?(?:指示)?灯' for c,key in LAMPS.items()},
    'lights':r'(?:状态|LED)?指示灯|灯',
}
_LABEL=re.compile('|'.join(f'(?P<{k}>{v})' for k,v in _TYPES.items()))
_OBJECT='|'.join(_TYPES.values())
_UNIT=r'(?:路|点|只|个|盏|组|颗|通道|支路)'
_QUANTITY=re.compile(
    rf'(?<![\d.])(?P<before>\d+){_UNIT}?(?:现场|外部|柜门|门上|独立)?(?P<item>{_OBJECT})'
    rf'|(?P<name>{_OBJECT})(?:数量|点数|通道数)?(?:为|:|=|X|×)?'
    # “启停按钮 2 盏灯”中的 2 属于灯，不能被“按钮”后置数量提前取走。
    r'(?!\d+(?:盏|只|个|颗|组)?(?:[红绿白蓝橙]色?)?(?:指示灯|灯|启停|启动按钮|停止按钮)(?!\d))'
    rf'(?P<after>\d+)(?![\d.V]|MA|A|伏|毫安|安|MM){_UNIT}?'
)


def _counts(text):
    result={}
    unmatched=[]
    end=0
    for m in _QUANTITY.finditer(text):
        unmatched.append(text[end:m.start()])
        end=m.end()
        label=m['item'] or m['name']
        key=_LABEL.fullmatch(label).lastgroup
        n=int(m['before'] or m['after'])
        if key=='pair' and n==2 and re.search('2[个只]',m[0]):n=1
        if key in result and n!=result[key]:
            raise ValueError('同一类点数有多个数值，请合并写成现场 DI、DO 总数，按钮、灯另列。')
        result[key]=n
    unmatched.append(text[end:])
    if re.search(r'\d+(?:路|点|通道)[^,、。;]{0,16}(?:输入|输出|DI|DO)',','.join(unmatched)):
        raise ValueError('有输入或输出点数未识别，请核对信号类型和数量。')
    return result


# 一次取完整型号，保留小数、派生型号及后缀。未核对的近似品不借用原型号端子。
_SUFFIX=r'[A-Z0-9_./-]*'
PART_CODE=re.compile(r'(?<![A-Z0-9_./-])(?:A9F742\d{2}|LC1D\d{2}BD|XB5[A-Z0-9]|[NEMH]?DR-\d|30\d{5}|UT\s*2[.,]5(?:\s*(?!DI\b|DO\b)[A-Z]{2})?)'+_SUFFIX)
_NEGATIVE=r'(?:不要|不使用|不用|不需要|不带|不配|不含|不设|不选|排除|取消|去掉|没有|无需|无(?!源))(?:使用|选用|配置|安装|采用)?'


def _requested(text,table):
    if re.search(_NEGATIVE+r'[^,、。;]{0,14}(?:XB5|[NEMH]?DR-\d|UT\s*2[.,]5|30\d{5}|[绿红白蓝橙黄黑]色?(?:指示灯|灯|(?:启动|停止)?按钮))',text):
        raise ValueError('请直接列出允许选用的电源、端子和门件，无法执行该排除条件。')
    requested={}
    for match in PART_CODE.finditer(text):
        code=match[0]
        def norm(v):
            return clean(v).replace(' ','').replace('.',',') if code.startswith('UT') else clean(v)
        key=next((k for k,v in table.items() if norm(code) in (norm(v['order']),norm(v['model']))),None)
        if not key:raise ValueError(code+' 尚未取得完整的安装和端子资料，不能代用其他型号。')
        requested[code]=key
    return requested


def check_fixture(requirement,project):
    table=catalog()
    used={d.get('order') for d in project['devices']}
    for code,key in _requested(clean(requirement),table).items():
        if table[key]['order'] not in used:
            raise ValueError('固定回路未使用 '+code+'，需要重新核对供电和端子接线。')


def parse(requirement,stock=None):
    text=clean(requirement)
    table=catalog()
    _check_parts(text,table)
    stock=stock or {}
    specified={}
    text=re.sub(r'(?:[一二三四五六七八九两]?十[一二三四五六七八九]?|[一二三四五六七八九两])(?=\s*(?:路|点|只|个|盏|组|入|出|DI|DO))',_chinese,text)
    requested=_requested(text,table)
    terminals=set()
    def label(m):
        code=m['code']
        key=requested[code]
        item=table[key]
        if not code.startswith('XB5'):
            if code.startswith(('UT','30')):
                if key!='vcmp-pe':terminals.add(key)
                return ','
            return ','+code+','
        profile=item.get('profile','pilot' if code.startswith('XB5AVB') else 'button-no' if code.endswith('1') else 'button-nc')
        if profile=='pilot-ac':raise ValueError(code+' 是交流指示灯，不能接到 24 V 直流输出。')
        specified.setdefault(profile,[]).append(key)
        tail=m['after'] or m['units']
        number=m['before'] or tail
        if (m['before'] and tail) or (number and not 1<=int(number)<=12):
            raise ValueError('请为每种门件填写一个 1–12 的数量。')
        if profile=='pilot':
            if number:
                color=item.get('facts',{}).get('color') or item['name'][0]
                return ','+number+'盏'+color+'灯,'
            return ','
        name='启动按钮' if profile=='button-no' else '停止按钮'
        return ','+(number+'个' if number else '')+name+','
    pattern=(r'(?:(?<![\d.])(?P<before>\d+)\s*(?:个|只|盏|颗)\s*(?=XB5))?'
             r'(?P<code>'+PART_CODE.pattern+r')'
             r'(?:(?<=\d)\s*(?:[×X*]\s*(?P<after>\d+)|(?P<units>\d+)\s*(?:盏|只|个|颗)'
             r'(?!\s*(?:输入|输出|开关|传感器|DI|DO|XB5|[红绿黑蓝白黄橙]))))?')
    text=re.sub(pattern,label,text)
    # 订货号末尾的数字与后续点数之间保留分隔，兼容 6ES7 214-...。
    text=re.sub(r'6ES7\s+(?=\d)','6ES7',text)
    text=re.sub(r'((?:6ES7[A-Z0-9-]+|S7-?1200|A[FK]X\d+|RS-?485|D1608[ES]|N?DR-\d+-\d+))\s+',r'\1,',text)
    text=re.sub(r'(DI|DO)\s+(?=PNP|SSR)',r'\1:',text)
    text=re.sub(r'(DI|DO)\s+(?=[A-Z])',r'\1,',text)
    text=re.sub(r'(?<=\d)\s+(?=\d)',',',text)
    text=re.sub(r'\s+','',text)
    text=re.sub(r'(?<=\d)伏(?:特)?','V',text)
    negative=_NEGATIVE
    text=re.sub(negative+r'(?:启停|启动停止)(?:按钮|按键)?','',text)
    if re.search(negative+r'(?:OPTA|ARDUINO|西门子|S7|6ES7|(?:CPU)?12\d\dC|AFX|AKX|PMC|PORTENTA|PLC|启停|启动|停止|按钮|指示灯|继电器|干接点|PNP)',text):
        raise ValueError('无法自动执行指定的排除条件，请直接列出允许使用的主控和门件。')
    if re.search(r'急停|消防|防爆|安全(?:门|回路|继电器|光幕)|三相|3相|3-?PHASE|变频|步进|电机|马达|伺服|NPN|模拟量|(?<![A-Z])A[IO](?![A-Z])|4[-~至]20MA|0[-~至]10V|温控|电磁阀|接触器|气缸|加热|泵|交流输出|电阻炉|脉冲|高速|STO(?![A-Z])|液压|电动机|继电器线圈|编码器|光栅尺',text):
        raise ValueError('所述负载、信号或安全功能超出直流开关量回路。需补充对应驱动、保护或隔离接口及端子资料，不能按普通 24 V 负载接线。')
    if re.search(r'(?:DC|直流)2[23]0V|2[23]0V(?:DC|直流)|(?:AC|交流)24V|24V(?:AC|交流)|2[23]0V(?:AC|交流)?(?:输出|负载|灯)|(?:输出|负载|指示灯)(?:电压)?(?:为|:|=)?(?:AC|交流)?2[23]0V',text):
        raise ValueError('控制回路需 24 V DC，进线仅支持外供 24 V DC 或单相 220/230 V AC。')
    volts={float(v) for v in re.findall(r'(?<![\d.])(\d+(?:\.\d+)?)(?:V(?!CM)|伏)',text)}
    external=re.search(r'(?:外供|外部供电|(?<!V)(?<!AC)进线)(?:为|:)?(?:DC|直流)?24V|24V(?:DC|直流)?(?:进线|外供)',text)
    if not volts<={24,220,230} or {220,230}<=volts or (external and volts & {220,230}):
        raise ValueError('进线或负载电压不匹配，请写明一种进线电压与 24 V 控制回路。')
    supply=next((v for v in (220,230) if v in volts),24)
    if re.search('断路器|空开|2CDS|S20[1-4]-',text):
        qf=table['vcmp-qf']
        if supply==24 or not any(clean(qf[k]) in text for k in ('order','model')):
            raise ValueError('通用配柜仅支持交流进线配用 '+qf['model']+'，请核对指定断路器。')
    counts=_counts(text)
    di,do=counts.get('di',0),counts.get('do',0)
    branches=counts.get('branches',0)
    pnp,output_type=_signals(text,di,do)
    if not di and re.search(r'\d+(?:只|个|路)传感器',text):
        raise ValueError('请明确传感器输入类型和数量，例如 4 路 PNP 传感器。')
    if 'branches' in counts and (not branches or di or do or re.search(r'PLC|OPTA|S7-?1200|12\d\dC|PMC|AFX|AKX|6ES7',text)):
        raise ValueError('请明确纯配电支路数量，配电和主控 I/O 混合需求需要分别列出。')
    pair=counts.get('pair',int('启停' in text or '启动停止' in text))
    start=counts.get('start',pair or int(bool(re.search(_TYPES['start'],text))))
    stop=counts.get('stop',pair or int(bool(re.search(_TYPES['stop'],text))))
    buttons=counts.get('button',0)
    if buttons and (start or stop) and buttons!=start+stop:raise ValueError('按钮总数与启停数量不一致。')
    if not (start or stop):start=buttons
    if re.search('三色灯柱|三色一体|蜂鸣|黄色?(?:指示)?灯|旋钮|触摸屏|HMI',text):
        raise ValueError('该门件缺少已核对的型号、孔位或接点。橙色灯与黄色灯需分别指定。')
    widgets={}
    for profile,n in [('button-no',start),('button-nc',stop)]:
        candidates=specified.get(profile,[])
        function='启动|常开' if profile=='button-no' else '停止|常闭'
        plain='绿黑蓝白黄橙' if profile=='button-no' else '红'
        colors=set(re.findall(r'([红绿黑蓝白黄橙])色?(?:'+function+r')(?:按钮|按键)',text))
        colors.update(re.findall(r'(['+plain+r'])色?(?:按钮|按键)',text))
        if len(colors)>1:raise ValueError('同一触点类型只支持一种按钮颜色，请分别指定常开和常闭按钮。')
        def matches(k):
            return not colors or (table[k].get('facts',{}).get('color') or table[k]['name'][0]) in colors
        if candidates and (not n or len(set(candidates))!=1 or not matches(candidates[0])):
            raise ValueError('指定的按钮型号与颜色、数量或常开常闭功能不一致。')
        if n:
            default='xb5aa31' if profile=='button-no' else 'xb5aa42'
            choices=[k for k,d in table.items() if d.get('profile')==profile and matches(k)]
            key=(candidates or [k for k in choices if stock.get(k)] or
                 ([default] if matches(default) else choices))
            if not key:raise ValueError('未找到对应颜色和功能的按钮，请核对完整订货号。')
            widgets[profile]=key[0]
    lamps=[]
    for color,k in LAMPS.items():
        count=counts.get(k,int(bool(re.search(_TYPES[k],text))))
        if not count:continue
        if count>12:raise ValueError('本次门件超过 12 只，需调整门板分区。')
        match=next((key for key,d in table.items() if d.get('profile')=='pilot' and
                    d['facts']['color']==color), k)
        if match not in table:raise ValueError(f'{color}色指示灯尚未入库，请联网查原厂资料。')
        lamps.extend([match]*count)
    total=counts.get('lights',3 if '三色' in text else 0)
    requested=specified.get('pilot',[])
    if requested and lamps and any(k not in lamps for k in requested):
        raise ValueError('指定灯的型号与需求颜色不一致。')
    if total>12:raise ValueError('门上最多预排 12 只操作件。')
    if not lamps and requested:
        lamps=requested*(total or 1) if len(requested)==1 else requested
    if not lamps and total:
        if '三色' not in text:
            for key in stock:
                if table.get(key,{}).get('profile')=='pilot':
                    lamps.extend([key]*min(total-len(lamps),int(stock[key])))
        lamps.extend(LAMPS[c] for c in ('绿红白'*4)[:total-len(lamps)])
    if total and len(lamps)!=total:raise ValueError('指示灯总数与颜色数量不一致，请按颜色列数量。')
    if branches and (start or stop or lamps):raise ValueError('纯配电支路不包含启停按钮和主控指示灯。')
    if not di+do+start+stop+len(lamps)+branches:raise ValueError('需要点数或门件数量，例如 6 路输入、4 路输出、启停按钮、2 盏指示灯。')
    if start+stop+len(lamps)>12:raise ValueError('门上最多预排 12 只操作件，更多需要分区设计。')
    if max(di,do)>64 or di+do>80:raise ValueError('单盘外接点数超出当前布线范围，需分柜或远程 I/O。')
    recognized=set()
    def current(key):
        values=set()
        for m in re.finditer(r'(?:'+key+r')(?:负载|电流|功耗)?(?:为|:|=)?(\d+(?:\.\d+)?)(MA|A|毫安|安)',text):
            recognized.add(m.end())
            values.add(float(m[1])*(1000 if m[2] in ('A','安') else 1))
        if not values:return None
        if len(values)>1:raise ValueError('同类回路有多个电流值，请明确每路负载电流。')
        value=values.pop()
        if not 0<value<=5000:raise ValueError('每路负载电流需大于零且在支持的控制负载范围内。')
        return value
    ma=current('每路输出|每路DO|单路输出|每个输出|输出每路|每路|单路|输出负载|DO负载|输出电流|DO电流')
    sensor=current('每只传感器|每路输入|传感器|每路DI')
    if any(m.end() not in recognized for m in re.finditer(r'\d(?:MA|A|毫安|安)(?![A-Z0-9])',text)):
        raise ValueError('电流用途不明确，请写“每路输出 80 mA”或“每只传感器 10 mA”。')
    dim=re.search(r'(?:安装板|背板|底板|面板|柜内净尺寸)(?:尺寸)?[:=]?(\d{2,4})[X×*](\d{2,4})',text)
    width,height=(int(dim[1]),int(dim[2])) if dim else (0,0)
    if dim and not (250<=width<=1600 and 250<=height<=2000):raise ValueError('安装板净尺寸须在宽 250–1600、高 250–2000 mm 的范围内。')
    # 只在同节距、同贯通关系的端子之间复用。PE 始终用专用接地端子。
    for key in (*terminals,*stock):
        item=table.get(key,{})
        if item.get('profile')!='feed-through' and key!='vcmp-ut':continue
        group={'红':'XP','蓝':'XM'}.get(item.get('facts',{}).get('color'),'signal')
        if key in terminals and group in widgets and widgets[group]!=key:
            raise ValueError('同一用途指定了不同端子型号，请明确每组端子的用途。')
        widgets.setdefault(group,key)
    return Need(di,do,start,stop,lamps,supply,output_type=='dry',pnp,ma or 50,ma is not None,sensor or 20,width,height,text,branches,output_type,widgets)


def supply_options():
    options={'mean-dr':(24,.63),'vcmp-ndr':(24,5)}
    for key,d in catalog().items():
        if d.get('profile')=='dc-supply':
            options[key]=(d['facts']['output_v'],d['facts']['current_a'])
    return options


def power_notes(spec,budget):
    notes={}
    for key,(volts,limit) in supply_options().items():
        if volts!=24:notes[key]=('不适用',f'额定 {volts:g} V，控制回路需要 24 V')
        elif spec.supply==24:notes[key]=('未选用','本柜采用外部受保护的 24 V 直流进线')
        elif budget>limit:notes[key]=('不适用',f'{limit:g} A 小于含预留需求 {budget:g} A')
        else:notes[key]=('兼容备选',f'额定 {limit:g} A，含预留需求 {budget:g} A')
    return notes


def power_supply(spec,stock,budget):
    """指定完整型号优先，然后采用容量足够的库存电源。"""
    codes=set(re.findall(r'(?:[NEMH]?DR-\d|6EP1)[A-Z0-9_.-]*',spec.text))
    table=catalog()
    options=supply_options()
    by_code={table[k]['order']:k for k in options}
    if codes-set(by_code):raise ValueError('指定电源尚未建立可用的端子映射，请核对完整订货号。')
    if len(codes)>1:raise ValueError('同时指定了两种电源，请明确所需电源型号。')
    if budget>5:raise ValueError(f'含 20% 预留需 {budget:g} A，超过 5 A 配电回路，须分支或另选电源。')
    if spec.supply==24:
        if codes:raise ValueError('指定交流输入电源时，请写明 220 V 或 230 V 交流进线。')
        return None
    notes=power_notes(spec,budget)
    if codes:
        code=codes.pop()
        key=by_code[code]
        if notes[key][0]=='不适用':raise ValueError(code+' '+notes[key][1])
        return key
    owned=[(amps,k) for k,(volts,amps) in options.items() if stock.get(k) and volts==24 and amps>=budget]
    return min(owned)[1] if owned else 'vcmp-ndr'


def select(spec,stock,excluded=()):
    """按接口、电流、持有量和扩展数排序。先处理灯的最小负载，再分配外接输出。"""
    t=spec.text
    table=catalog()
    limits=dict(LIMITS)
    for key,item in table.items():
        ratings=s7_limits(item)
        if ratings:limits[key]=ratings
    cpus=(*CPU,*(k for k in limits if k not in CPU))
    def requested(k):
        return any(s and clean(s).replace(' ','') in t for s in [table[k]['order'],table[k]['model']])
    explicit=[k for k in cpus if requested(k)]
    series=set(re.findall(r'12\d\dC',t))
    if len(series)>1:raise ValueError('同时指定了多台主控，请明确本柜的主控制器。')
    if series and not any(series.intersection(clean(table[k]['model']).split()) for k in cpus):
        raise ValueError(next(iter(series))+' 尚未入库或未核实接线接口，请核对完整订货号。')
    if len(explicit)>1:raise ValueError('同时指定了多台主控，请明确本柜的主控制器。')
    opta='OPTA' in t or any(requested(k) for k in EXT) or 'D1608' in t
    siemens=bool(series or re.search('西门子|SIEMENS|S7-?1200',t))
    pmc='PORTENTA' in t or 'PMC' in t
    if re.search('LOGO!?|S7-?(?:1500|200|300|400|1200,?G2)|三菱|松下|台达|欧姆龙PLC|汇川|信捷|FX[1-5][A-Z]|AC/DC/|DC/DC/(?:RLY|RELAY|继电器)|A0602|PIPLC|ESP32|KC868',t):
        raise ValueError('指定主控未建立可用的端子映射，请在硬件栏查证完整订货号。')
    orders={table[k]['order'] for k in (*cpus,*EXT)}
    orders.update(table[k]['model'].split()[-1].upper() for k in EXT)
    for code in re.findall(r'(?:6ES7|AFX|AKX|D1608)[A-Z0-9-]*',t):
        if code not in orders:
            raise ValueError(f'指定订货号 {code} 与已建模的控制器不一致，需补齐该型号的端子图。')
    transistor=spec.output_type=='source'
    ssr=spec.output_type=='ssr'
    choices=[];notes={}
    mode='dry' if spec.contact else 'ssr' if ssr else 'out'
    lights=[table[k].get('facts',{}).get('current_ma',18) for k in spec.lamps]
    demands=[('lamp',ma) for ma in lights]+[(mode,spec.milliamps)]*spec.do
    loads=spec.inputs*.005+sum(lights)/1000
    if not spec.contact:loads+=spec.do*spec.milliamps/1000
    if spec.pnp:loads+=spec.di*spec.sensor_ma/1000
    def budget_for(key,n):
        return ceil((limits[key][2]+n*3/24+loads)*1.2*100)/100
    def evaluate(key):
        if key in excluded:return '安装空间不足'
        if ((explicit and key not in explicit) or (opta and key not in OPTA) or
                (siemens and key in (*OPTA,'vcm-pmc')) or (pmc and key!='vcm-pmc') or
                (series and not series.intersection(clean(table[key]['model']).split()))):
            return '不符合指定主控系列或订货号'
        if ('WIFI' in t or 'WI-FI' in t) and key not in ('opta-02','vcm-pmc'):return '没有要求的 Wi-Fi 接口'
        if 'RS485' in t.replace('-','') and key not in ('opta-01','opta-02','vcm-pmc'):return '未建模对应 RS485 接口'
        inputs,outputs,_=limits[key]
        if key not in OPTA and (inputs<spec.inputs or outputs<spec.outputs):return f'容量 {inputs} DI / {outputs} DO 不足'
        if spec.contact and key not in OPTA:return '晶体管输出无法提供无源干接点'
        if ssr and key not in OPTA:return '未提供所需固态继电器输出'
        if transistor and key in OPTA:return '继电器输出不满足指定晶体管类型'
        if key not in OPTA and spec.do and spec.milliamps>500:return '输出超过本方案每路 0.5 A 上限'
        if spec.do and not spec.contact and spec.milliamps>500:return '超过柜内直驱设计上限 0.5 A，须加隔离或功率级'
        for n in range(6 if key in OPTA else 1):
            if inputs+n*16<spec.inputs or outputs+n*8<spec.outputs:continue
            budget=budget_for(key,n)
            try:power_supply(spec,stock,budget)
            except ValueError as error:return str(error)
            for solid in range(n+1):
                ext=['opta-variants']*solid+['opta-dig']*(n-solid)
                if key in OPTA and any((requested(k) or table[k]['model'].split()[-1].upper() in t) and k not in ext for k in EXT):continue
                channels=[(0,i,'emr' if key in OPTA else 'source') for i in range(1,outputs+1)]
                for j,k in enumerate(ext,1):channels.extend((j,i,'ssr' if k=='opta-variants' else 'exp') for i in range(1,9))
                # 干接点必须分配机械触点。有固态通道时优先给灯，避免占用主机机械输出。
                if spec.contact:channels.sort(key=lambda c:c[2]!='ssr')
                selected=[]
                for kind,amps in demands:
                    def usable(c):
                        if kind=='dry':
                            if c[2] not in ('emr','exp'):return False
                            if not spec.load_known:return True
                        if kind=='ssr' and c[2]!='ssr':return False
                        return amps>={'source':0,'emr':12.5,'exp':21,'ssr':1}[c[2]]
                    chan=next((c for c in channels if usable(c)),None)
                    if not chan:break
                    channels.remove(chan);selected.append(chan)
                if len(selected)!=len(demands):continue
                misses=int(not stock.get(key))+sum(max(0,ext.count(k)-stock.get(k,0)) for k in EXT)
                # 持有主机优先，再减少采购和扩展数量。避免无用途的扩展。
                choices.append(((not stock.get(key),misses,n,-solid,cpus.index(key)),key,ext,selected))
            if any(c[1]==key for c in choices):return ''
        return '点数或最低负载不符，无法分配合适通道'
    for k in cpus:
        why=evaluate(k)
        notes[k]=('不适用',why) if why else ('兼容备选','满足通道要求，已优先选用库存或扩展更少的组合')
    if not choices:
        why='、'.join(dict.fromkeys(v[1] for v in notes.values() if '指定主控' not in v[1]))
        raise ValueError('没有符合条件的主控组合。'+(why or '请检查指定型号、接口与通道要求。'))
    _,cpu,ext,channels=min(choices)
    for k in EXT:
        notes[k]=('未选用','只可用于 Opta 扩展，核对继电器类型及最低切换负载')
    budget=budget_for(cpu,len(ext))
    notes.update(power_notes(spec,budget))
    supply=power_supply(spec,stock,budget)
    return cpu,ext,channels,supply,budget,notes
