"""原厂规范只按完整订货号载入一次。工程实例、接线、实测数据每次独立比对。"""
from collections import Counter, defaultdict
from functools import lru_cache
from math import ceil
from hashlib import sha256
from pathlib import Path
import json
import re

if __package__:
    from . import appearance, mounting, rail_pattern, circuits, oem_rules
else:
    import appearance, mounting, rail_pattern, circuits, oem_rules

ROOT=Path(__file__).parent/'standards'
CORDSETS=json.loads((ROOT/'cordsets.json').read_text('utf-8'))
ACCESSORIES=json.loads((ROOT/'accessories.json').read_text('utf-8'))


def _method(term):
    if 'range' in term:
        lo,hi=term['range']
        return f'{lo:g}–{hi:g} mm² · '+term['method']
    if 'awg' in term:return '推荐 AWG18、16、14 · '+term['method']
    return term['method']


@lru_cache(maxsize=1)
def _references():
    models=json.loads((ROOT/'models.json').read_text('utf-8'))
    groups=json.loads((ROOT/'terminations.json').read_text('utf-8'))
    return models,{code:r for r in groups for code in r['orders']}


@appearance.scoped_cache
def approved():
    """由原厂核对表与当前资料库生成只读索引，重新入库后自动重算。"""
    models,specs=_references()
    result={c:(m,specs[c]) for c,m in models.items() if c in specs} if appearance.active_library.get() is None else {}
    for key,item in appearance.catalog().items():
        order=item.get('order')
        live=oem_rules.evidence(item)
        if live:
            result[order]=live
            continue
        rule=specs.get(order)
        if appearance.active_library.get() is None:result.pop(order,None)
        if not rule or not item.get('size') or not item.get('doc'):continue
        model=models.get(order)
        base=next(iter(appearance.catalog_parts({key})),None)
        if not base:continue
        geometry=dict(brand=base['brand'],model=base['model'],kind=base['kind'],mount=base['mount'],
                      face=base['face'],holes=base['holes'],source=item['doc'],
                      pins={t['no']:[t['x'],t['y'],t['role']] for t in base['pins']})
        # 针脚、接线图来源或尺寸变动，旧核对记录即失效。新规格须经同系列原厂证据匹配。
        if not model and item.get('profile')=='breaker' and item.get('localKey') and item.get('evidence'):
            sample=models.get(rule['orders'][0])
            if sample and all(geometry[k]==sample[k] for k in ('brand','pins','kind','face','mount','holes')):
                model=geometry
        if model!=geometry or rule['size']!=list(item['size']) or len(model['pins'])!=rule['count']:continue
        result[order]=(model,rule)
    return result


def _terminal(rule,no):
    for spec in rule['terms']:
        for key in spec.get('match','*').split():
            if key==no or key.endswith('*') and no.startswith(key[:-1]):return spec


def _diff(d,model,rule,used):
    entry=appearance.catalog().get(d.get('catalogId'))
    if entry and entry.get('order')!=d['order']:return '器件库标识与订货号不一致'
    for k,title in [('brand','品牌'),('model','型号'),('kind','类别'),('mount','安装方式'),('face','安装面')]:
        if d[k]!=model[k]:return title+'与原厂型号不符'
    size=[d[k] for k in ('w','h','d')]
    # 原工作台的两款 UT 记录净本体，现场装入 NS 35/7.5 后按含导轨的包络验算。
    if (d.get('catalogId') in ('vcmp-ut','vcmp-pe') and d['source'].startswith('原厂单片尺寸 · ')
            and size==[5.2,47.7,46.9]):
        size[2]=47.5
    if size!=rule['size']:return '安装尺寸与原厂图不符'
    if d['holes']!=model['holes'] or d['cutout']:return '安装孔或开孔与原厂图不符'
    if len(d['pins'])!=len(model['pins']) or {t['no'] for t in d['pins']}!=set(model['pins']):return '端号或端子数与原厂图不符'
    for t in d['pins']:
        no=t['no']
        expected=model['pins'].get(no)
        if not expected or [t['x'],t['y']]!=expected[:2] or t['layer']!='1':return no+' 端号、层或坐标不符'
        if t['capacity']!=1 or not t['source']:return no+' 缺少单线端接依据'
        if t['role'] in ('备用','本配置不接'):
            if t['id'] in used:return no+' 已标记不接却有接线'
        elif t['role']!=expected[2] and not (d['kind']=='terminal' and t['role']=='现场接口'):
            return no+' 端子定义与厂家资料不符'
        if t['side']!='内侧' and not (d['kind']=='terminal' and no=='B' and t['side']=='外侧'):
            return no+' 端子侧别不符'
    if d['rotation'] and (rule.get('clearance') or d['mount']=='导轨'):return '安装朝向与核对图不符'
    if not d['supplier'] or not d['source']:return '缺少来源或供货信息'
    return ''


