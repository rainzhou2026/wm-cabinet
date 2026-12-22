"""硬件标签、型号、库存与厂家资料。只让完整、唯一的标识参与库存抵扣。"""
from collections import defaultdict
import re
import unicodedata

if __package__:
    from .appearance import catalog as parts, scoped_cache
    from . import oem_data
    from .mounting import INDEX
    from .procurement import _key, _stock
else:
    from appearance import catalog as parts, scoped_cache
    import oem_data
    from mounting import INDEX
    from procurement import _key, _stock


@scoped_cache
def catalog():
    return {**parts(),**INDEX}


def clean(s):
    s=unicodedata.normalize('NFKC',s).strip().upper()
    return re.sub(r'\s+',' ',re.sub('[‐‑–—−]','-',s))


@scoped_cache
def aliases():
    names=defaultdict(set)
    for key,d in catalog().items():
        if key=='opta-pmc':continue
        brand=d['brand']
        for label in (d['order'],d['model'],*d.get('aliases',[])):
            if not label:continue
            names[clean(label)].add(key)
            for prefix in {brand,brand.split()[0],re.sub('^[一-龥]+ +','',brand)}:
                names[clean(prefix+' '+label)].add(key)
    return {k:next(iter(v)) for k,v in names.items() if len(v)==1}


def identity(label):
    label=clean(label)
    key=aliases().get(label)
    if not key:
        matches={v for k,v in aliases().items() if k.replace(' ','')==label.replace(' ','')}
        if len(matches)==1:key=matches.pop()
    return key


_PHOENIX=r'(?:菲尼克斯(?: *PHOENIX(?: *CONTACT)?)?|PHOENIX(?: *CONTACT)?)'
_NUMERIC_SKU=re.compile(r'(?:'+_PHOENIX+r' *)?[0-9]{7,}(?:\.[0-9]+)?')


def _lookup_code(label):
    # 目录外型号也可查资料。只移除与型号家族一致的品牌，不把备注带入查询。
    value=clean(label)
    for cn,en,family in [('明纬',r'MEAN ?WELL',r'[A-Z]{2,4}-\d'),
                         ('西门子','SIEMENS',r'6(?:ES|EP|AV|SL|ED)|3R[TV]'),
                         ('施耐德',r'SCHNEIDER(?: ?ELECTRIC)?',r'(?:HARMONY *)?XB|ZB|LC1|A9|GV2|LAD|RXM')]:
        value=re.sub(rf'^(?:{cn}(?: *{en})?|{en}) *(?={family})','',value)
    value=re.sub('^'+_PHOENIX+r' *(?=UT *2[.,]5|[0-9]{7}$)','',value)
    value=re.sub(r'^HARMONY *(?=XB5)','',value)
    value=re.sub(r'^UT *2[.,]5 *([A-Z]) *([A-Z])$',r'UT 2,5 \1\2',value)
    return re.sub(r'^6ES7\s+(?=\d)','6ES7',value)


def inventory(stock,known=()):
    names={k.casefold() for k in aliases()}.union(known)
    # 首查时目录还没有品牌别名。保留“品牌 订货号”整体，另兼容“订货号,数量”。
    for line in stock.splitlines():
        label=re.split('[,，]',line,1)[0]
        if _NUMERIC_SKU.fullmatch(clean(label)) or oem_data.resolve(label):
            names.add(_key(label))
    amounts=defaultdict(float)
    items=[]
    for label,qty in _stock(stock,names):
        code=oem_data.resolve(label) or _lookup_code(label)
        key=identity(label) or identity(code)
        d=catalog().get(key,{})
        code=d.get('order') or d.get('model') or code
        if key and int(qty)!=qty:raise ValueError('器件库存数量须为整数 · '+label)
        if key:amounts[key]+=qty
        items.append(dict(label=label,key=key,code=code,qty=qty))
    return items,amounts


