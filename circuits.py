"""保留选型时的端点对。模板只恢复空闲接点，不从编辑后的连线猜接法。"""
from collections import defaultdict
from copy import deepcopy

def bridges(project):
    tags={d['id']:d['tag'] for d in project['devices']}
    return [[row['order'],*[tags.get(i,'?') for i in row['ids']]] for row in project.get('bridges',[])]


def bind(project):
    index={t['id']:[d['tag'],d['order'],d['model'],d['face'],t['no'],t['side'],t['layer'],t['role']]
           for d in project['devices'] for t in d['pins']}
    rows=[]
    for w in project['wires']:
        spec={k:v for k,v in w.items() if k not in ('from','to','id','lockPath','locked','via','confirmed')}
        rows.append(dict(ends=[index[w[k]] for k in ('from','to')],spec=spec))
    project['rules'].update(id='connections',version='2.1',connections=rows,bridgeSets=bridges(project))
    return project


def original(project):
    """旧工程仅从匹配的原始方案重建端点对，保留手工改动。"""
    if 'connections' in project['rules']:return project['rules']['connections']
    kind=project.get('fixture')
    if kind not in ('voice','opta-io','assembled'):return None
    if __package__:
        from . import vcm_fixture,io_fixture,hardware,auto_panel
    else:
        import vcm_fixture,io_fixture,hardware,auto_panel
    try:
        if kind=='voice':base=vcm_fixture.voice_sample()
        elif kind=='opta-io':base=io_fixture.opta_sample()
        else:
            if not project.get('requirement'):return []
            _,stock=hardware.inventory(project.get('stock',''))
            base=auto_panel.build(project['requirement'],stock)[0]
        return base['rules']['connections']
    except (ValueError,KeyError):
        return []


def preview(p):
    rows=original(p)
    if rows is None:return None
    pins=defaultdict(list)
    used=defaultdict(list)
    pairs=defaultdict(list)
    for d in p['devices']:
        for t in d['pins']:
            pins[(d['tag'],t['no'],t['side'],t['layer'])].append((d,t))
    for w in p['wires']:
        for k in ('from','to'):used[w[k]].append(w)
        pairs[frozenset((w['from'],w['to']))].append(w)
    result=[]
    expected=set()
    for row in rows:
        spec=row['spec']
        item=dict(group=spec.get('group') or spec['stage'],signal=spec['signal'],no=spec['no'],status='冲突',reason='')
        result.append(item)
        item['text']=' → '.join(e[0]+':'+e[4] for e in row['ends'])
        ends=[]
        for tag,order,model,face,no,side,layer,role in row['ends']:
            found=pins[(tag,no,side,layer)]
            if len(found)!=1:
                item['reason']=tag+':'+no+' 端号、侧别或层号缺失或重复'
                break
            d,t=found[0]
            if [d['order'],d['model'],d['face'],t['role']]!=[order,model,face,role]:
                item['reason']=f'{tag}:{no} 需 {order} · {role}，请核对型号、安装面与端子功能'
                break
            ends.append(t)
        if len(ends)!=2:continue
        left,right=ends
        pair=frozenset(t['id'] for t in ends)
        expected.add(pair)
        found=pairs[pair]
        if len(found)>1:
            item['reason']='相同接点间有多条线'
        elif len(found)==1:
            existing=found[0]
            item.update(status='保留',no=existing['no'],reason='已锁定' if existing['locked'] else '')
        elif any(not t['capacity'] or used[t['id']] for t in ends):
            item['reason']='端子容量未知或已接其他导线'
        else:
            w=deepcopy(spec)
            w.update({'from':left['id'],'to':right['id']},via=[],lockPath=[],locked=False,confirmed=False)
            item.update(status='新增',wire=w)
            for t in ends:used[t['id']].append(w)
    def mismatch(group,no,signal,text,reason):
        result.append(dict(status='冲突',group=group,no=no,signal=signal,text=text,reason=reason))

    labels={t['id']:d['tag']+':'+t['no'] for d in p['devices'] for t in d['pins']}
    for pair,wires in pairs.items():
        if pair not in expected:
            for w in wires:
                mismatch(w.get('group') or w['stage'],w['no'],w['signal'],
                         ' → '.join(labels.get(w[k],'缺失') for k in ('from','to')),'多出或改接的导线，核对选型回路')
    if 'bridgeSets' in p['rules']:
        actual=bridges(p)
        for row in p['rules']['bridgeSets']:
            if row in actual:actual.remove(row)
            else:mismatch('bridge',row[0],'固定桥接件',' / '.join(row[1:]),'缺少指定桥接片或跨接位置已改变')
        for row in actual:mismatch('bridge',row[0],'固定桥接件',' / '.join(row[1:]),'多出或改接的桥接片')
    return result
