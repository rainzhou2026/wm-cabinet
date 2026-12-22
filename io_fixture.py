"""Opta Lite 与 D1608S 数字量回读柜，工程边界为现场受保护的直流进线。"""
from copy import deepcopy

if __package__:
    from . import appearance, library
else:
    import appearance
    import library


def _mounting():
    parts = []
    for i, y in enumerate((70, 190, 310), 1):
        rail = library.rail(f'R{i}', y - 17.5)
        rail.update(x=36, w=248, d=7.5, model='DIN 35 × 7.5 mm')
        parts.append(rail)
    for i, x in enumerate((20, 300), 1):
        parts.append(library.duct(f'D{i}', x - 12, 26, 24, 329))
    for i, (y, h) in enumerate(((26, 16), (119, 36), (261, 36), (355, 22)), 3):
        parts.append(library.duct(f'D{i}', 20, y - h / 2, 280, h))
    for part in parts:
        if part['kind'] == 'duct':
            part['model'] = f"配线槽 {min(part['w'], part['h'])} × {part['d']} mm"
        part.update(brand='通用', order='', source='按安装板布置预留截面和长度，订货型号与安装孔待核对')
    return parts


def _boundary():
    j = library.device('custom', 'J0', '现场进线分界', 54, 3, 212, 11, 1, [
        ('F2', 6, 11, '受保护 EMR +24 V'), ('F1', 46, 11, '受保护 PLC +24 V'),
        ('M', 86, 11, '公共 0 V'), ('FE', 126, 11, '独立功能地'),
        ('F3', 206, 11, '受保护 SSR +24 V')], mount='进线分界')
    j.update(boundary=True, brand='外部接口', model='进线边界', order='接口', supplier='现场自备',
             circuit='进线', source='24 V SELV 外部限流供电，F1、F2、F3 分支在柜外熔断保护。FE 与 M 分开。')
    for pin in j['pins']:
        pin['source'] = f"现场分界 {pin['no']} · {pin['role']} · {j['source']}"
    return j


def _clone(part):
    instance = deepcopy(part)
    instance['id'] = library.uid()
    for pin in instance['pins']:
        pin['id'] = library.uid()
    return instance