_MODEL_START=r'(?<![A-Z0-9_./-])'
_MODEL_END=r'(?![A-Z0-9_./-])'
_OCR_CODE=re.compile(_MODEL_START+
    r'(?:30[0-9]{5}|UT *2[.,]5 *[A-Z] *[A-Z]|6ES7[0-9A-Z-]{8,21}|'
    r'[A-Z]{2,7}[A-Z0-9]{0,4}-\d[A-Z0-9.-]{2,22}|(?:XB[45]|A9[A-Z]|LC1D|AFX)[A-Z0-9]{3,14})'
    r'(?:[./_-][A-Z0-9]+)*'+_MODEL_END)


def candidates(text):
    """铭牌可有多行，匹配 SKU 时保留后缀，拒绝仅凭品牌和模糊 OCR 自动抵扣。"""
    source=clean(text)
    found={}
    for key,d in catalog().items():
        if key=='opta-pmc':continue
        for s in [d['order'],d['model'],*d.get('aliases',[])]:
            if not s or len(s)<5:continue
            pattern=_MODEL_START+r'\s*'.join(map(re.escape,clean(s).replace(' ','')))+_MODEL_END
            if key=='vcmp-ut' and clean(s).startswith('UT '):pattern+=r'(?! +[A-Z] *[A-Z])'
            if re.search(pattern,source):
                found[key]=dict(code=d['order'] or s,brand=d['brand'],name=d['model'],exact=True)
                break
    # 保留目录外的可辨型号作为待确认候选，不把电压或序列号当作订货号。
    for m in _OCR_CODE.finditer(source):
        code=_lookup_code(m[0])
        if not identity(code):
            found[code]=dict(code=code,brand='',name='待核对型号',exact=False)
    for code in oem_data.mentioned(source):
        d=oem_data.profiles()[code]
        if not identity(code):found[code]=dict(code=code,brand=d['brand'],name=d['model'],exact=False)
    return list(found.values())[:10]


def assess(items,report,notes):
    """已核对端子的匹配与仅查到参数分开。目录外型号绝不自动映射接点。"""
    rows={clean(r['order'] or r['model']):r for r in report['rows'] if r['demand']>0}
    verdicts=[]
    seen=set()
    for item in items:
        k,code=item['key'],item['code']
        if code in seen:continue
        seen.add(code)
        qty=sum(i['qty'] for i in items if i['code']==code)
        row=rows.get(clean(code))
        if row and row['order']:
            state='选用' if row['used'] else '已指定供货'
            why=f"需求 {row['demand']:g}，抵扣 {row['used']:g}，缺 {row['shortage']:g}，余 {row['spare']:g}"
        elif k in notes:
            state,why=notes[k]
        elif k and catalog()[k].get('profile')=='pilot-ac':
            state,why='不适用','交流指示灯不适合 24 V 直流控制输出'
        elif k:
            state='未选用'
            why='本回路不需要此规格' if k in INDEX or catalog()[k]['rows'] else '缺少已核对的物理接点，不能代入当前回路'
        else:
            state,why='待匹配','未建立该订货号的接点和安装尺寸，未抵扣'
        d=catalog().get(k,{})
        verdicts.append(dict(code=code,qty=qty,brand=d.get('brand',''),name=d.get('model',''),status=state,
                             reason=why,doc=d.get('doc','')))
    return verdicts