def _clearance(p,d,rule):
    if 'clearance' not in rule:return ''
    side,top,front,*bottom=rule['clearance']
    below=bottom[0] if bottom else top
    x,y=d['x']-side,d['y']-top
    r,b=d['x']+d['w']+side,d['y']+d['h']+below
    if min(x,y,p['panel']['w']-r,p['panel']['h']-b,p['depth']-d['d']-front)<0:return '柜壁或前方接插件净距不够'
    for other in p['devices']:
        if other is d or other['face']=='field' or other['kind']=='rail':continue
        if other['face']=='door' and other['d']+d['d']+front<=p['depth']:continue
        w,h=other['w'],other['h']
        if other['rotation']%180:w,h=h,w
        if x<other['x']+w and y<other['y']+h and r>other['x'] and b>other['y']:
            return '散热或端接净距受阻 · '+other['tag']
    return ''


def _normalized(x):
    # 浏览器回传时 40.0 和 40 都序列化为 40。
    if isinstance(x,float) and x.is_integer():return int(x)
    if isinstance(x,(tuple,list)):return [_normalized(i) for i in x]
    if isinstance(x,dict):return {k:_normalized(v) for k,v in x.items()}
    return x


def _site(p,a,issues,key,title,detail,parts,context,kind='record',wires=(),limit=None):
    # 现场记录只属于这个工程与实测对象，关键条件变动后不能继续沿用旧值。
    token=sha256(json.dumps(_normalized([p['id'],key,parts,context]),ensure_ascii=False,sort_keys=True).encode()).hexdigest()
    record=p.get('siteChecks',{}).get(key,{})
    if record.get('token')!=token:record={}
    value=record.get('value')
    done=bool(record.get('note','').strip())
    reason=''
    if kind=='thickness':
        if value is None:done=False
        elif not 1<=value<=6:reason='实测门厚超出 1–6 mm'
    if kind=='cable':
        measured={w.get('fieldLength') for w in wires}
        if len(measured)==1 and None not in measured:
            value=next(iter(measured))
            done=done and value==record.get('value')
        elif measured!={None}:reason='同一预制线的各芯现场段实测不一致'
        else:done=False
        if value is not None and value>limit:reason=f'实测超出可用柜外长度 {limit} mm'
    ids=[w['id'] for w in wires]
    site=dict(key=key,id=parts[0],title=title,detail=detail,token=token,kind=kind,done=done and not reason,
              objectIds=parts,wireIds=ids,value=value,note=record.get('note',''))
    if limit is not None:site['limit']=limit
    a['sites'].append(site)
    if not site['done']:
        issues.append(dict(id=parts[0],level='冲突' if reason else '待核实',site=key,
                           reason=title+(' · '+reason if reason else ''),basis=detail,related=parts[1:]))


