"""菲尼克斯导轨及线槽的原厂长槽。坐标以成品切头和横向一侧外缘为零点，单位 mm。"""
from math import ceil

if __package__:
    from . import engine, mounting
else:
    import engine, mounting


_PITCH = 25
# 原厂产品页列出供货尺寸。线槽底孔图见 ASI 收录的 Phoenix Contact 数据表第 4 页。
_DRAWINGS = {
    '0801733': 'https://www.phoenixcontact.com/en-gb/products/din-rail-ns-35-75-perf-2000mm-0801733?type=pdf#page=3',
    '3240188': 'https://asi.net.nz/public-files/22368-PH3240188.pdf#page=4',
    '3240189': 'https://asi.net.nz/public-files/22369-PH3240189.pdf#page=4',
    '3240190': 'https://asi.net.nz/public-files/22370-PH3240190.pdf#page=4',
}


def _width(order):
    return 35 if order == '0801733' else next(w for w, code in mounting.DUCTS.items() if code == order)


def _centered_first(length, sizes):
    """优先保留最多的完整槽，首尾槽外缘到两端切口的余量相等。"""
    start = sizes[0][0] / 2
    for last in range(ceil(length / _PITCH) - 1, -1, -1):
        end = sizes[last % len(sizes)][0] / 2
        spare = length - last * _PITCH - start - end
        if spare > 0:
            return start + spare / 2
    return None


def pattern(order, length, first=None):
    """length 为对接修整后的实长。first 为切头到首个完整大槽中心的实测距离。

    未指定 first 时提供居中裁切建议。slots 仅列出材料上的完整长槽，x 沿长度方向，
    y 沿宽度方向。安装板孔型和直径取决于紧固方案，不能由长槽直接推定。
    """
    if order not in _DRAWINGS:
        raise ValueError(f'没有订货号 {order} 的原厂槽孔图')
    width = _width(order)
    if order == '0801733':
        depth = 7.5
        sizes = ((15, 6.2),)
        label = '长槽'
        spec = '原厂中线长槽 15×6.2 mm，节距 25 mm'
    else:
        depth = 40
        sizes = ((14, 6.5), (8, 4.5))
        label = '大槽'
        spec = '原厂中线底槽 14×6.5 和 8×4.5 mm 交替，相邻节距 25 mm，同型间距 50 mm'
    result = dict(source=mounting.INDEX[order]['doc'], drawing=_DRAWINGS[order],
                  width=width, depth=depth, pitch=_PITCH, repeat=len(sizes) * _PITCH,
                  stockFirst=_centered_first(2000, sizes), first=None, slots=[], holes=[])
    if not 0 < length <= 2000:
        return dict(result, detail=spec + '。核对成品长度，单段须大于 0 且不超过 2000 mm。')

    measured = first is not None
    if not measured:
        first = _centered_first(length, sizes)
    if first is None:
        return dict(result, detail=spec + f'。裁切段过短，无法保留完整{label}，请核对固定方式。')
    half = sizes[0][0] / 2
    if not (half < first < length - half and first <= len(sizes) * _PITCH + half):
        return dict(result, detail=spec + f'。端距与裁切长度或节距不符，请量至首个完整{label}中心。')

    # 实测首个大槽前可能还留有一只完整小槽。与切口相交或相切的槽均不参与定位。
    for i in range(1 - len(sizes), ceil(length / _PITCH)):
        x = first + i * _PITCH
        span, slot_width = sizes[i % len(sizes)]
        if span / 2 < x < length - span / 2:
            result['slots'].append(dict(x=x, y=width / 2, length=span, width=slot_width))
    basis = '实测' if measured else '项目居中排料，裁后复测'
    if not measured and length == 2000:
        basis = '整根供货，须实测端距后重算。居中示例按'
    result['first'] = first
    result['detail'] = (f'{spec}。{basis}首个完整{label}中心距切头 {first:g} mm。'
                        '仅用完整槽定位，按紧固件及板厚确定配钻孔型和孔径。')
    return result


def _axis(d):
    """按器件局部正向保留切头和切尾顺序，旋转后也以相同切头定位。"""
    nominal = _width(d['order'])
    along_x = d['h'] == nominal or (d['w'] != nominal and d['w'] >= d['h'])
    length, width = (d['w'], d['h']) if along_x else (d['h'], d['w'])
    ends = [engine.world(d, u, width / 2) if along_x else engine.world(d, width / 2, u)
            for u in (0, length)]
    return along_x, length, width, ends


def _trims(ends, others):
    """横槽在竖槽侧边止口，竖槽延至横槽外缘。仅处理端点恰落在对方轴线上的情形。"""
    i = 0 if ends[0][1] == ends[1][1] else 1
    for point in ends:
        half = max((width / 2 for width, (a, b) in others
                    if a[i] == b[i] == point[i]
                    and min(a[1-i], b[1-i]) <= point[1-i] <= max(a[1-i], b[1-i])), default=0)
        yield half if i == 0 else -half


def project_patterns(project):
    """按设备 ID 返回成品实长、切头偏移和安装面槽心。负偏移表示向原切头外延长。"""
    parts = [d for d in project['devices']
             if d.get('kind') in ('rail', 'duct') and d.get('order') in _DRAWINGS]
    axes = {d['id']: _axis(d) for d in parts}
    ducts = {}
    if project.get('axisType') == 'servo':
        for d in parts:
            if d['kind'] == 'duct':
                ducts.setdefault(d['face'], []).append(axes[d['id']][2:])
    result = {}
    for d in parts:
        along_x, length, width, ends = axes[d['id']]
        head = tail = 0
        if d['kind'] == 'duct' and ducts:
            head, tail = _trims(ends, ducts[d['face']])
        cut = length - head - tail
        item = pattern(d['order'], cut)
        item.update(cut=cut, offset=head)
        if width != item['width']:
            item.update(first=None, slots=[], detail=f"图上宽度 {width:g} mm 与原厂 {item['width']:g} mm 不符，核对截面和朝向。")
        for slot in item['slots']:
            u, v = head + slot['x'], slot['y']
            slot['x'], slot['y'] = engine.world(d, u, v) if along_x else engine.world(d, v, u)
        result[d['id']] = item
    return result
