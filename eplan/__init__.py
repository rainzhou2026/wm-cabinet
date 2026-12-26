"""EPLAN 交接与 EPLAN Electric P8 2.9 SP1 (x64) 原生导入/导出。"""
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

SHEETS = ('电源', '驱动', '反馈', '外部接口')
EPLAN_DIR = Path(__file__).resolve().parent
STARTER = 'Eplan.EplApi.Starteru.dll'


def _adapter_dir():
    if getattr(sys, 'frozen', False):
        from importlib.metadata import version
        return Path(os.environ['LOCALAPPDATA']) / 'WMCabinet' / 'eplan' / version('wm-cabinet')
    return EPLAN_DIR / 'bin'


def _run(cmd, timeout, **kwargs):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8',
                              errors='replace', timeout=timeout,
                              creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0), **kwargs)
    except subprocess.TimeoutExpired as exc:
        raise ValueError(f'EPLAN 操作超过 {timeout} 秒，请检查本机许可及 EPLAN 待确认窗口') from exc


def build_adapter(platform_bin: str) -> dict:
    """只编译应用自带的适配器，引用本机安装的 EPLAN API。"""
    if sys.platform != 'win32':
        raise ValueError('编译适配器需要 Windows x64')
    platform_bin = platform_bin or detect_eplan29()['platformBin']
    if not platform_bin:
        raise ValueError('未检测到 EPLAN 2.9 SP1，请填写本机 Platform 的 Bin 目录')
    platform = Path(platform_bin)
    if not platform.is_absolute() or platform.drive.startswith('\\\\'):
        raise ValueError('请使用本机 Platform 的 Bin 目录绝对路径')
    refs = [platform / f'Eplan.EplApi.{name}u.dll'
            for name in ('Starter', 'AF', 'Base', 'System', 'DataModel', 'HEServices')]
    missing = [p.name for p in refs if not p.is_file()]
    if missing:
        raise ValueError('请检查 EPLAN Platform 2.9.4 的 Bin 目录，缺少 ' + '、'.join(missing))
    framework = Path(os.environ['SystemRoot']) / 'Microsoft.NET/Framework64/v4.0.30319'
    csc = framework / 'csc.exe'
    if not csc.is_file():
        raise ValueError('未找到 Windows .NET Framework 4.x x64 编译器')
    refs.extend([framework / 'WPF/WindowsBase.dll', framework / 'WPF/PresentationCore.dll'])
    target = _adapter_dir()
    target.mkdir(parents=True, exist_ok=True)
    # 先在独立目录编译，编译失败不覆盖已有适配器。
    with TemporaryDirectory(dir=target) as temp:
        exe = Path(temp) / 'CabinetAdapter.exe'
        cmd = [str(csc), '/nologo', '/codepage:65001', '/utf8output', '/platform:x64',
               '/target:exe', '/optimize+', f'/out:{exe}', '/r:System.dll', '/r:System.Core.dll',
               '/r:System.Web.Extensions.dll', *(f'/r:{p}' for p in refs), str(EPLAN_DIR / 'Adapter.cs')]
        result = _run(cmd, 90, cwd=temp)
        if result.returncode or not exe.is_file():
            raise ValueError('适配器编译失败，请核对 API 版本。' + (result.stdout or result.stderr).strip()[:230])
        starter = Path(temp) / STARTER
        shutil.copyfile(platform / STARTER, starter)
        starter.replace(target / STARTER)
        exe.replace(target / exe.name)
    return detect_eplan29()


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
        dx, dy = {0: (1, 0), 90: (0, 1), 180: (-1, 0), 270: (0, -1)}[angle]
        x += dx * pattern['offset']
        y += dy * pattern['offset']
        w = pattern['cut']
    return dict(id=d['id'], x=d['x'] + x, y=project['panel']['h'] - d['y'] - y,
                z=project['depth'] if d['face'] == 'door' else 0,
                angle=-angle, barLength=w if bar else None)


