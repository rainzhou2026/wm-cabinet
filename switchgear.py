"""高低压成套柜方案。仅生成方案和询价依据，不作电气选型判定。"""
import json
import os
import re
from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from uuid import uuid4

FAMILIES = {
    'GGD': '低压固定柜', 'GCK': '低压抽屉柜', 'GCS': '低压抽屉柜', 'MNS': '低压抽屉柜',
    'KYN28A-12': '高压中置柜', 'RMU': '高压环网柜',
}
HIGH = ('KYN28A-12', 'RMU')
ROLES = {'in': '进线柜', 'out': '出线柜', 'meter': '计量柜', 'tie': '母联柜',
         'cap': '电容补偿柜', 'pt': '电压互感器柜', 'ring': '环网单元', 'spare': '预留柜'}
# 数量按方案中的功能单元统计，最终元件型号和每组内明细由设计人员填写、复核。
PARTS = {
    'body': '柜体', 'switch': '主开关', 'ct': '电流互感器组', 'vt': '电压互感器组',
    'meter': '计量单元', 'relay': '保护装置', 'cap': '无功补偿单元', 'controller': '补偿控制器',
    'bar': '水平母排', 'transformer': '变压器',
}
SCHEMES = {'single': '单段母线', 'split': '双进线分段母联', 'box': '箱式变电站'}
MISSING = '待确认'
LIMIT = 32


def roles(family):
    if family == 'RMU':
        return ['ring', 'in', 'out', 'meter', 'pt', 'spare']
    return ['in', 'out', 'meter', 'tie', 'pt' if family in HIGH else 'cap', 'spare']


def equipment(family, role):
    items = {
        'in': ['switch', 'ct'], 'out': ['switch', 'ct'], 'tie': ['switch'],
        'meter': ['ct', 'meter'], 'cap': ['switch', 'controller', 'cap'],
        'pt': ['vt'], 'ring': ['switch'], 'spare': [],
    }[role]
    if family in HIGH and role in ('in', 'out', 'tie') and family != 'RMU':
        items = items + ['relay']
    if family in HIGH and role == 'meter':
        items = items + ['vt']
    return ['body', *items]


def cabinet(tag, role, name=''):
    return dict(tag=tag, role=role, name=name, qty=1, current=None, width=None,
                height=None, depth=None, specs={}, prices={}, note='')


def cabinet_family(row, c):
    # 旧版工程只有柜列系列，读取时沿用它，不改写原文件。
    return c.get('family', row['family'])


def make_row(family, split, feeders, voltage, box=False):
    high = family in HIGH
    seq = [('ring' if family == 'RMU' else 'in', '电源 1')]
    if family == 'RMU' and not box:
        seq.append(('ring', '环出'))
    if not box or not high:
        seq.append(('meter', '计量'))
    if not high:
        seq.append(('cap', '无功补偿'))
    if box and high:
        seq.append(('out', '至 T1'))
    else:
        if box:
            seq[0] = ('in', '来自 T1')
        for n in range(1, feeders+1):
            if split and n == (feeders+1)//2 + 1:
                seq.append(('tie', '母线分段'))
            seq.append(('out', f'馈线 {n:02d}'))
        if split:
            seq.append(('in', '电源 2'))
    prefix = 'AH' if high else 'AA'
    return dict(family=family, voltage=voltage, material='铜', count=None, thickness=None,
                barWidth=None, prices={}, cabinets=[dict(cabinet(f'{prefix}{i:02d}', *entry), family=family)
                                                   for i, entry in enumerate(seq, 1)])


def new_project(options):
    family = options.get('family', 'GGD')
    layout = options.get('layout', 'single')
    feeders = options.get('feeders', 3)
    if family not in FAMILIES or layout not in SCHEMES:
        raise ValueError('请选择柜型和方案')
    if type(feeders) is not int or not 1 <= feeders <= 12:
        raise ValueError('出线柜数量须为 1 至 12 的整数')
    if layout == 'split' and (feeders < 2 or family == 'RMU'):
        raise ValueError('分段母联需至少两台出线柜，环网方案请选单段')
    low_v = options.get('lv', 400)
    high_v = options.get('hv', 10000)
    box = layout == 'box'
    if box:
        lv = options.get('lowFamily', 'GGD')
        if family not in HIGH or lv not in FAMILIES or lv in HIGH:
            raise ValueError('箱变需要分别指定高压和低压柜型')
        rows = [make_row(family, False, 1, high_v, True), make_row(lv, False, feeders, low_v, True)]
    else:
        rows = [make_row(family, layout == 'split', feeders, high_v if family in HIGH else low_v)]
    title = '箱式变电站' if box else family+' · '+SCHEMES[layout]
    return dict(version=1, id=uuid4().hex, title=options.get('title') or title,
                code=options.get('code') or ('BOX-01' if box else 'HV-01' if family in HIGH else 'LV-01'),
                rows=rows, transformer=dict(specs={}, prices={}, kva=None) if box else None)


