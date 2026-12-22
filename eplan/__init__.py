"""离线交接。始终保存工作台的完整版本，不在设计端调用 Windows 或生成 EPLAN 文件。"""
import json
import sys
from pathlib import Path

SHEETS = ('电源', '驱动', '反馈', '外部接口')


def _sheet(d):
    if d['kind'] in ('rail', 'duct'):
        return None
    if d['circuit'] in SHEETS:
        return d['circuit']
    if d['kind'] == 'power':
        return '电源'
    if d['kind'] in ('terminal', 'lamp') or d['face'] == 'field':
        return '外部接口'
    return '驱动'


def _placement(project, d, pattern=None):
    """约定宏抓点为未旋转包络左上角。Pro Panel 布局的 Y 轴向上，Z 指向柜门。"""
    w, h, angle = d['w'], d['h'], d['rotation']
    bar = d['kind'] in ('rail', 'duct')
    if bar and w < h:  # 条料宏以水平向右为基准
        w, h, angle = h, w, (angle + 90) % 360
    x, y = {0: (0, 0), 90: (h, 0), 180: (w, h), 270: (0, w)}[angle]
    if bar and pattern:
        # 旋转中心仍取原工程的切头，沿条料宏的长度方向平移至成品切头。
        dx, dy = {0: (1, 0), 90: (0, 1), 180: (-1, 0), 270: (0, -1)}[angle]
        x += dx * pattern['offset']
        y += dy * pattern['offset']
        w = pattern['cut']
    return dict(id=d['id'], x=d['x'] + x, y=project['panel']['h'] - d['y'] - y,
                z=project['depth'] if d['face'] == 'door' else 0,
                angle=-angle, barLength=w if bar else None)


def prepare(directory: Path, project: dict, analysis: dict) -> dict:
    """由保存接口传入已经校验过的工程和同版分析，目标目录由调用者按版本分配。"""
    status = '待 Windows 实测 · 未生成原生工程'
    missing = [
        ('当前系统无法运行 EPLAN，需要 Windows x64 实机。' if sys.platform != 'win32'
         else '尚未调用 Windows 适配器，请先运行 eplan/Probe.ps1。'),
        '开发机与使用机分别核对 EPLAN 版本、API 开发许可、运行许可及签名。',
        '核对 .zw9 基础项目、部件库及端子图、连接清单、物料表的报表模板。',
        'Pro Panel 许可、布局空间、安装面、端点及布线路径网络需在目标机验证。',
    ]
    pages, pins, links, layout = [], {}, [], []
    audit = analysis.get('audit', {})
    matched = set(audit.get('devices', ())) | set(audit.get('boundaries', ()))
    cuts = None
    if audit.get('sites'):
        # 现场项目和关联器件冲突的裁线判据与工作台导出的裁线表共用。
        if '.' in __package__:
            from ..production import _Index
        else:
            from production import _Index
        cuts = _Index(project, analysis)
    groups = {title: [] for title in SHEETS}
    for d in project['devices']:
        title = _sheet(d)
        if title:
            groups[title].append(d)
        need = []
        if title:
            if not d['macro'].lower().endswith('.ema'):
                need.append('缺 .ema 原理图宏')
            if not d['pins']:
                need.append('缺接点定义')
            if not d['confirmed'] and d['id'] not in matched:
                need.append('型号及端点待核实')
        if d['face'] != 'field' and not d.get('disabled'):
            layout.append(_placement(project, d, audit.get('patterns', {}).get(d['id'])))
            if not d['macro3d'].lower().endswith('.ema'):
                need.append('缺 .ema 三维宏')
        if not d['order']:
            need.append('缺订货号')
        if need:
            pin_names = '、'.join(t['no'] + t['side'] for t in d['pins'])
            label = f"{d['tag']} {d['model'] or '型号待核实'}"
            if pin_names:
                label += f'（{pin_names}）'
            missing.append(f"【{title or '柜内布局'}】{label}　{'，'.join(need)}")
    # 图纸坐标是窗口宏插入点，与安装板或柜门坐标分离。超过 8 个器件时续页。
    for sheet, devices in groups.items():
        for start in range(0, len(devices), 8):
            page = dict(name=sheet, number=str(len(pages) + 1), slots=[])
            pages.append(page)
            for n, d in enumerate(devices[start:start+8]):
                page['slots'].append(dict(id=d['id'], x=50 + 90 * (n % 4), y=200 - 110 * (n // 4)))
                for pin in d['pins']:
                    pins[pin['id']] = dict(deviceId=d['id'], tag=d['tag'], no=pin['no'],
                                           layer=pin['layer'], side=pin['side'], role=pin['role'],
                                           page=page['number'], sheet=sheet)
    if not pages:
        missing.append('没有可放置到电气原理图的器件。')
    for w in project['wires']:
        a, b = pins.get(w['from']), pins.get(w['to'])
        pages_used = list(dict.fromkeys(t['page'] for t in (a, b) if t))
        if not a or not b:
            missing.append(f"{w['no']} 缺端点映射　" + '、'.join(
                w[k] for k in ('from', 'to') if w[k] not in pins))
        elif len(pages_used) > 1:
            missing.append(f"{w['no']} {a['sheet']} → {b['sheet']}　核对宏内跨页中断点。")
        route = analysis['routes'].get(w['id'], {})
        cut = route.get('cut')
        if (cuts is not None and not cuts.can_cut(w)) or w['material'] == '原厂预制线':
            cut = None
        links.append(dict(id=w['id'], no=w['no'], source=w['from'], target=w['to'],
                          pages=pages_used, workbenchMm=route.get('length'), cutMm=cut,
                          nativeMm=None, nativeStatus='未调用 Pro Panel'))
    for issue in analysis['issues']:
        if issue['level'] == '冲突':
            missing.append(f"{issue['id']}　{issue['reason']}")
        elif issue.get('site'):
            missing.append(f"现场核对　{issue['reason']}　{issue['basis']}")
    result = dict(status=status, missing=missing, files=['job.json'])
    job = dict(jobVersion=1, mode='M3', project=project, analysis=analysis, pages=pages,
               endpoints=pins, links=links, layout=layout, preflight=result)
    # 不处理工程内提供的路径，宏文件在目标机的授权目录中按相对路径核对。
    with (directory / 'job.json').open('x', encoding='utf-8') as stream:
        json.dump(job, stream, ensure_ascii=False, indent=2, allow_nan=False)
    return result