def detect_eplan29() -> dict:
    """探测本机 EPLAN Electric P8 2.9 SP1 (2.9.4 x64) 安装路径、模板与适配器状态。"""
    roots = [Path(r) for r in (
        r'D:\EPLAN',
        r'D:\Program Files\EPLAN',
        os.path.join(os.environ.get('ProgramFiles', r'C:\Program Files'), 'EPLAN'),
    )]
    variant_bin = ''
    platform_bin = ''
    data_root = ''
    templates = []
    for root in roots:
        if not root.is_dir():
            continue
        if not variant_bin:
            cand = root / 'Electric P8' / '2.9.4' / 'Bin'
            if (cand / 'W3u.exe').is_file():
                variant_bin = str(cand)
        if not platform_bin:
            cand = root / 'Platform' / '2.9.4' / 'Bin'
            if (cand / 'Eplan.EplApi.DataModelu.dll').is_file():
                platform_bin = str(cand)
        if not data_root and (root / 'Data').is_dir():
            data_root = str(root / 'Data')
            tpl_dir = root / 'Data' / '模板'
            if tpl_dir.is_dir():
                templates = [str(p) for p in sorted(tpl_dir.rglob('*.zw9'))[:20]]
    adapter_exe = _adapter_dir() / 'CabinetAdapter.exe'
    return dict(
        supportedVersion='EPLAN Electric P8 2.9 SP1 (2.9.4 x64)',
        platform=sys.platform,
        variantBin=variant_bin,
        platformBin=platform_bin,
        dataRoot=data_root,
        templates=templates,
        defaultTemplate=templates[0] if templates else '',
        adapterExe=str(adapter_exe),
        adapterReady=adapter_exe.is_file() and adapter_exe.with_name(STARTER).is_file(),
    )


def prepare(directory: Path, project: dict, analysis: dict) -> dict:
    """由保存接口传入已经校验过的工程和同版分析，目标目录由调用者按版本分配。"""
    status = '已生成交接任务 · 未生成原生工程'
    missing = [
        ('当前系统无法运行 EPLAN，需要 Windows x64 实机。' if sys.platform != 'win32'
         else '交接任务不调用 EPLAN。需要原生文件时，请在「EPLAN 2.9」中选择原生导出。'),
        '开发机与使用机分别核对 EPLAN 2.9 SP1 (2.9.4 x64) 版本、API 许可及签名。',
        '核对 .zw9 基础项目、部件库及端子图、连接清单、物料表的报表模板。',
        'Pro Panel 许可、布局空间、安装面、端点及布线路径网络需在目标机验证。',
    ]
    pages, pins, links, layout = [], {}, [], []
    audit = analysis.get('audit', {})
    matched = set(audit.get('devices', ())) | set(audit.get('boundaries', ()))
    cuts = None
    if audit.get('sites'):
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
    with (directory / 'job.json').open('x', encoding='utf-8') as stream:
        json.dump(job, stream, ensure_ascii=False, indent=2, allow_nan=False)
    return result


def _runtime(env, variant_bin):
    if sys.platform != 'win32':
        raise ValueError('当前非 Windows 环境，无法调用 EPLAN 2.9 SP1 原生适配器')
    vbin = variant_bin or env['variantBin']
    if not vbin or not (Path(vbin) / 'W3u.exe').is_file():
        raise ValueError('未找到 EPLAN 2.9 SP1 的 W3u.exe，请检查 Electric P8 产品目录')
    if not env['adapterReady']:
        raise ValueError('请先在「EPLAN 2.9」中点击「编译适配器」，并核对本机 Platform 目录')
    return env['adapterExe'], vbin