def _cords(p,a,issues,groups,routes):
    for (key,cable),group in groups.items():
        spec=CORDSETS[key]
        wires=[row[0] for row in group]
        name=spec['order']
        actual=sorted([u,v,w['core'],w['color']] for w,u,v,_ in group)
        extra=[x for x in p.get('extras',[]) if x['tag']==wires[0]['cable']]
        paths=set()
        for w,_,_,reverse in group:
            r=routes[w['id']]
            r['cut']=None
            paths.add(tuple(reversed(r['path']) if reverse else r['path']))
        if len(paths)>1:
            issues.append(dict(id=wires[0]['id'],level='冲突',reason=name+' 同一预制线的各芯路径不一致',
                               basis='动力线各芯应共用同一根护套和线槽路径',related=[w['id'] for w in wires[1:]]))
            continue
        valid=(actual==sorted(spec['pins']) and len(extra)==1 and extra[0]['order']==name and extra[0]['qty']==1
               and all(w['cable']==cable and w['group']==spec['group'] and w['material']=='原厂预制线' and w['stage']=='现场接线'
                    and w['area']==spec.get('area') and w.get('outerDiameter') in (None,spec.get('insulation')) for w in wires))
        if not valid:
            issues.append(dict(id=wires[0]['id'],level='冲突',reason=name+' 预制线型号、芯号、线色、规格或完整性不符',
                               basis='汇川样本 19120119-CY 第 43 页及硬件手册表 4–7、4–15',related=[w['id'] for w in wires[1:]]))
            continue
        lengths=[]
        for w,_,_,reverse in group:
            r=routes[w['id']]
            pts=r['points']
            lengths.append(sum(abs(l['x']-f['x'])+abs(l['y']-f['y']) for l,f in zip(pts,pts[1:])))
            msg='AWG20 0.52 mm² · 芯线绝缘外径 1.7 mm，整缆外径 6.5 ± 0.2 mm' if key=='motor' else '整插头，不拆芯下料。原厂未列成品各芯实测截面'
            ends=['CN8 原厂预制端头' if key=='motor' else 'CN2 整插头，屏蔽双端接地','电机原厂插头']
            a['wires'][w['id']]=dict(detail=f'{name} · '+msg,ends=ends[::-1] if reverse else ends,factory=True)
        if not all(lengths):continue
        inside=round(max(lengths),3)
        limit=round(spec['length']-inside,3)
        cable=wires[0]['cable']
        _site(p,a,issues,'length-'+cable,cable+(' 动力线' if key=='motor' else ' 编码器线')+'柜外段实测',
              f'{name} 全长 {spec["length"]} mm，柜内最长路径 {inside} mm。量出线口至电机插头的长度，含弯曲、活动和端接余量，最多 {limit} mm。',
              [w['id'] for w in wires],[spec,[[w['from'],w['to'],routes[w['id']]['path'],routes[w['id']]['points']] for w in wires]],'cable',wires,limit)


def _wire_check(w,spec,endpoints):
    area=w['area']
    if not area:return '缺少导线截面'
    for d,t,term in endpoints:
        if not term:continue
        if 'range' in term:
            low,high=term['range']
            if not low<=area<=high:return f"{d['tag']}:{t['no']} · {area:g} mm² 不在 {low:g}–{high:g} mm² 内"
        if 'recommend' in term and area<term['recommend']:return d['tag']+' 低于手册推荐截面'
        if 'awg' in term:
            gauge=re.search(r'AWG(\d+)',w['material'])
            if not gauge or term['awg'].get(gauge[1])!=area or '≥80℃' not in w['material']:
                return d['tag']+' 未匹配 HDR 推荐线规或耐温等级'
        if t['no'].startswith('CN1:') and (w['material']!='AWG24 屏蔽双绞线' or area!=.205 or '屏蔽两端接地' not in w['note']):
            return 'CN1 须与本回路 AWG24 屏蔽双绞线及双端接地工艺一致'
    if not spec:return ''
    if spec.get('area') and area!=spec['area']:return '导线截面与所选回路设计值不符'
    if any(w.get(k)!=spec.get(k) for k in ('color','cable','core','group','material','stage','signal')):
        return '线色、线材、工序或信号与选型回路不符'
    return ''


