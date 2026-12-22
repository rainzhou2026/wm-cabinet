"""柜内安装件原厂索引，按工程实长排料、按整根抵扣库存。"""
from collections import defaultdict

INDEX={}
for order,model,slug,basis in [
    ('0801733','NS 35/ 7,5 PERF 2000MM','din-rail-ns-35-75-perf-2000mm','35 × 7.5 mm 穿孔钢导轨，2 m / 根'),
    ('3240188','CD 25X40','wiring-duct-cd-25x40','25 × 40 mm 线槽含盖，2 m / 根'),
    ('3240189','CD 40X40','wiring-duct-cd-40x40','40 × 40 mm 线槽含盖，2 m / 根'),
    ('3240190','CD 60X40','wiring-duct-cd-60x40','60 × 40 mm 线槽含盖，2 m / 根'),
    ('3030190','FBS 5-5','jumper-fbs-5-5','五位桥接件'),
    ('3022276','CLIPFIX 35-5','end-block-clipfix-35-5','端子排挡块'),
    ('3047028','D-UT 2,5/10','end-cover-d-ut-2510','端盖')]:
    INDEX[order]=dict(order=order,model=model,brand='Phoenix Contact',dimensionSource=basis,rows=[],
                      doc=f'https://www.phoenixcontact.com/en-us/products/{slug}-{order}')
DUCTS={25:'3240188',40:'3240189',60:'3240190'}


def profile(part,order,depth):
    item=INDEX[order]
    part.update(order=order,model=item['model'],brand=item['brand'],d=depth,
                source=item['dimensionSource']+' · '+item['doc'])


def _stock_plan(cuts):
    """段间留 3 mm，按同型槽距移动切头。整组起点可随原料首槽的实测位置平移。"""
    bars = []
    for tag, item in sorted(cuts, key=lambda row: -row[1]['cut']):
        length, first, period = item['cut'], item['first'], item['repeat']
        phase = (item['stockFirst'] - first) % period if first is not None else 0
        for bar in bars:
            if bar[0]['start'] is None:
                continue
            low = bar[-1]['start'] + bar[-1]['cut'] + 3
            start = low + (phase - low) % period
            # 先按最不利的原料首槽端距验算，避免实测调整后末段超长。
            if start - bar[0]['start'] + length + period <= 2000:
                break
        else:
            bar = []
            bars.append(bar)
            start = phase if phase + length <= 2000 else None
        bar.append(dict(tag=tag, cut=length, start=start, first=first))
    return bars


def _stock_note(code, cuts, bars):
    ref = cuts[0][1]
    period = ref['repeat']
    slot = '长槽' if code == '0801733' else '大槽'
    note = (f"单位 mm，位号 实长@切头起点，段间至少留 3。实测整根首个完整{slot}中心至料头的距离，"
            f"减去 {ref['stockFirst']:g} 后加到各起点，再按 {period} 的整倍数平移整组，使首切点落入 [0,{period})。")
    if any(item['cut'] + period > 2000 for _, item in cuts):
        note += '近整根段须先量首槽，超长时按实际切头重算槽位。'
    def label(row):
        start = '待实测' if row['start'] is None else f"{row['start']:.10g}"
        return f"{row['tag']} {row['cut']:.10g}@{start}" + ('（槽位待核）' if row['first'] is None else '')
    return note + '。'.join(f'第{i}根 ' + ' + '.join(map(label, bar)) for i, bar in enumerate(bars, 1))


def purchase_parts(project):
    """安装图保留裁切段。采购清单和厂购分表共用按供货方分组的排料结果。"""
    if __package__:
        from .rail_pattern import project_patterns
    else:
        from rail_pattern import project_patterns
    patterns = project_patterns(project) if project.get('fixture') == 'assembled' else {}
    pieces=defaultdict(list)
    devices=[]
    extra=list(project.get('extras',[]))
    for d in project['devices']:
        code=d.get('order')
        item = patterns.get(d.get('id'))
        if not item or d.get('model')!=INDEX[code]['model']:
            devices.append(d)
            continue
        length=item['cut']
        if length>2000:raise ValueError(d['tag']+' 超出 2 m 供货长度，请拆段')
        if length<=0:raise ValueError(d['tag']+' 对接后没有可用长度，请核对线槽位置')
        pieces[(code,d['supplier'])].append((d['tag'],item))
    for (code,supplier),cuts in pieces.items():
        item=INDEX[code]
        bars=_stock_plan(cuts)
        extra.append(dict(order=code,model=item['model'],brand=item['brand'],name='导轨' if code=='0801733' else '带盖线槽',
                          tag='、'.join(t for t,_ in cuts),supplier=supplier,qty=len(bars),unit='根',
                          note=_stock_note(code,cuts,bars),bars=bars))
    return devices,extra
