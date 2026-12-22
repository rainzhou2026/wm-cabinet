"""从入库时核实的原厂证据生成端接规则。工程实例和上传字段不能提供核对依据。"""
from copy import deepcopy
from datetime import date
from math import isfinite, isclose, pi
import re
from urllib.parse import urldefrag

if __package__:
    from . import appearance, manual_lookup, oem_data
else:
    import appearance, manual_lookup, oem_data


def _geometry(item):
    w,h,_=item['size']
    pins={}
    for y,labels,xs in item['rows']:
        for label,x in zip(labels,xs,strict=True):
            no,role=label.split('/',1)
            if not no or not role or no in pins:raise ValueError('原厂端号重复或定义缺失')
            pins[no]=[round(w*x,3),round(h*y,3),role]
    return dict(brand=item['brand'],model=item['model'],kind=item['kind'],mount=item['mount'],
                face=item.get('face','panel'),holes=item.get('holes',[]),source=item['doc'],pins=pins)


def _positive(n):
    return type(n) in (int,float) and isfinite(n) and n>0


def _terms(rule,pins):
    """每个实物端子恰好对应一种端接工艺，防止缺项或重叠通配符。"""
    covered=set()
    for term in rule['terms']:
        if not term['method'].strip():raise ValueError('端接工艺缺失')
        if len({'range','recommend','awg','factory'}.intersection(term))!=1:
            raise ValueError('应为每种端接方式提供一组线规或预制线定义')
        selected=set()
        for pattern in term.get('match','*').split():
            found={no for no in pins if no==pattern or pattern.endswith('*') and no.startswith(pattern[:-1])}
            if not found or found & (covered|selected):raise ValueError('端接规则有未知或重复端号 · '+pattern)
            selected.update(found)
        if not selected:raise ValueError('端接规则未指定接点')
        covered.update(selected)
        if 'range' in term:
            low,high=term['range']
            if not (_positive(low) and _positive(high) and low<=high):raise ValueError('端接截面范围无效')
        elif 'recommend' in term:
            if not _positive(term['recommend']):raise ValueError('手册推荐线规无效')
        elif 'awg' in term:
            if not term['awg'] or not all(k.isdigit() and _positive(v) for k,v in term['awg'].items()):
                raise ValueError('手册 AWG 线规无效')
        elif term.get('factory') not in ('motor','encoder'):
            raise ValueError('缺少原厂线规或预制线定义')
    if not covered or covered!=set(pins):raise ValueError('手册未覆盖全部接点的端接方式')


def _numbers(text):
    return {float(s) for s in re.findall(r'\d+(?:\.\d+)?',text.replace(',','.'))}


_AREA=r'(?:mm\s*(?:²|\^?2)|平方毫米)'
_VALUE=r'(\d+(?:[.,]\d+)?)'
_RANGE=re.compile(_VALUE+rf'\s*{_AREA}?\s*(?:\.\.\.|…|[-–—~]|to|至)\s*(?:\d+\s*[x×]\s*)?'+_VALUE+rf'\s*{_AREA}',re.I)


def _wire_ranges(fields):
    """线规的上下限必须来自同一组数据，不能拼接带端头与裸铜线的数值。"""
    for text in fields:
        # 安装图有时把单位单列在表头。
        if 'mm²' in fields and re.fullmatch(r'\d[\d.,…]+',text):text+=' mm²'
        for pair in _RANGE.findall(text):
            yield sorted(float(s.replace(',','.')) for s in pair)
        if 'AWG' in text.upper() and not re.search(_AREA,text,re.I):
            # 仅标注 AWG 时换算为公称铜截面，去掉 CN1、DB44 等接插件代号。
            sizes=_numbers(re.sub(r'[A-Z]+\d+',' ',text.upper().replace('AWG','')))
            if len(sizes)==2 and all(n.is_integer() and 0<=n<=40 for n in sizes):
                yield sorted(pi/4*(0.127*92**((36-n)/39))**2 for n in sizes)