def audit(p,net,routes):
    report=dict(devices={},wires={},models=[],patterns={},sites=[],boundaries=[])
    issues=[]
    parts=p['devices']
    servo=p.get('axisType')=='servo'
    used={w[k] for w in p['wires'] for k in ('from','to')}
    rules={}
    summaries={}
    valid=approved()
    def problem(obj,reason,basis):
        issues.append(dict(id=obj['id'],level='冲突',reason=reason,basis=basis,related=[]))
    def accept(d,info):
        report['devices'][d['id']]=info
        row=summaries.setdefault(d['order'],dict(info,model=d['model'],count=0))
        row['count']+=1

    patterns=rail_pattern.project_patterns(p) if p.get('fixture')=='assembled' else {}
    for d in parts:
        code=d['order']
        if d['id'] in patterns:
            pat=patterns[d['id']]
            if (not pat['slots'] or d['brand']!='Phoenix Contact' or d['model']!=mounting.INDEX[code]['model']
                    or d['d']!=pat['depth'] or min(d['w'],d['h'])!=pat['width'] or d['mount']!='螺钉'
                    or d['pins'] or d['holes'] or d['cutout'] or d['rotation'] or d['face']=='field'
                    or d['kind']!=('rail' if code=='0801733' else 'duct')):
                problem(d,'型材型号、截面或可用安装槽不符',pat['detail'])
                continue
            report['patterns'][d['id']]=pat
            accept(d,dict(order=code,source=pat['drawing'],doc=pat['source'],method='按裁切段计算完整长槽中心',
                          detail=f"截面 {pat['width']} × {pat['depth']} mm · "+pat['detail'].split('。')[0]))
            continue
        if d.get('boundary'):
            if servo and d['brand']=='工程接口' and code=='接口' and d['tag'] in ('J0','E1','E2','E3'):
                report['boundaries'].append(d['id'])
            continue
        if code not in valid:
            if servo and code in _references()[0]:problem(d,'库内原厂资料已变动或缺失 · '+code,'核对当前档案与原厂图')
            continue
        model,rule=valid[code]
        if model['source'] not in d['source'] or any(model['source'] not in t['source'] for t in d['pins']):
            if servo:problem(d,d['tag']+' · 器件或接点资料来源已变更',model['source'])
            continue
        diff=_diff(d,model,rule,used) or _clearance(p,d,rule)
        if diff:
            problem(d,d['tag']+' · '+diff,model['source'])
            continue
        if d['mount']=='导轨' and servo and not any(
                r['kind']=='rail' and r['face']==d['face'] and r['x']<=d['x'] and r['x']+r['w']>=d['x']+d['w']
                and abs(d['y']+d['h']/2-r['y']-r['h']/2)<.1 for r in parts):
            problem(d,d['tag']+' 未对齐安装导轨',model['source'])
            continue
        rules[d['id']]=rule
        desc=' × '.join(f'{n:g}' for n in rule['size'])+' mm · '+d['mount']+f" · {rule['count']} 个接点"
        if model['holes']:desc+=' · '+str(len(model['holes']))+' 处安装孔位'
        if rule.get('clearance'):
            side,top,front,*bottom=rule['clearance']
            desc+=f" · 净距上 {top}、下 {bottom[0] if bottom else top} mm"
            if side:desc+=f"，两侧各 {side} mm"
            if front:desc+=f"，前方 {front} mm"
        record=appearance.catalog().get(d.get('catalogId'),{})
        accept(d,dict(order=code,mountedDepth=rule['size'][2],detail=desc+' · '+rule['reference'],method=' / '.join(_method(t) for t in rule['terms']),
                      source=rule.get('link',model['source']),doc=model['source'],drawing=record.get('dimensionUrl',''),
                      view=record.get('view','') if record.get('profile') in ('plc','motor','servo') else ''))
    report['models']=list(summaries.values())
    rows=circuits.original(p) or []
    if servo and ('U2' in {d['tag'] for d in parts} or len(p.get('criteria',{}).get('axes',[]))==2):
        # 双轴的工程端点表可能被一起修改，回到选型规则独立生成比对基准。
        if __package__:from . import servo_panel,dual_panel
        else:import servo_panel,dual_panel
        try:
            req=p.get('requirement') or '双轴伺服'
            cfg=servo_panel.recipe(req)
            servo_panel.check(req,cfg)
            base=dual_panel.Pair(cfg)
            base.connect()
            rows=circuits.bind(base.p)['rules']['connections']
            if sorted(circuits.bridges(p))!=sorted(circuits.bridges(base.p)):
                problem(p,'桥接片连接与双轴选型不符','按端子组核对桥接片型号与位置')
        except (KeyError,ValueError) as exc:
            rows=[]
            problem(p,'无法复原双轴选型回路',str(exc))
        want=Counter(frozenset((t[0],t[4]) for t in row['ends']) for row in rows)
        for w in p['wires']:
            if not all(w[k] in net.pins for k in ('from','to')):continue
            pair=frozenset((d['tag'],t['no']) for d,t in (net.pins[w['from']],net.pins[w['to']]))
            if not want[pair]:problem(w,w['no']+' · 双轴接线端点与选型不符','按对应轴的驱动、反馈与联锁端点复核')
            else:want[pair]-=1
        if any(want.values()):problem(p,'双轴选型回路缺线','、'.join(' ↔ '.join(f'{d}:{t}' for d,t in sorted(pair)) for pair in want if want[pair]))
    specs={frozenset((t[0],t[4]) for t in r['ends']):r['spec'] for r in rows}
    cords=defaultdict(list)
    for w in p['wires']:
        if any(w[k] not in net.pins for k in ('from','to')):continue
        ends=[net.pins[w[k]] for k in ('from','to')]
        terms=[(d,t,_terminal(rules[d['id']],t['no']) if d['id'] in rules else None) for d,t in ends]
        pair=frozenset((d['tag'],t['no']) for d,t in ends)
        spec=specs.get(pair)
        factory=[term.get('factory') for _,_,term in terms if term and 'factory' in term]
        if factory:
            devices={d['kind']:d for d,t in ends}
            drive,motor=devices.get('drive'),devices.get('motor')
            num=drive['tag'][1:] if drive else ''
            pairing=drive and motor and num in ('1','2') and motor['tag']=='M'+num
            if pairing and len(factory)==2 and factory[0]==factory[1] and spec:
                kind=factory[0]
                cable='CB'+str(2*int(num)-(kind=='motor'))
                bykind={d['kind']:t['no'] for d,t in ends}
                cords[kind,cable].append((w,bykind['drive'],bykind['motor'],ends[0][0]['kind']=='motor'))
            elif servo:problem(w,'预制电缆端点不匹配','核对同轴驱动器、电机和接插件')
            continue
        if not any(t for _,_,t in terms):continue
        complete=all(term or d['id'] in report['boundaries'] for d,_,term in terms)
        reason=_wire_check(w,spec if complete else None,terms)
        if reason and (servo or (complete and 'HDR 推荐' not in reason)):
            problem(w,w['no']+' · '+reason,'按两侧线夹和设计回路核对')
        elif complete and not reason and spec and w['area']==spec.get('area') and routes[w['id']]['points']:
            note=f"{w['area']:g} mm² · {w['material']} · "+('柜内端符合，外部接口另测' if any(not t for _,_,t in terms) else '两端与回路匹配')
            methods=[]
            for d,t,term in terms:
                text=_method(term) if term else '现场接线分界，按实际供电线或接地螺柱选配'
                if term and w['cable'].endswith('CN1') and not t['no'].startswith('CN1:'):
                    text='AI 0,25-8 BU（3201364）剥 10 mm，压接段 8 mm · '+text.split('，')[-1]
                methods.append(d['tag']+':'+t['no']+' · '+text)
            report['wires'][w['id']]=dict(detail=note,ends=methods,factory=False)
    _cords(p,report,issues,cords,routes)
    if servo:_commissioning(p,net,routes,report,issues,problem)
    return report,issues