def _text(value, label, length=60, required=False):
    if (not isinstance(value, str) or len(value) > length or (required and not value.strip())
            or re.search(r'[\x00-\x1f]', value)):
        raise ValueError(f'请检查{label}（最长 {length} 字符）')


def _number(value, label, maximum, digits=0, optional=True, zero=False):
    if optional and value is None:
        return
    if (type(value) not in (int, float) or not 0 <= value <= maximum or
            (not zero and not value) or (not digits and type(value) is not int)
            or Decimal(str(value)).as_tuple().exponent < -digits):
        raise ValueError(f'{label}超出范围或小数位过多，最大 {maximum}，保留 {digits} 位小数')


def _item_fields(obj, allowed, specs=True):
    prices = obj['prices']
    if not isinstance(prices, dict) or not set(prices).issubset(allowed):
        raise ValueError('单价项目与柜型不符')
    for price in prices.values():
        _number(price, '单价', 999999999, 2, zero=True)
    if specs:
        values = obj['specs']
        if not isinstance(values, dict) or not set(values).issubset(allowed):
            raise ValueError('选型项目与柜型不符')
        for value in values.values():
            _text(value, '型号或规格', 80)


def validate(p):
    if (not isinstance(p, dict) or p.get('version') != 1 or
            not re.fullmatch('[a-f0-9]{32}', p.get('id', ''))):
        raise ValueError('请选择成套配电柜工程 JSON')
    _text(p['title'], '工程名称', required=True)
    _text(p['code'], '工程编号', 30, True)
    rows = p['rows']
    box = p['transformer'] is not None
    if not isinstance(rows, list) or len(rows) != (2 if box else 1):
        raise ValueError('柜列数与方案不符')
    if box:
        _number(p['transformer']['kva'], '变压器容量', 100000, 2)
        _item_fields(p['transformer'], ['transformer'])
    for i, row in enumerate(rows):
        family = row['family']
        high = family in HIGH
        if family not in FAMILIES or (box and high != (i == 0)):
            raise ValueError('请检查高低压柜型')
        if row['voltage'] not in ([6000, 10000] if high else [380, 400]):
            raise ValueError('系统电压与柜列不匹配')
        if row['material'] not in ('铜', '铝'):
            raise ValueError('母排材质无效')
        _number(row['count'], '母排总根数', 100)
        _number(row['barWidth'], '排宽', 1000, 2)
        _number(row['thickness'], '排厚', 100, 2)
        _item_fields(row, ['bar'], False)
        if not isinstance(row['cabinets'], list) or not 1 <= len(row['cabinets']) <= LIMIT:
            raise ValueError(f'每列须保留 1 至 {LIMIT} 面柜')
        for c in row['cabinets']:
            _text(c['tag'], '柜号', 16, True)
            _text(c['name'], '回路名称', 40)
            _text(c['note'], '核对备注', 200)
            series = cabinet_family(row, c)
            if not isinstance(series, str) or series not in FAMILIES or (series in HIGH) != high:
                raise ValueError(f"{c['tag']} 柜体系列与柜列电压等级不符")
            if c['role'] not in roles(series):
                raise ValueError('柜体功能与系列不符')
            _number(c['qty'], '同型出线回路数', 32 if c['role']=='out' else 1, optional=False)
            for key in ('width', 'depth', 'height'):
                _number(c[key], '柜体尺寸', 10000, 1)
            _number(c['current'], '回路额定电流', 100000, 2)
            keys=equipment(series,c['role'])
            _item_fields(c,keys)
            if 'feeds' in c:
                feeds=c['feeds']
                if c['role']!='out' or not isinstance(feeds,list) or len(feeds)!=c['qty']:
                    raise ValueError('逐路选型须与出线回路数量一致')
                for feed in feeds:
                    _text(feed['name'],'出线回路名称',40,True)
                    _number(feed['current'],'回路电流',100000,2)
                    _item_fields(feed,keys[1:])
            extras=c.get('extras',[])
            if not isinstance(extras,list) or len(extras)>100:
                raise ValueError('每面柜最多可补充 100 项器件')
            for part in extras:
                _text(part['name'],'补充器件名称',80,True)
                _text(part['model'],'补充器件型号',165)
                _text(part['brand'],'补充器件品牌',165)
                _text(part['order'],'补充器件订货号',165)
                _text(part['unit'],'计量单位',8,True)
                _number(part['qty'],'器件数量',100000,optional=False)
                _number(part['price'],'器件单价',999999999,2,zero=True)


