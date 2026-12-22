"""厂家器件增量库。完整型号及接点验证通过后才发布，其他型号保留资料查询入口。"""
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from contextvars import copy_context
from datetime import date
from io import BytesIO
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from threading import Lock
from urllib.error import HTTPError

from PIL import Image

if __package__:
    from . import appearance,hardware,manual_lookup,selection,oem_data,oem_rules
    from .front_pdf import _projector
else:
    import appearance,hardware,manual_lookup,selection,oem_data,oem_rules
    from front_pdf import _projector


def providers():
    if __package__:
        from . import oem_meanwell,oem_phoenix,oem_schneider,oem_tesys
    else:
        import oem_meanwell,oem_phoenix,oem_schneider,oem_tesys
    return oem_meanwell,oem_phoenix,oem_schneider,oem_data,oem_tesys


def _can_verify(provider,code):
    return hasattr(provider,'verify') and (provider is not oem_data or 'audit' in oem_data.profiles()[code])


def fetch(url):
    """厂家页面有时读到标题就够了，建库必须取完整规格、图片引用和图纸。"""
    return manual_lookup._fetch(url,full=True)


def _tag(code):
    if not re.fullmatch(r'[A-Z0-9][A-Z0-9-]{3,45}',code):
        raise ValueError('请核对原厂订货号')
    return 'oem-'+code.lower()


def _check_image(item,field,source):
    with Image.open(source) as image:
        w,h=image.size
        if image.format not in ('JPEG','PNG','WEBP') or min(w,h)<48 or w*h>25000000:
            raise ValueError('未取得可用原厂照片')
        image.load()
    crop=item.get('crop' if field=='image' else 'faceCrop')
    if crop:
        x,y,a,b=crop
        if min(x,y)<0 or min(a,b)<=0 or x+a>w or y+b>h:raise ValueError('照片取景超出图幅')
    if field=='faceImage':
        if not crop:raise ValueError('缺少操作面位置')
        return
    if item.get('panes'):
        last=0
        for pane in item['panes']:
            lo,hi=pane['span']
            if lo!=last or hi<=lo or any(not (0<=x<=w and 0<=y<=h) for x,y in pane['quad']):
                raise ValueError('接线面投影坐标与原图不符')
            _projector(pane['quad'])
            last=hi
        if last!=1:raise ValueError('接线面投影不完整')
    elif not crop:raise ValueError('未标定正视范围')