def export_native(
    directory: Path,
    project: dict,
    analysis: dict,
    *,
    variant_bin: str = '',
    template_zw9: str = '',
    macro_root: str = '',
    timeout: int = 180,
) -> dict:
    """生成 job.json 并调用 EPLAN 2.9 SP1 原生适配器导出 .elk / .zw1 工程。"""
    base = prepare(directory, project, analysis)
    env = detect_eplan29()
    tpl = template_zw9 or env['defaultTemplate']
    mroot = macro_root or str(directory.parent.parent)
    try:
        adapter, vbin = _runtime(env, variant_bin)
        if not tpl or Path(tpl).suffix.lower() != '.zw9' or not Path(tpl).is_file():
            raise ValueError('请检查 .zw9 基础项目模板路径')
        if not Path(mroot).is_dir():
            raise ValueError('请检查 .ema 窗口宏根目录')
        proc = _run([adapter, 'export', vbin, tpl, mroot, str(directory / 'job.json'), str(directory)], timeout)
        lines = proc.stdout.strip().splitlines()
        result = Path(lines[-1]).resolve() if lines else None
        root = directory.resolve()
        if not result or result.name != 'result.json' or not result.is_relative_to(root) or not result.is_file():
            raise ValueError('未收到 EPLAN 导出报告。' + proc.stderr.strip()[:240])
        report = json.loads(result.read_text(encoding='utf-8-sig'))
        base['files'].append(result.relative_to(root).as_posix())
        native_files = []
        for name in report.get('files', []):
            path = Path(name).resolve()
            if path.is_relative_to(result.parent) and path.suffix.lower() in ('.elk', '.zw1') and path.is_file():
                native_files.append(path.relative_to(root).as_posix())
    except (OSError, ValueError) as exc:
        base['status'] = '原生导出未完成 · 已保留交接任务'
        base['native'] = dict(ok=False, error=str(exc))
        base['missing'][0] = str(exc)
        return base

    # 退出码 3 仅代表三维布线未完成。失败时不要把中间产物列为可交付的工程。
    fail = report.get('failure') or {}
    ok = proc.returncode in (0, 3) and not fail and any(f.endswith('.zw1') for f in native_files)
    base['native'] = dict(ok=ok, exitCode=proc.returncode, report=report)
    if ok:
        base['status'] = report.get('status') or '已生成 EPLAN 工程和备份'
        base['files'].extend(native_files)
        base['missing'][0] = '跨电脑传递请使用 .zw1 备份，.elk 需保留同目录的配套工程数据。'
    else:
        base['status'] = '原生导出未完成 · 已保留交接任务和报告'
        error = fail.get('error') or proc.stderr.strip()[:240] or '未生成完整的 .zw1 备份'
        base['missing'][0] = f"【EPLAN 2.9 SP1】{fail.get('step', '导出')}　{error}"
    return base


def _parse_float(value):
    try:
        text = str(value or '').strip().lower().replace('mm2', '').replace('mm²', '').replace(',', '.').strip()
        val = float(text)
        return val if 0 < val <= 1000000 else None
    except (TypeError, ValueError):
        return None