def manuals(items,project=None,audit=None):
    if __package__:
        from .manual_lookup import supports
        from .selection import DATA
    else:
        from manual_lookup import supports
        from selection import DATA
    results={}
    def append(code,key):
        if code in results:return
        d=catalog().get(key,{})
        basis=d.get('electrical') or d.get('dimensionSource') or '尚无已核对的接点，需按实际后缀核实。'
        if key=='vcmp-ndr':basis='24 V DC，5 A。TB1.1 接 PE，TB2 两个正端与两个负端分别引出。'
        if key=='s7-1200':basis='CPU 1214C DC/DC/DC，14 DI、10 DQ。端子按系统手册 A-68。'
        if key in ('opta-01','opta-02','opta-03'):basis='8 DI、4 路常开机械输出。24 V 时每路最低负载 12.5 mA。'
        if key in ('opta-variants','opta-dig'):basis='16 DI、8 DO，单独供电，AUX 侧接。'+('固态输出最低 1 mA。' if key=='opta-variants' else '机械触点最低 500 mW。')
        if key=='mean-dr':basis='24 V DC，额定 0.63 A。上排 +V / −V，下排 L / N。'
        results[code]=dict(code=code,brand=d.get('brand',''),name=d.get('model',code),
                           doc=DATA.get(key,d.get('manual') or d.get('doc','')),basis=basis,online=supports(code),
                           localKey=d.get('localKey'),collected=d.get('collected'))
    for i in items:append(i['code'],i['key'])
    if project:
        for d in [*project['devices'],*project.get('extras',[])]:
            if d.get('catalogId'):append(d['order'] or d['model'],d['catalogId'])
            elif d.get('order') in INDEX:append(d['order'],d['order'])
    if project and audit:
        # 已按整机订货号匹配资料的型号直接复用。未知后缀和来源变动的条目仍走原厂查询。
        bad={d['order'] for d in project['devices'] if d['id'] not in audit['devices']}
        sources={}
        for ref in audit['models']:
            code=ref['order']
            if code in bad or code not in results:continue
            sources[code]=ref['source']
            results[code].update(reused=True,online=False,doc=ref['source'],basis=ref['detail']+' · '+ref['method'])
        cable_tags={w['cable'] for w in project['wires'] if audit['wires'].get(w['id'],{}).get('factory')}
        for item in project.get('extras',[]):
            code=item['order']
            basis=audit.get('accessories',{}).get(code)
            if item['tag'] in cable_tags:basis='汇川 SV660 系列样本 19120119-CY A01 第 43 页'
            if not basis:continue
            doc=basis if basis.startswith('https://') else sources.get('MS1H1-40B30CB-A331Z','')
            results[code]=dict(code=code,brand=item['brand'],name=item['model'],doc=doc,
                               basis=item['note']+('' if doc==basis else ' · '+basis),online=False,reused=True)
    return list(results.values())


def identify(stock):
    if not isinstance(stock,str) or len(stock)>16000:raise ValueError('库存文本过长')
    items,_=inventory(stock)
    verdicts=assess(items,{'rows':[]},{})
    for v in verdicts:
        v.update(status='待评估',reason='已找到目录资料，填写需求后核对适用性' if v['doc'] else '需核对型号、安装尺寸和端子图')
    return dict(manuals=manuals(items),verdicts=verdicts)


def lookup_with_context(model,context):
    if __package__:
        from .manual_lookup import lookup
    else:
        from manual_lookup import lookup
    result=lookup(model)
    if not result['verified'] or not isinstance(context,dict) or not context:return result
    facts=result.get('facts',{})
    if 'output_v' in facts and 'current_a' in facts:
        if context.get('supply')==24:return dict(result,fit='无需交流电源',reason='本方案由外部提供受保护的 24 V DC。')
        if facts['output_v']!=24:return dict(result,fit='电压不符',reason='本柜要求 24 V DC。')
        if facts['current_a']<context.get('budget',0):
            return dict(result,fit='电流不足',reason=f"预选至少需要 {context['budget']:g} A。")
        return dict(result,fit='输出额定值满足',reason='另核输入范围、安装空间、温升和接点。')
    if 'di' in facts:
        if not context.get('cpu'):return result
        short=facts['di']<context.get('di',0) or facts['do']<context.get('do',0)
        return dict(result,fit='本体点数不足' if short else '本体点数满足',
                    reason='还需核对输出类型、工作电压、负载和实际针脚。')
    return result