def _accessories(p,net,a,problem,cn1,connectors):
    # 端子排每段两端各一只挡块，右侧一只端盖。相邻的两段要同时留足空间。
    required=Counter({'S6-C8':connectors,'3201364':cn1})
    invalid=set()
    for b in p.get('bridges',[]):
        code=b['order']
        required[code]+=1
        parts=[net.parts.get(i) for i in b['ids']]
        if (ACCESSORIES.get(code,{}).get('poles')!=len(parts) or
                any(not d or d['kind']!='terminal' or d['w']!=5.2 or d['order']=='3044092' for d in parts)):
            problem(p,b['label']+' 桥接件型号、位数或端子不符','FBS 5.2 mm 节距端子')
            invalid.add(code)
    clamp=ACCESSORIES['3022276']['width']
    cover=ACCESSORIES['3047028']['width']
    for r in p['devices']:
        if r['kind']!='rail':continue
        row=sorted((d for d in p['devices'] if d['mount']=='导轨' and d['face']==r['face']
                    and r['x']<=d['x']<r['x']+r['w'] and abs(d['y']+d['h']/2-r['y']-r['h']/2)<.1),
                   key=lambda d:d['x'])
        right=r['x']
        for j,d in enumerate(row):
            left=d['x']
            end=left+d['w']
            if d['kind']=='terminal':
                if j==0 or row[j-1]['kind']!='terminal' or left-right>.1:
                    required.update({'3022276':2,'3047028':1})
                    left-=clamp
                if j+1==len(row) or row[j+1]['kind']!='terminal' or row[j+1]['x']-end>.1:
                    end+=clamp+cover
            if left<right-.01 or end>r['x']+r['w']+.01:
                problem(r,r['tag']+' 端子排挡块、端盖或器件空间不足','两端各预留 5.2 mm，端盖再留 2.2 mm')
                invalid.update(('3022276','3047028'))
                break
            right=end
    a['accessories']={}
    for code,ref in ACCESSORIES.items():
        rows=[v for v in p.get('extras',[]) if v['order']==code]
        count=sum(v['qty'] for v in rows)
        qty=required[code]
        if count!=qty or any(v['model']!=ref['model'] or v['unit']!='件' for v in rows):
            problem(p,f"{code} {ref['model']} 需 {qty} 件，清单为 {count:g} 件，核对规格及单位",ref['doc'])
        elif qty and code not in invalid:
            a['accessories'][code]=ref['doc']