def build_project_from_eplan(raw: dict) -> dict:
    """将 CabinetAdapter.exe import 输出的 JSON 转换为合法的 WM Cabinet 工程（自动布盘）。"""
    if '.' in __package__:
        from ..library import blank, uid
    else:
        from library import blank, uid

    p = blank()
    proj_name = str(raw.get('projectName') or '').strip()[:80] or 'EPLAN 导入工程'
    p['title'] = proj_name
    p['number'] = 'EPLAN-' + proj_name[:24]
    p['cabinet'] = 'EPLAN 2.9 SP1 导入柜'
    p['notes'] = f"由 EPLAN Electric P8 2.9 SP1 ({raw.get('eplanVersion', '')}) 导入。布局和器件尺寸为示意，需核对。"

    raw_devices = raw.get('devices') or []
    raw_wires = raw.get('wires') or []

    # 初始两排导轨，空间不足时增加导轨及线槽，避免把多台器件叠在同一位置。
    panel_w = max(600, 120 + len(raw_devices) * 45)
    panel_w = min(panel_w, 1200)
    panel_h = 600
    p['panel'] = dict(w=panel_w, h=panel_h)
    p['door'] = dict(w=panel_w, h=panel_h)

    def _dev(**kw):
        base = dict(
            id=uid(), tag='', name='', kind='custom', face='panel', circuit='驱动',
            x=0, y=0, w=50, h=80, d=60, rotation=0,
            brand='EPLAN', model='', order='', mount='导轨', supplier='',
            source='EPLAN 2.9 SP1', version='', modelFile='', macro='', macro3d='',
            confirmed=False, cutout=None, pins=[], holes=[],
        )
        base.update(kw)
        return base

    ducts = [
        _dev(tag='D1', name='上线槽', kind='duct', circuit='结构', mount='螺钉',
             x=40, y=50, w=panel_w - 80, h=40, d=60, brand='通用', model='40×60'),
        _dev(tag='D2', name='中线槽', kind='duct', circuit='结构', mount='螺钉',
             x=40, y=260, w=panel_w - 80, h=40, d=60, brand='通用', model='40×60'),
        _dev(tag='D3', name='下线槽', kind='duct', circuit='结构', mount='螺钉',
             x=40, y=470, w=panel_w - 80, h=40, d=60, brand='通用', model='40×60'),
    ]
    rails = [
        _dev(tag='R1', name='上导轨', kind='rail', circuit='结构', mount='螺钉',
             x=50, y=155, w=panel_w - 100, h=35, d=15, brand='通用', model='TS35'),
        _dev(tag='R2', name='下导轨', kind='rail', circuit='结构', mount='螺钉',
             x=50, y=365, w=panel_w - 100, h=35, d=15, brand='通用', model='TS35'),
    ]
    # 导入只提供端子和连线，示意布局用一条竖槽贯通所有横槽，避免跨排断路。
    used_tags = {str(item.get('tag') or '').strip().lstrip('-').upper() for item in raw_devices}
    vertical = _dev(tag=next(f'DV{i}' for i in range(1, len(used_tags)+2) if f'DV{i}' not in used_tags),
                    name='跨排竖槽', kind='duct', circuit='结构', mount='螺钉',
                    x=0, y=ducts[0]['y'], w=40, h=ducts[-1]['y']+40-ducts[0]['y'],
                    d=60, brand='通用', model='40×60')
    p['devices'] = ducts + [vertical] + rails

    pin_lookup = {}
    row_x = [60, 60]

    for idx, item in enumerate(raw_devices):
        tag = str(item.get('tag') or f'K{idx + 1}').strip().lstrip('-')
        kind = 'terminal' if item.get('kind') == 'terminal' else 'custom'
        sheet = str(item.get('sheet') or '驱动').strip()
        circuit = sheet if sheet in SHEETS else ('外部接口' if kind == 'terminal' else '驱动')
        raw_pins = item.get('pins') or []
        w_mm = max(36, min(180, len(raw_pins) * 10 + 16))
        h_mm = 70 if kind == 'terminal' else 90
        order = [1, 0] if kind == 'terminal' else [0, 1]
        order.extend(range(2, len(row_x)))
        row = next((i for i in order if row_x[i] + w_mm <= panel_w - 50), len(row_x))
        if row == len(row_x):
            row_x.append(60)
            p['devices'].extend([
                {**rails[1], 'id': uid(), 'tag': f'R{row + 1}', 'name': '导轨', 'y': 155 + row * 210},
                {**ducts[2], 'id': uid(), 'tag': f'D{row + 2}', 'name': '线槽', 'y': 260 + row * 210},
            ])
            p['panel']['h'] = p['door']['h'] = panel_h + (row - 1) * 210
            vertical['h'] += 210
        x_mm = row_x[row]
        y_mm = 120 + row * 210
        row_x[row] = x_mm + w_mm + 16

        pins = []
        n_pins = max(1, len(raw_pins))
        for p_idx, rp in enumerate(raw_pins):
            pid = uid()
            pno = str(rp.get('no') or '').strip()
            if not pno:
                continue
            layer = str(rp.get('layer') or '1').strip() or '1'
            side = str(rp.get('side') or '').strip()
            px = round(8 + (w_mm - 16) * (p_idx / max(1, n_pins - 1)), 2) if n_pins > 1 else round(w_mm / 2, 2)
            py = 6 if side == '内侧' or (p_idx % 2 == 0 and kind != 'terminal') else h_mm - 6
            pins.append(dict(
                id=pid, no=pno, layer=layer, side=side, role='通用',
                direction='双向', source='EPLAN 2.9 SP1',
                x=px, y=py, capacity=None,
            ))
            key = (tag.upper(), pno.upper(), layer, side)
            pin_lookup[key] = pid if key not in pin_lookup else None

        p['devices'].append(_dev(
            tag=tag,
            name=' '.join(str(item.get('description') or tag).split())[:60],
            kind=kind,
            face='panel',
            circuit=circuit,
            x=x_mm, y=y_mm, w=w_mm, h=h_mm, d=65,
            model=str(item.get('model') or item.get('partNr') or '')[:80],
            order=str(item.get('order') or '')[:80],
            version=f"EPLAN 页 {item.get('page', '')}",
            pins=pins,
        ))

    p['entry'] = dict(x=round(panel_w * .7), y=p['panel']['h'] - 20)
    for w_idx, rw in enumerate(raw_wires):
        f_tag = str(rw.get('fromTag') or '').strip().lstrip('-').upper()
        t_tag = str(rw.get('toTag') or '').strip().lstrip('-').upper()
        f_no = str(rw.get('fromPin') or '').strip().upper()
        t_no = str(rw.get('toPin') or '').strip().upper()
        f_layer = str(rw.get('fromLayer') or '1').strip() or '1'
        t_layer = str(rw.get('toLayer') or '1').strip() or '1'
        f_side = str(rw.get('fromSide') or '').strip()
        t_side = str(rw.get('toSide') or '').strip()

        src_id = pin_lookup.get((f_tag, f_no, f_layer, f_side)) or ''
        dst_id = pin_lookup.get((t_tag, t_no, t_layer, t_side)) or ''
        note = 'EPLAN 2.9 SP1 导入'
        if not src_id or not dst_id or src_id == dst_id:
            note += f' · 端点待核对 {f_tag}:{f_no}/{f_layer}{f_side} → {t_tag}:{t_no}/{t_layer}{t_side}'
            if src_id == dst_id:
                dst_id = ''
        p['wires'].append({
            'id': uid(),
            'no': str(rw.get('no') or f'W{w_idx + 1:03d}').strip()[:40],
            'from': src_id,
            'to': dst_id,
            'signal': '',
            'area': _parse_float(rw.get('area')),
            'color': str(rw.get('color') or '').strip()[:20],
            'material': str(rw.get('material') or '').strip()[:40],
            'bundle': '',
            'cable': '',
            'core': '',
            'stage': '柜内',
            'extraA': None,
            'extraB': None,
            'slack': 0,
            'via': [],
            'included': True,
            'confirmed': False,
            'locked': False,
            'lockPath': [],
            'note': note[:2048],
        })
    return p