def opta_sample():
    p = library.blank()
    p.update(fixture="opta-io", number='OPTA-IO', title='24 V 数字量回读柜', cabinet='C01',
             panel=dict(w=320, h=380), door=dict(w=320, h=380), depth=160,
             hinge=dict(y=310, length=160), entry=dict(x=160, y=3))
    p['rules']['models'] = ['', '']
    parts = _mounting()
    p['devices'] = parts + [_boundary()]
    p['library'] = [_clone(d) for d in parts if d['tag'] in ('R1', 'D1', 'D3', 'D4', 'D6')]
    catalog = {d['catalogId']: d for d in appearance.catalog_parts()}

    def place(tag, key, x, y, circuit):
        template = catalog[key]
        if not any(d.get('catalogId') == key for d in p['library']):
            if key == 'opta-03':
                reference = ('Opta Lite 第 6–7、10、13–14 页，AUX 与 A2 侧接 · '
                             'https://docs.arduino.cc/resources/datasheets/AFX00001-AFX00002-AFX00003-datasheet.pdf')
            elif key == 'opta-variants':
                reference = 'D1608S 第 5–10、12 页，Q+ 接受保护的正电源，Q− 接输入，AUX 不供电'
            else:
                reference = '每块 6 孔同电位，工程孔号按正视上排 1–3、下排 4–6 从左到右'
            item = appearance.product(template)
            basis = f"{reference} · 孔位坐标按正视图标定 · {item['doc']}"
            template.update(tag=tag, source=item['dimensionSource'] + ' · ' + basis)
            for pin in template['pins']:
                pin.update(capacity=1, source=f"{pin['no']} · {pin['role']} · 本柜每孔一线 · {basis}")
            p['library'].append(template)
        d = _clone(template)
        d.update(tag=tag, x=x-d['w']/2, y=y-d['h']/2, circuit=circuit)
        p['devices'].append(d)

    place('A1', 'opta-03', 125, 190, '主控制器')
    place('A2', 'opta-variants', 195, 190, '数字量扩展')
    place('X1', 'ptfix-rd', 76, 70, '模块 +24 V')
    place('X2', 'ptfix-bu', 110, 70, '公共 0 V')
    place('X3', 'ptfix-rd', 65, 310, '机械触点 +24 V')
    place('X4', 'ptfix-rd', 252, 70, '固态输出 1–4 供电')
    place('X5', 'ptfix-rd', 252, 310, '固态输出 5–8 供电')
    for i, (x, y) in enumerate(((160.5, 70), (194, 70), (144, 310), (178, 310)), 1):
        place(f'X{i+5}', 'ptfix-gy', x, y, f'机械触点 {i} 回读')

    pins = {d['tag'] + ':' + t['no']: t for d in p['devices'] for t in d['pins']}
    wires = p['wires']

    def wire(group, a, b, signal, color='红色'):
        wires.append(dict(id=library.uid(), no=f'W{len(wires)+1:03}', group=group,
                          **{'from': pins[a]['id']}, to=pins[b]['id'], signal=signal,
                          color=color, area=0.75, material='多股铜线', bundle=group.upper(),
                          cable='', core='', note='', stage='柜内装配', extraA=20, extraB=20,
                          slack=0, included=False, confirmed=False, locked=False, via=[], lockPath=[]))

    wire('power', 'J0:F1', 'X1:2', 'PLC +24 V')
    wire('power', 'J0:M', 'X2:2', '公共 0 V', '蓝色')
    wire('power', 'J0:F2', 'X3:4', 'EMR +24 V')
    wire('power', 'J0:F3', 'X4:2', 'SSR +24 V')
    wire('power', 'J0:FE', 'A1:FE', '功能地 FE', '粉色')
    for tag, n in (('A1', 4), ('A2', 6)):
        wire('power', f'X1:{n}', f'{tag}:+1', f'{tag} +24 V')
        wire('power', f'X2:{n}', f'{tag}:-1', f'{tag} 0 V', '蓝色')
    wire('power', 'X4:6', 'X5:3', 'SSR +24 V 跳线')

    # 每个机械触点驱动四个并联输入，24 V 下合计约 16.48 mA，超过 12.5 mA 最低负载。
    # 将同侧输入尽量送入相邻水平槽。X8 的 I9、I10 与 I11、I12 分列 A2 上下两排。
    branches = ((2, 4, 5, 6), (2, 4, 5, 6), (5, 6, 2, 3), (2, 3, 5, 6))
    for i, feed in enumerate((1, 2, 3, 6), 1):
        block = f'X{i+5}'
        wire('emr', f'X3:{feed}', f'A1:Q{i}a', f'EMR{i} +24 V')
        wire('emr', f'A1:Q{i}b', f'{block}:1', f'EMR{i} 常开', '橙色')
        for channel, hole in enumerate(branches[i-1], 4 * i - 3):
            wire('emr', f'{block}:{hole}', f'A2:I{channel}', f'EMR{i} 回读 I{channel}', '橙色')

    # 固态继电器是有极性的串联开关，负端送至输入，公共回路由模块 0 V 闭合。
    for i, feed in enumerate((4, 5, 1, 3, 1, 2, 4, 5), 1):
        block = 'X4' if i <= 4 else 'X5'
        wire('ssr', f'{block}:{feed}', f'A2:Q{i}+', f'SSR{i} +24 V')
        wire('ssr', f'A2:Q{i}-', f'A1:I{i}', f'SSR{i} 回读 I{i}', '紫色')

    used = {w[side] for w in wires for side in ('from', 'to')}
    for pin in pins.values():
        if pin['id'] not in used:
            pin['role'] = '备用'
    if __package__:from .circuits import bind
    else:from circuits import bind
    return bind(p)