def _commissioning(p,net,routes,a,issues,problem):
    by={d['tag']:d for d in p['devices']}
    wires=p['wires']
    def site(key,title,detail,ids,ctx,kind='record',leads=()):
        _site(p,a,issues,key,title,detail,ids or [p['id']],ctx,kind,leads)
    def signature(d):
        return [d[k] for k in ('tag','order','model','x','y','w','h','d','rotation','face')]
    def connected(tag):
        return [(w,t) for w in wires for k in ('from','to') if w[k] in net.pins
                for d,t in [net.pins[w[k]]] if d['tag']==tag]
    def identity(w):
        return [w[k] for k in ('from','to','material','area','color','cable','core')]

    drives=sorted(tag for tag,d in by.items() if d['kind']=='drive')
    cn1=Counter(tag for tag in drives for w,t in connected(tag) if t['no'].startswith('CN1:'))
    _accessories(p,net,a,problem,sum(cn1.values()),len(cn1))
    provision=[d for tag,d in by.items() if tag in ('J0','KM1','G1') or tag.startswith('QF') or tag in drives]
    incoming=[w for w,t in connected('J0')]
    surge='核对两台驱动同时合闸时的浪涌电流与上级保护配合。' if len(drives)>1 else ''
    site('incoming','进线与上级保护','记录进线电压、TN/TT 接地制式和预期短路电流，核实隔离、B 型剩余电流保护及两级断路器配合。'+surge,
         [d['id'] for d in provision],[p.get('criteria'),[d['order'] for d in provision],[identity(w) for w in incoming]],leads=incoming)
    earth=[w for w in wires if w['color']=='黄绿双色']
    for tag in drives:
        pe=[w for w,t in connected(tag) if t['no'] in ('PE','PE2')]
        if len(pe)!=2 or any(w['color']!='黄绿双色' for w in pe) or len({(w['area'],w['material']) for w in pe})!=1:
            problem(by[tag],tag+' 要求两根同规格独立保护地线','SV660P C00 第 62 页 · 本柜采用双 PE 方案')
    site('bond','接地螺柱与保护导通','按实际螺柱选环形端子，记录柜体、门、安装板、导轨及驱动双 PE 的保护导通实测结果。',
         [w['id'] for w in earth],[[identity(w),routes[w['id']]['points']] for w in earth],leads=earth)
    if a['patterns']:
        site('fixings','型材首槽与安装板配钻','按排料表量整根料首个完整大槽中心到料头的距离，修正切头。按板厚和实际紧固件确定配钻孔径，核对固定点。',
             list(a['patterns']),[[signature(net.parts[i]),pat['cut'],pat['first']] for i,pat in a['patterns'].items()])
    door=[d for d in by.values() if d['face']=='door' and d['mount']=='面板开孔']
    if door:
        for j,d in enumerate(door):
            for other in door[:j]:
                if not other['holes'] or not d['holes']:continue
                if all(abs((d[k]+d['holes'][0][k])-(other[k]+other['holes'][0][k]))<n for k,n in [('x',30),('y',40)]):
                    problem(d,'柜门操作件孔距不足 · '+other['tag'],'BRU46063 · 横向 30 mm，纵向 40 mm')
        site('door','柜门板厚','测量按钮、指示灯安装处板厚。XB5 要求 1–6 mm，设计孔径 22.5 mm，固定螺母 2.2 ± 0.2 N·m。',
             [d['id'] for d in door],[p['door'],[signature(d) for d in door]],'thickness')
    hinges=[w for w in wires if routes[w['id']]['type']=='过门线']
    if hinges:
        site('hinge','过门线束活动余量','开门至最大工作角，确认跨接长度和活动环余量。需调整时先修改过门参数再记录。',
             [w['id'] for w in hinges],[p['hinge'],[[identity(w),w['slack'],w['included'],routes[w['id']]['points']] for w in hinges]],leads=hinges)
    zone=[d for d in by.values() if d['kind']=='duct' and d['face']=='panel']
    for d in zone:
        if d.get('channel')!='control':continue
        for other in zone:
            if other.get('channel')!='power':continue
            dx=max(d['x']-other['x']-other['w'],other['x']-d['x']-d['w'],0)
            dy=max(d['y']-other['y']-other['h'],other['y']-d['y']-d['h'],0)
            if dx*dx+dy*dy<300**2:
                problem(d,'信号与动力主槽净距不足 300 mm · '+other['tag'],'SV660P C00 表 4–22 后的控制线布置要求')
                break
    if len(drives)>1:
        _axis_specs(p,by,a,problem,site,signature,connected,routes)
    for i,tag in enumerate(drives):
        num=tag[1:]
        prefix=('XY'[i]+' 轴 ') if 1<len(drives)<=2 else ''
        suffix='-'+tag if len(drives)>1 else ''
        trip='KA'+str(2*(i+1))
        axis=[by[t] for t in (tag,'M'+num,'A1',trip,'KM1') if t in by]
        site('travel'+suffix,prefix+'实际负载、行程与外部急停','核实负载惯量、行程边界、超程保护和急停链动作。按实际加减速及再生能量确认是否需制动电阻。SB2 仅用于普通停止。',
             [d['id'] for d in axis],[[d['order'] for d in axis],p.get('requirement')])
        lock=('ALM 设为报警导通。运行中任一轴报警或失去就绪，PLC 停两轴脉冲、撤使能并锁存 Q1.1。核验 KA8 反馈 I1.0、SB4 持续按下或复位不重启，释放后新按 I0.7 才允许 Q1.0 给 KA7 单次脉冲。' if suffix else '')
        site('alarm'+suffix,prefix+'驱动参数与报警联锁试验',f'核对 PTO{i+1} 脉冲与方向、频率及输入输出极性，实测报警时撤销使能、{trip} 切断 KM1 及复电禁止自启动。'+lock,
             [d['id'] for d in axis],[[d['order'] for d in axis],[identity(w) for w in wires],p.get('bridges')])