def validate(item,files):
    for field in ('order','model','name','kind','brand','group','tag','mount','dimensionSource',
                  'author','license','electrical','view','image','profile'):
        if not isinstance(item.get(field),str) or not item[field].strip():raise ValueError('厂家字段缺失 · '+field)
    if not all(manual_lookup._allowed(item[k]) for k in ('doc','url','manual','imageUrl','faceUrl','dimensionUrl')
               if k in ('doc','url') or item.get(k)):
        raise ValueError('缺少可核实的原厂资料链接')
    if len(item['size'])!=3 or not all(0<x<=2000 for x in item['size']):raise ValueError('安装尺寸不完整')
    pins={}
    for y,labels,positions in item['rows']:
        if not positions or len(positions)!=len(labels):raise ValueError('接点必须逐孔标定')
        for label,x in zip(labels,positions):
            no,role=label.split('/',1)
            if not (no and role and no not in pins and 0<=x<=1 and 0<=y<=1 and (x,y) not in pins.values()):
                raise ValueError('端号或位置冲突')
            pins[no]=(x,y)
    fmt=item['profile']
    expected={'pilot-ac':['X1','X2'],'pilot':['X1','X2'],'button-no':['3','4'],'button-nc':['1','2'],'feed-through':['A','B']}
    if fmt in ('plc','servo','breaker','relay','motor','contactor'):
        if not item.get('evidence') or not item.get('facts') or not pins:raise ValueError('需核对厂家证明和接点数据')
        if fmt=='plc' and len(pins)<sum(item['facts'][k] for k in ('di','do','ai')):raise ValueError('PLC 接点不完整')
        if fmt=='servo' and (not item.get('holes') or not item['facts'].get('power_w')):raise ValueError('驱动安装孔或功率缺失')
        if fmt=='breaker' and len(pins)!=2*item['facts']['poles']:raise ValueError('断路器极数与引脚数量不符')
        if fmt=='contactor' and not {'1L1','2T1','3L2','4T2','5L3','6T3','A1','A2','13','14','21','22'}==pins.keys():raise ValueError('接触器端子不完整')
        if fmt=='relay' and not {'A1','A2'}<=pins.keys():raise ValueError('未核实继电器线圈端子')
        expected[fmt]=list(pins)
    if fmt=='dc-supply':
        ports=item['ports']
        if (any(len(ports[p])!=1 for p in ('L','N')) or len(ports['PE'])>1
                or not all(1<=len(ports[p])<=3 for p in ('+','-'))):
            raise ValueError('电源接口与接线规则不匹配')
        expected[fmt]=[n for k in ('L','N','PE','+','-') for n in ports[k]]
        if not all(item['facts'][k]>0 for k in ('output_v','current_a')):raise ValueError('缺少额定输出')
    if fmt not in expected or sorted(pins)!=sorted(expected[fmt]):raise ValueError('端子表与电气功能不一致')
    views=['image']
    if fmt in ('pilot','pilot-ac','button-no','button-nc'):
        if item.get('face')!='door' or not item.get('holes'):raise ValueError('缺少安装孔位')
        for hole in item['holes']:
            if not (0<hole['x']<item['size'][0] and 0<hole['y']<item['size'][1] and hole['d']>0):
                raise ValueError('柜门孔位超出器件外框')
        if fmt=='pilot' and (item['facts']['output_v']!=24 or item['facts']['current_ma']<=0):
            raise ValueError('指示灯电压或电流不匹配')
        if fmt=='pilot-ac' and (item['facts']['input_v'] not in (110,230) or item['facts']['current_ma']<=0):
            raise ValueError('交流指示灯参数不匹配')
        views.append('faceImage')
    if not files or set(files)-{item[k] for k in views}:raise ValueError('缺少对应的产品照片')
    for key in views:
        name=item[key]
        if not re.fullmatch(r'[A-Za-z0-9_-]+\.(?:jpg|jpeg|png|webp)',name,re.I):raise ValueError('照片名称无效')
        _check_image(item,key,BytesIO(files[name]) if name in files else appearance.WEB/'products'/name)
    return len(pins)