def import_native(source_path: str, out_dir: Path, *, variant_bin: str = '', timeout: int = 180) -> dict:
    """调用 EPLAN 2.9 SP1 原生适配器读取 .elk / .zw1 并转为工作台工程。"""
    env = detect_eplan29()
    adapter, vbin = _runtime(env, variant_bin)
    src = Path(source_path)
    if not src.is_file() or src.suffix.lower() not in ('.elk', '.zw1'):
        raise ValueError('请提供有效的本地 .elk 或 .zw1 工程文件路径')

    out_dir.mkdir(parents=True, exist_ok=True)
    raw_file = out_dir / 'eplan_import_raw.json'
    cmd = [str(adapter), 'import', str(vbin), str(src), str(raw_file)]
    proc = _run(cmd, timeout)
    if not raw_file.is_file():
        raise ValueError(f'EPLAN 2.9 SP1 导入失败（退出码 {proc.returncode}）：{proc.stderr.strip() or proc.stdout.strip()}')
    raw = json.loads(raw_file.read_text(encoding='utf-8-sig'))
    if proc.returncode != 0 or raw.get('failure'):
        fail = raw.get('failure') or {}
        raise ValueError(f"EPLAN 2.9 SP1 导入失败（{fail.get('step', '执行阶段')}）：{fail.get('error', proc.stderr.strip())}")
    if not raw.get('devices'):
        raise ValueError('未从工程的多线原理图中读取到器件，请检查源工程')
    project = build_project_from_eplan(raw)
    return dict(project=project, report=raw, rawFile=str(raw_file))