def analyze(p):
    validate(p)
    items, issues, summary = [], [], []
    seen = set()
    subtotal = Decimal(0)
    def issue(text, row=None, cabinet=None, conflict=False):
        issues.append(dict(text=text, row=row, cabinet=cabinet, conflict=conflict))

    def add(owner, part, qty, unit, location, ri=None, ci=None, detail='',feed=None,extra=None):
        nonlocal subtotal
        price = owner['prices'].get(part) if extra is None else owner['price']
        spec = owner.get('specs', {}).get(part, '').strip() if extra is None else owner['model']
        amount = None
        if price is not None and qty is not None:
            amount = (Decimal(str(price))*Decimal(str(qty))).quantize(Decimal('.01'),rounding=ROUND_HALF_UP)
            subtotal += amount
        items.append(dict(part=part, name=PARTS[part] if extra is None else owner['name'],
                          spec=spec, detail=detail, qty=qty, unit=unit,feed=feed,extra=extra,
                          price=price, amount=str(amount) if amount is not None else None,
                          location=location, row=ri, cabinet=ci))

    for i, row in enumerate(p['rows']):
        cs, family = row['cabinets'], row['family']
        label = '高压侧' if family in HIGH else '低压侧'
        width = round(sum(c['width'] for c in cs), 1) if all(c['width'] for c in cs) else None
        length = round(width*row['count']/1000, 4) if width and row['count'] else None
        bw, bt = row['barWidth'], row['thickness']
        area = round(bw*bt, 4) if bw and bt else None
        bar = row['material'] + (f' {bw} × {bt} mm' if area else ' · 截面待确认')
        families = list(dict.fromkeys(cabinet_family(row, c) for c in cs))
        summary.append(dict(label=label, families=families, width=width, length=length, area=area, bar=bar,
                            feeders=sum(c['qty'] for c in cs if c['role']=='out')))
        if len(families) > 1:
            issue('混合柜列（'+'、'.join(families)+'），请复核并柜尺寸、母排高度与接口、过渡连接及联锁', i)
        if not width:
            issue('补充每面柜的宽度后才能统计柜列净宽和水平母排长度', i)
        if not length or not area:
            issue('核实水平母排规格、贯通根数和各段的实际路径', i)
        start, sources = 0, 0
        for j, c in enumerate(cs):
            tag, role = c['tag'].strip(), c['role']
            series = cabinet_family(row, c)
            if tag.upper() in seen:
                issue(f'{tag} 柜号重复，请为每面柜指定唯一柜号', i,j,True)
            seen.add(tag.upper())
            if role in ('in','ring'):
                sources += 1
            if role == 'tie' or j == len(cs)-1:
                if role == 'tie' and (start == j or j == len(cs)-1):
                    issue('母联两侧均需有柜位',i,j,True)
                if not sources:
                    issue('本段未标明进线或环网电源，请核实电源路径',i,start,True)
                if sources > 1 and any(cabinet_family(row, u) != 'RMU' for u in cs[start:j+1]):
                    issue('同段多路进线，需复核并列条件和闭锁方案',i,start)
                sources, start = 0, j+1
            parts = equipment(series,role)
            feeds=c.get('feeds')
            pending = [PARTS[k] for k in parts if not feeds and k!='body' and not c['specs'].get(k,'').strip()]
            if not feeds and not c['current'] and role not in ('spare','pt'):
                pending.append('回路额定电流')
            if not all(c[k] for k in ('width','height','depth')):
                pending.append('外形尺寸')
            if pending:
                issue('待确认 · '+'、'.join(pending),i,j)
            for k in (['body'] if feeds else parts):
                unit = '面' if k=='body' else '组' if k in ('ct','vt') else '套' if k in ('cap','meter') else '台'
                detail = series+' '+ROLES[role] if k=='body' else (f"{c['current']} A / 回路" if c['current'] else '')
                add(c, k, 1 if k=='body' else c['qty'], unit,tag,i,j,detail)
            for n,feed in enumerate(feeds or []):
                location=f'{tag} / {n+1:02d}'
                detail=feed['name']+' · '+(f"{feed['current']} A" if feed['current'] else '电流待确认')
                needs=[PARTS[k] for k in parts[1:] if not feed['specs'].get(k,'').strip()]
                if not feed['current']:needs.append('回路电流')
                if needs:issue(f"第 {n+1} 路 {feed['name']} 待确认 · "+'、'.join(needs),i,j)
                for k in parts[1:]:
                    add(feed,k,1,'组' if k=='ct' else '台',location,i,j,detail,feed=n)
            for n,extra in enumerate(c.get('extras',[])):
                detail=' · '.join(s for s in (extra['brand'],extra['order']) if s)
                add(extra,'extra',extra['qty'],extra['unit'],tag,i,j,detail,extra=n)
                if not extra['model'] and not extra['order']:
                    issue(extra['name']+' 型号或订货号待确认',i,j)
        add(row,'bar',length,'m',label,i,detail=bar)
        if any(c['role']=='tie' for c in cs):
            issue('分段母联需核对进线与母联的操作条件、联锁和断开点，母排仅按通长估算',i)
        issue('需核对短路条件、开断能力、保护配合、接地、温升、绝缘及联锁',i)
    t = p['transformer']
    if t:
        add(t,'transformer',1,'台','T1',detail=f"{t['kva']} kVA" if t['kva'] else '容量待确认')
        for i, role in enumerate(('out','in')):
            if sum(c['qty'] for c in p['rows'][i]['cabinets'] if c['role']==role) != 1:
                issue('箱变示例要求单台 T1 对应一路高压出线、一路低压进线，请检查接口',i,conflict=True)
        issue('核对 T1 两侧的电压、容量、接线组别、阻抗及箱体分区，箱体及配套费用另计')
    missing = sum(it['amount'] is None for it in items)
    return dict(items=items, issues=issues, summary=summary, subtotal=str(subtotal), missing=missing,
                conflicts=sum(i['conflict'] for i in issues))