class Registry:
    def __init__(self,home):
        self.root=Path(home)/'catalog'
        self.entries={}
        self.checks={}
        self.version=object()
        self._guard=Lock()
        self._locks={}
        if self.root.is_symlink():return
        for path in sorted(self.root.glob('oem-*/record.json')):
            try:
                if path.is_symlink() or path.parent.is_symlink():continue
                item=json.loads(path.read_text(encoding='utf-8'))
                key=_tag(item['order'])
                if (path.parent.name!=key or item['localKey']!=key
                        or any(not re.fullmatch(r'[a-zA-Z0-9_-]+\.(?:jpg|jpeg|png|webp)',f,re.I)
                               or (path.parent/f).is_symlink() or not (path.parent/f).is_file()
                               for f in item['storedImages'])):continue
                files={f:(path.parent/f).read_bytes() for f in item['storedImages']}
                if validate(item,files)!=item['pointCount']:continue
                self.entries[key]=item
            except (OSError,KeyError,TypeError,ValueError,IndexError,ArithmeticError,AttributeError):
                continue
        # 已有目录（含随程序提供的器件）只增补核对记录，原端子和图片保持不动。
        folder=self.root/'checks'
        if folder.is_symlink():return
        for path in folder.glob('oem-*.json'):
            try:
                if path.is_symlink():continue
                check=json.loads(path.read_text(encoding='utf-8'))
                code,=check['rule']['orders']
                if path.stem==_tag(code):self.checks[code]=check
            except (OSError,KeyError,TypeError,ValueError):
                continue

    @contextmanager
    def bind(self):
        token=appearance.active_library.set(self)
        try:yield
        finally:appearance.active_library.reset(token)

    def image(self,key,name):
        item=self.entries.get(key)
        if not item or name not in item['storedImages']:return None
        path=self.root/key/name
        if path.is_file() and path.resolve().parent==self.root/key:return path

    def _publish(self,code,item,files):
        order=item['order']
        if hardware.clean(code) not in {hardware.clean(v) for v in [order,item['model'],*item.get('aliases',[])]}:
            raise ValueError('厂家返回的型号与检索值不一致')
        key=_tag(order)
        if item.get('manualIssue'):raise ValueError(item['manualIssue'])
        if 'audit' in item and not oem_rules.matches(item,item.get('manualCheck')):
            raise ValueError('原厂手册核对记录与器件档案不一致')
        count=validate(item,files)
        item.update(localKey=key,collected=date.today().isoformat(),storedImages=sorted(files),pointCount=count)
        item.setdefault('crop',None)
        with self._guard:
            if key in self.entries:return key
            self.root.mkdir(exist_ok=True)
            if self.root.is_symlink():raise ValueError('增量库路径不应为符号链接')
            # 在同一文件系统内一次发布一款，读图线程始终能取得完整档案。
            with TemporaryDirectory(prefix='.import-',dir=self.root) as tmp:
                dest=Path(tmp)/key
                dest.mkdir()
                for name,data in files.items():(dest/name).write_bytes(data)
                (dest/'record.json').write_text(json.dumps(item,ensure_ascii=False,allow_nan=False,indent=2),encoding='utf-8')
                dest.rename(self.root/key)
            self.entries={**self.entries,key:item}
            self.version=object()
        return key

    def _supplement(self,item,provider,read):
        code=item['order']
        current=provider.verify(code,read)
        if current.get('manualIssue'):raise ValueError(current['manualIssue'])
        check=current.get('manualCheck')
        if not oem_rules.matches(item,check):
            raise ValueError('新查手册的端子、尺寸、图片或规格与现有档案不一致')
        if hasattr(provider,'check_local') and not item.get('facts'):
            provider.check_local(item,current)
        with self._guard:
            folder=self.root/'checks'
            if self.root.is_symlink() or folder.is_symlink():raise ValueError('核对记录路径不应为符号链接')
            folder.mkdir(parents=True,exist_ok=True)
            path=folder/(_tag(code)+'.json')
            with TemporaryDirectory(prefix='.manual-',dir=folder) as tmp:
                target=Path(tmp)/path.name
                target.write_text(json.dumps(check,ensure_ascii=False,allow_nan=False,indent=2),encoding='utf-8')
                target.replace(path)
            self.checks={**self.checks,code:check}
            self.version=object()

    def acquire(self,code,read=None):
        if appearance.active_library.get() is not self:
            with self.bind():return self.acquire(code,read)
        known=hardware.identity(code)
        if known:code=hardware.catalog()[known].get('order') or code
        provider=next((a for a in providers() if a.supports(code)),None)
        if known and not _can_verify(provider,code):
            return dict(code=code,key=known,status='existing')
        if not provider:
            ref=manual_lookup.lookup(code)
            reason='尚无该系列的端子及接线面标定'
            if ref['verified']:reason='已查到原厂型号，'+reason
            elif ref['status']=='unsupported':reason='未找到该完整型号的原厂资料渠道'
            else:reason=ref['evidence']
            return dict(code=code,status='pending',reason=reason,reference=ref)
        with self._guard:
            gate=self._locks.setdefault(code,Lock())
        with gate:
            known=hardware.identity(code)
            try:
                if known:
                    if __package__:from . import manual_audit
                    else:import manual_audit
                    item=hardware.catalog()[known]
                    record=dict(code=code,key=known,status='existing')
                    if code in manual_audit.approved():return record
                    if getattr(provider,'check_local',None) and item.get('facts'):
                        try:provider.check_local(item,item)
                        except (OSError,ValueError) as exc:
                            return dict(record,reason='已有器件，无法补核 · '+str(exc))
                    self._supplement(item,provider,read or fetch)
                    return dict(record,checked=True)
                item,files=provider.discover(code,read or fetch)
                key=self._publish(code,item,files)
                return dict(code=code,key=key,status='added')
            except HTTPError as error:
                reason=f'厂家资料请求未成功（HTTP {error.code}），可重试'
            except (TimeoutError,OSError):
                reason='原厂网站暂不可用或照片无法读取，可重试'
            except ValueError as error:
                reason=str(error)[:160]
            except (AttributeError,KeyError,TypeError,IndexError,ArithmeticError):
                reason='原厂资料格式发生变化，需复核端子或图片坐标'
            record=dict(code=code,status='pending',reason=reason)
            if known:record['key']=known
            return record

    def enrich(self,body):
        if appearance.active_library.get() is not self:
            with self.bind():return self.enrich(body)
        raw,stock,req=[body.get(k,'') for k in ('model','stock','requirement')]
        if any(not isinstance(v,str) or len(v)>16000 for v in (raw,stock,req)):raise ValueError('请检查型号和需求')
        codes=[hardware._lookup_code(raw)] if raw.strip() else []
        codes.extend(i['code'] for i in hardware.inventory(stock)[0])
        text=hardware.clean(req)
        codes.extend(selection.PART_CODE.findall(text))
        codes.extend(oem_data.mentioned(text))
        if __package__:from . import servo_panel
        else:import servo_panel
        if servo_panel.matches(text):
            codes.extend(servo_panel.required(servo_panel.recipe(text)))
        for color,code in selection.LAMPS.items():
            if re.search(color+'色?(?:指示)?灯',text):codes.append(code.upper())
        for n,color in enumerate('白黑绿红黄蓝',1):
            if re.search(color+'色?(?:启动|常开)(?:按钮|按键)',text):codes.append(f'XB5AA{n}1')
            if re.search(color+'色?(?:停止|常闭)(?:按钮|按键)',text):codes.append(f'XB5AA{n}2')
            if re.search(color+'色?按钮',text):codes.append('XB5AA42' if color=='红' else f'XB5AA{n}1')
        jobs=[]
        sources=providers()
        for code in dict.fromkeys(codes):
            code=hardware._lookup_code(code)
            code=oem_data.resolve(code) or code
            contact=sources[1].resolve(code)
            if contact:code=contact[1]
            if code in jobs:continue
            known=hardware.identity(code)
            if raw or not known or known in self.entries or any(a.supports(code) and _can_verify(a,code) for a in sources):
                jobs.append(code)
        if not jobs:return dict(records=[],products={},parts=[])
        # 同批多个型号常共享一份系列手册，按原始地址只读一次。
        responses={}
        def read(url):
            from concurrent.futures import Future
            own=Future()
            with self._guard:task=responses.setdefault(url,own)
            if task is own:
                try:task.set_result(fetch(url))
                except Exception as exc:task.set_exception(exc)
            return task.result()
        with ThreadPoolExecutor(max_workers=3) as pool:
            tasks=[pool.submit(copy_context().run,self.acquire,code,read) for code in jobs]
            result=[f.result() for f in tasks]
        keys={r['key'] for r in result if r.get('key') in self.entries}
        return dict(records=result,products={k:self.entries[k] for k in keys},parts=appearance.catalog_parts(keys) if keys else [])