def _validate(item,model,rule,proof):
    code=item['order']
    if (rule['orders']!=[code] or rule['size']!=item['size'] or rule['count']!=len(model['pins'])
            or not rule['reference'].strip()):
        raise ValueError('核对规则的型号、尺寸、端子数或手册引用不符')
    if 'clearance' in rule and (len(rule['clearance']) not in (3,4)
            or not all(_positive(n) or n==0 for n in rule['clearance'])):
        raise ValueError('手册安装净距无效')
    _terms(rule,model['pins'])
    links=set()
    fields=[]
    areas=[]
    for row in proof:
        if not manual_lookup._allowed(row['url']) or not row['match'] or not all(s.strip() for s in row['match']):
            raise ValueError('缺少厂家原文或资料来源')
        links.add(urldefrag(row['url']).url)
        fields.extend(row['match'])
        areas.extend(_wire_ranges(row['match']))
    if not {urldefrag(u).url for u in (item['doc'],rule['link'])}<=links:
        raise ValueError('接线图或端接手册缺少对应的原厂证据')
    if not {oem_data.compact(code),oem_data.compact(item['model'])}.intersection(map(oem_data.compact,fields)):
        raise ValueError('核对依据缺少完整型号')
    # 尺寸图含组合尺寸时，规则须指定对应的原厂图表字段。
    numbers=_numbers(' '.join(fields))
    dimensions=_numbers(' '.join(s for s in fields if re.search(r'mm|size|尺寸|毫米|\d\s*[×x*]',s,re.I)))
    if rule.get('dimensions'):
        if not set(rule['dimensions'])<=set(fields) or len(_numbers(' '.join(rule['dimensions'])))<3:
            raise ValueError('组合尺寸未匹配厂家原文')
    elif not set(item['size'])<=dimensions:
        raise ValueError('原文缺少安装尺寸依据')
    for term in rule['terms']:
        if 'range' in term and not any(all(isclose(a,b,rel_tol=.005) for a,b in zip(pair,term['range'])) for pair in areas):
            raise ValueError('原文缺少端接截面依据')
        if 'recommend' in term and term['recommend'] not in numbers:
            raise ValueError('原文缺少推荐线规依据')
        if 'awg' in term and not all(int(gauge) in numbers for gauge in term['awg']):
            raise ValueError('原文缺少 AWG 线规依据')


def attach(item):
    """仅供已比对原文的采集器使用。冻结几何和规则，重新入库才更新。"""
    model=_geometry(item)
    rule=deepcopy(item['audit'])
    rule.setdefault('orders',[item['order']])
    rule.setdefault('count',len(model['pins']))
    rule.setdefault('size',item['size'])
    rule.setdefault('link',item['doc'])
    _validate(item,model,rule,item['evidence'])
    check=dict(model=model,rule=rule,evidence=item['evidence'],checked=date.today().isoformat(),
               sources={k:item.get(k) for k in ('dimensionUrl','imageUrl','faceUrl','electrical')})
    item['manualCheck']=deepcopy(check)
    return item


def matches(item,check):
    """原图、来源、孔位、端子、尺寸任一变动均使既有核对失效。"""
    try:
        if not check or check['model']!=_geometry(item):return False
        if any(check['sources'][k]!=item.get(k) for k in ('dimensionUrl','imageUrl','faceUrl','electrical')):return False
        _validate(item,check['model'],check['rule'],check['evidence'])
        return True
    except (AttributeError,KeyError,IndexError,TypeError,ValueError,ArithmeticError):
        return False


def evidence(item):
    lib=appearance.active_library.get()
    if lib is None:return None
    check=getattr(lib,'checks',{}).get(item.get('order')) or item.get('manualCheck')
    if not check:return None
    if item.get('localKey'):
        if lib.entries.get(item['localKey']) is not item:return None
    elif not any(current is item for current in appearance.builtins_catalog().values()):
        return None
    if matches(item,check):return check['model'],check['rule']