def handle(home, action, b):
    folder = home/'switchgear'
    if action == 'library':
        return dict(families=FAMILIES, high=HIGH, roles=ROLES, parts=PARTS, layouts=SCHEMES, limit=LIMIT,
                    allowed={f:roles(f) for f in FAMILIES}, blank=cabinet('', 'out'))
    if action == 'new':
        p = new_project(b)
        return dict(p=p, analysis=analyze(p))
    if action == 'list':
        records=[]
        for path in sorted(folder.glob('*.json'), key=lambda f:f.stat().st_mtime_ns,reverse=True):
            try:
                p=json.loads(path.read_text(encoding='utf-8'))
                validate(p)
                if p['id']==path.stem:
                    records.append(dict(id=p['id'],title=p['title'],code=p['code'],
                                        date=datetime.fromtimestamp(path.stat().st_mtime).strftime('%Y-%m-%d %H:%M')))
            except (OSError,KeyError,TypeError,ValueError,AttributeError):
                continue
        return records
    if action == 'load':
        if not re.fullmatch('[a-f0-9]{32}', b['id']):
            raise ValueError('工程编号无效')
        path=folder/(b['id']+'.json')
        p=json.loads(path.read_text(encoding='utf-8'))
        if p['id']!=b['id']:
            raise ValueError('工程标识与文件不符')
        return dict(p=p,analysis=analyze(p),stamp=str(path.stat().st_mtime_ns))
    p=b['p']
    a=analyze(p)
    if action == 'analyze':
        return a
    if action == 'save':
        folder.mkdir(exist_ok=True)
        path=folder/(p['id']+'.json')
        stamp=str(path.stat().st_mtime_ns) if path.exists() else None
        if stamp!=b.get('stamp'):
            raise ValueError('工程已在其他窗口更新，请重新打开或另存副本')
        temp=folder/(uuid4().hex+'.tmp')
        try:
            with temp.open('x',encoding='utf-8') as f:
                json.dump(p,f,ensure_ascii=False,indent=2,allow_nan=False)
            os.replace(temp,path)
        finally:
            temp.unlink(missing_ok=True)
        return dict(stamp=str(path.stat().st_mtime_ns))
    if action == 'xlsx':
        if __package__: from .switchgear_xlsx import workbook
        else: from switchgear_xlsx import workbook
        dest=home/'exports'/datetime.now().strftime('switchgear_%Y%m%d_%H%M%S_%f')
        dest.mkdir(parents=True)
        file=dest/'成套柜方案及报价.xlsx'
        workbook(p,a).save(file)
        return dict(url='/exports/'+dest.name+'/'+file.name)
    raise ValueError('未知成套柜操作')