def _axis_specs(p,by,a,problem,site,signature,connected,routes):
    if __package__:from .servo_panel import recipe
    else:from servo_panel import recipe
    # 配对来自产品资料和选型表。不能靠工程里自报的轴号、功率或已勾选状态通过。
    try:cfg=recipe(p.get('requirement') or '双轴伺服')
    except ValueError:cfg={}
    if 'axes' not in cfg:
        problem(p,'双轴选型条件缺失或不支持','需指定 X/Y 两个脉冲轴')
        return
    for tag,(code,role) in cfg['parts'].items():
        if tag not in by or by[tag]['order']!=code:
            problem(by.get(tag,p),tag+' 应选 '+code,role)
    for n,ax in enumerate(cfg['axes'],1):
        tag='U'+str(n)
        if tag not in by:continue
        leads=[(w,t) for w,t in connected(tag) if t['no'].startswith('CN1:')]
        lines=[w for w,t in leads]
        name=tag+'-CN1'
        if len(lines)!=10 or {w['id'] for w in lines}!={w['id'] for w in p['wires'] if w['cable']==name}:
            problem(by[tag],tag+' 的控制电缆不完整或混用','每轴独立屏蔽电缆及 HDB44P 连接器')
            continue
        paths={tuple(routes[w['id']]['path'][::1 if w['to']==t['id'] else -1]) for w,t in leads}
        cuts=[routes[w['id']]['cut'] for w in lines]
        if len(paths)!=1 or not all(cuts):
            problem(by[tag],name+' 芯线路径不一致或缺少下料长度','双绞线须共用同一护套和线槽')
            continue
        cut=ceil(max(cuts)/10)*10
        feeders=[w for j in range((n-1)*10+1,n*10+1) for w,t in connected('XS.'+str(j)) if t['no']=='A']
        upstream=[routes[w['id']]['cut'] for w in feeders]
        if len(upstream)!=10 or not all(upstream) or max(upstream)+cut>3000:
            problem(by[tag],name+' 转接前后路径不完整或超过 3 m','SV660P 控制端子配线长度')
            continue
        if all(w['id'] in a['wires'] for w in lines):
            a.setdefault('bundles',{})[name]=dict(wires=[w['id'] for w in lines],cut=cut,
                                                  path=list(next(iter(paths))),upstream=max(upstream))
    if 'U1' in by and 'U2' in by:
        upper,lower=sorted([by['U1'],by['U2']],key=lambda d:d['y'])
        air=p.get('airGuide',{})
        if (not air or air['y']-upper['y']-upper['h']<50 or lower['y']-air['y']-air['h']<50 or
                any(air['x']>d['x'] or air['x']+air['w']<d['x']+d['w'] or air['d']<d['d'] for d in (upper,lower))
                or air['d']>p['depth'] or not any(e['tag']=='BP1' and e['qty']==1 for e in p.get('extras',[]))):
            problem(upper,'两排驱动器间缺少导风板或通风净距不够','SV660P C00 第 17、22 页')
        site('cooling','导风板与柜内温升','按柜内实际风道确认 BP1 支架和固定孔，测两轴同时运行的进风温度及温升。核对屏蔽落点和出槽后的强弱电间距。',
             [upper['id'],lower['id']],[air,signature(upper),signature(lower),p['depth']])
