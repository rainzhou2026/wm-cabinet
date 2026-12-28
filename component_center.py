"""导入候选仅在内存中暂存。用户确认后原子更新共享器件库，工程内实例保持独立。"""
import json
import os
import re
import threading
import time
from pathlib import Path

if __package__:
    from . import appearance,hardware,manual_lookup,oem_store,oem_data,component_readers as readers
    from .component_readers import clean,numeric
    from .library import uid,device
else:
    import appearance,hardware,manual_lookup,oem_store,oem_data,component_readers as readers
    from component_readers import clean,numeric
    from library import uid,device

KINDS={'custom':'K','board':'A','power':'G','drive':'U','terminal':'X','lamp':'H','motor':'M','rail':'R','duct':'D'}
TEXT=('brand','model','name','order','mount','supplier','specs','terminals','source','kind','face','tag')
EDITABLE=TEXT+('w','h','d')
RECORD_LIMIT=500
ATTACHMENTS={'photoFile':'jpg','modelFile':'stl','macro':'ema','macro3d':'ema'}


def _identity(row):
    return tuple(re.sub(r'\s+','',row.get(k,'')).upper() for k in ('brand','model','order'))


def _known(model):
    key=hardware.identity(model)
    if not key:return {}
    part=next(iter(appearance.catalog_parts([key])),None)
    if not part:return {}
    item=hardware.catalog()[key]
    part['specs']=' · '.join(f'{k} = {v}' for k,v in item.get('facts',{}).items() if type(v) in (str,float,int))[:680]
    part['evidence']=part['source']
    return part


def _plc_matches(query,brand=''):
    """仅匹配本地西门子 CPU 档案。系列名可列出候选，不能据此替用户确定订货号。"""
    def norm(s):
        return re.sub(r'[\s./_-]+','',hardware.clean(s))
    value=norm(query)
    if brand and not re.search('SIEMENS|西门子',norm(brand)):return []
    if not re.search(r'西门子|SIEMENS|SIMATIC|6ES7|S7\d|(?:CPU)?1[25]\d\d|LOGO',value+norm(brand)):
        return []
    key=re.sub(r'西门子|SIEMENS|SIMATIC|PLC|可编程控制器','',value)
    matches=[]
    records=[(k,v) for k,v in appearance.catalog().items()
             if 'SIEMENS' in norm(v['brand']) and re.search(r'CPU|LOGO',v['model'],re.I)]
    found={v['order'] for _,v in records}
    records.extend((None,v) for v in oem_data.profiles().values()
                   if v.get('profile')=='plc' and v['order'] not in found and 'SIEMENS' in norm(v['brand']))
    for catalog_id,item in records:
        model,order=item['model'],item['order']
        labels=[norm(v) for v in (model,order,*item.get('aliases',[])) if v]
        if key and not any(key in label or key in label.replace('CPU','') for label in labels):continue
        if catalog_id:
            row=_known(order or model)
        else:
            w,h,d=item['size']
            pins=[]
            for y,names,positions in item['rows']:
                for i,label in enumerate(names):
                    no,role=label.split('/',1)
                    x=positions[i] if positions else (i+.5)/len(names)
                    pins.append(dict(no=no,role=role,layer='1',side='内侧',direction='上' if y<.5 else '下',
                                     x=round(x*w,3),y=round(y*h,3),source='本机资料，端子位置示意'))
            row=dict(brand=item['brand'],model=model,order=order,name=item['name'],mount=item['mount'],
                     w=w,h=h,d=d,pins=pins,source=item.get('doc') or item.get('dimensionSource','本机资料'))
        if not row:continue
        row.update(provider='西门子 PLC · 本机档案',kind='board',tag='A1',
                   note='请核对完整型号与电源、输出类型。端子位置为示意。' if row.get('pins') else
                        '仅有外形资料，端子和订货号请对照实物补充。')
        matches.append(row)
    return sorted(matches,key=lambda v:v['model'])


def _lookup(brand,code):
    if not code:raise ValueError('请输入完整型号或订货号')
    plc=_plc_matches(code,brand)
    if len(plc)==1:return plc[0]
    if plc:raise ValueError('该系列有多个型号，请用搜索结果选择具体 CPU')
    known=_known(code)
    if known:
        if brand and brand.casefold() not in known['brand'].casefold():
            known['note']='该型号已在本机资料库中找到，请确认厂家名称与输入品牌一致。'
        return known
    row=dict(brand=brand,model=code,source='型号检索')
    canonical=hardware._lookup_code(code)
    if re.fullmatch(r'6ES7[A-Z0-9-]{5,24}',canonical):
        row.update(brand=brand or '西门子 Siemens',order=canonical,kind='board',tag='A1')
    if __package__:from .component_search import manufacturer
    else:from component_search import manufacturer
    try:
        match=manufacturer(canonical)
        if match:return match[0]
    except (ValueError,OSError):
        pass
    provider=next((p for p in oem_store.providers() if p.supports(canonical)),None)
    if provider:
        try:
            item,files=provider.discover(canonical,oem_store.fetch)
            if hardware.clean(canonical) not in {hardware.clean(v) for v in [item['order'],item['model'],*item.get('aliases',[])]}:
                raise ValueError('厂家返回型号不一致')
            oem_store.validate(item,files)
            w,h,d=item['size']
            row.update({k:item.get(k,'') for k in ('model','brand','name','order','kind','mount')})
            row.update(w=w,h=h,d=d,source=item.get('doc') or item.get('url') or '厂家资料',evidence=item.get('dimensionSource',''))
            row['pins']=[]
            for y,labels,positions in item['rows']:
                for i,label in enumerate(labels):
                    no,role=label.split('/',1)
                    x=positions[i] if positions else (i+.5)/len(labels)
                    row['pins'].append(dict(no=no,role=role,x=round(w*x,3),y=round(h*y,3),layer='1',side=''))
            row['note']='匹配到厂家资料，请核对尺寸及接点。'
            return row
        except (ValueError,OSError,KeyError,TypeError,IndexError):
            row['note']='未能取得完整厂家数据，请上传规格书补充。'
    ref=manual_lookup.lookup(canonical)
    row['source']=ref.get('url') or '型号检索'
    row['evidence']=ref.get('evidence','')
    if ref.get('verified'):
        row.update(brand=ref['brand'] or brand,name=ref['title'],specs=clean(ref.get('facts') or '',600))
        if row.get('order','').startswith('6ES7'):
            row.update({k:ref['facts'][k] for k in 'whd' if k in ref['facts']})
    else:row['note']=row.get('note') or '暂无完整匹配，保留输入内容供手动核对。'
    return row


def _read(ext,data,filename):
    if ext in ('xls','xlsx'):return readers.excel_rows(data,ext)
    if ext=='edz':return readers.edz_rows(data)
    if ext in ('dxf','dwg','stp','step'):
        return [dict(readers.geometry(data,ext),name=Path(filename).stem)]
    if ext in ('jpg','jpeg','png','webp','pdf'):
        if ext=='pdf':
            text,summary=readers.pdf_text(data)
            photo=None
        else:
            text,photo=readers.photo_text(data)
            summary='本机文字识别，请核对字母、数字和连字符'
        if not text.strip():raise ValueError('没有识别到文字，请换用清晰铭牌或可检索的说明书')
        raw=readers.from_text(text)
        row=_known(raw.get('order') or raw.get('model') or '')
        if row and raw.get('model') and hardware.identity(raw['model'])!=row.get('catalogId'):
            row={}
        if row:
            raw['note']='已匹配本机资料库，请对照原文核对型号及参数。'
            for k in ('model','brand','order'):raw.pop(k,None)
        row.update({k:v for k,v in raw.items() if v})
        row['source']=clean(filename+' · '+summary,340)
        if photo:row['assets']={'photoFile':('jpg',photo)}
        return [row]
    raise ValueError('不支持这种文件格式，请按入口说明选择文件')


def _pin_names(pins):
    return ', '.join(p['no'] for p in pins)


def _pin_data(source,names,w,h):
    old=source.get('pins',[])
    if clean(_pin_names(old),3000)==names and old:
        return [{**pin,'id':uid(),'x':round(pin['x']*w/source['w'],3),'y':round(pin['y']*h/source['h'],3),
                 'capacity':pin.get('capacity'),'direction':pin.get('direction','双向'),
                 'source':pin.get('source','厂家标注，待核对')} for pin in old]
    items=[item.strip() for item in re.split(r'[,，;；、\n]+',names) if item.strip()]
    if len(items)>180:raise ValueError('端子超过 180 个，请分组定义')
    return [dict(id=uid(),no=no,layer='1',side='',role='通用',capacity=None,direction='双向',
                 source='导入的端子号，位置示意',x=round(w*(i+.5)/len(items),3),y=h)
            for i,no in enumerate(items)]


def _part(source,entry):
    values={k:clean(entry.get(k,source.get(k,'')),3000 if k=='terminals' else 850 if k in ('source','specs') else 165)
            for k in TEXT}
    if not values['model'] and not values['order']:raise ValueError('请补充型号或订货号')
    values['name']=values['name'] or values['model'] or values['order']
    kind=values['kind'] if values['kind'] in KINDS else 'custom'
    dims=[numeric(entry.get(k,source.get(k))) for k in 'whd']
    if any(not n for n in dims):
        if entry.get('pendingSize') is True and not source.get('pins') and not source.get('assets'):
            return dict(values,id=uid(),user=True,kind=kind,pendingSize=True,w=dims[0],h=dims[1],d=dims[2])
        raise ValueError('请补齐宽、高、深，单位为 mm，最小值 0.01')
    w,h,d=dims
    part=device(kind,values['tag'] or KINDS[kind]+'1',values['name'],40,40,w,h,d)
    values['kind']=kind
    values['face']=values['face'] if values['face'] in ('panel','door','field') else 'panel'
    values['tag']=part['tag']
    values['supplier']=values['supplier'] or '待核实'
    part.update(values,user=True,confirmed=False,source=values['source'] or '自建器件，待核实')
    part['pins']=_pin_data(source,part.pop('terminals'),w,h)
    points=entry.get('pinLocations')
    if points is not None:
        if not isinstance(points,list) or len(points)!=len(part['pins']):raise ValueError('端子数量不符，请重新定位')
        for pin,pt in zip(part['pins'],points):
            if not isinstance(pt,dict) or pt.get('no')!=pin['no'] or not all(
                    type(pt.get(k)) in (int,float) and 0<=pt[k]<=limit for k,limit in [('x',w),('y',h)]):
                raise ValueError('端子标识或位置无效，请重新定位')
            pin.update(x=pt['x'],y=pt['y'])
    indices=entry.get('holeIds',[])
    part['holes']=[v for i,v in enumerate(source.get('holes',[])) if i in indices]
    if any(hole['x']>w or hole['y']>h for hole in part['holes']):
        raise ValueError('所选孔位超出器件宽高，请检查尺寸或取消勾选')
    if source.get('catalogId') and all(source.get(k)==part[k] for k in ('brand','order','model','w','h','d')):
        part['catalogId']=source['catalogId']
    for k in ATTACHMENTS:
        if source.get(k):part[k]=source[k]
    return part


class Center:
    def __init__(self,home):
        self.home=Path(home)
        self.path=self.home/'shared-parts.json'
        self.pending={}
        self.lock=threading.RLock()

    def library(self):
        if not self.path.exists():return []
        return json.loads(self.path.read_text(encoding='utf-8'))

    def _expire(self):
        for key,(start,_rows) in list(self.pending.items()):
            if time.monotonic()-start>45*60:self.pending.pop(key)

    def _session(self,token):
        self._expire()
        if token not in self.pending:raise ValueError('预览已过期，请重新读取资料')
        return self.pending[token][1]

    def preview(self,ext,data=None,filename='',query=None):
        query=query or {}
        filename=clean(filename,150).replace('\\','/').split('/')[-1]
        message=''
        try:
            if ext=='model':
                rows=[_lookup(clean(query.get('brand'),80),clean(query.get('model'),100))]
            elif ext=='search':
                if __package__:from .component_search import search
                else:from component_search import search
                model=clean(query.get('model'),80)
                brand=clean(query.get('brand'),80)
                rows=_plc_matches(model,brand)
                if rows:
                    hits=[]
                    message='已匹配本机西门子档案，按完整型号选取。'
                else:
                    hits,message=search(model,brand)
                for hit in hits:
                    if hit['provider']=='本机资料库':
                        hit={**_known(hit.get('order') or hit['model']),**hit}
                    rows.append(hit)
            elif ext=='library':
                rows=[dict(row,editing=True) for row in self.library() if row['id']==query.get('id')]
                if not rows:raise ValueError('共享器件已发生变化，请刷新页面')
            else:
                rows=_read(ext,data,filename)
        except ValueError:raise
        except Exception as exc:
            raise ValueError(f'{ext.upper()} 读取失败，请确认格式、文件完整性和安装组件。{str(exc)[:120]}') from exc
        public=[]
        for i,row in enumerate(rows):
            row['source']=row.get('source') or filename
            if ext in ('edz','xlsx','xls'):row['source']=filename+' · '+row['source']
            row['terminals']=row.get('terminals') or _pin_names(row.get('pins',[]))
            entry={k:row[k] for k in (*EDITABLE,'note','outline','evidence','choices','editing','holes','provider','pendingSize') if k in row}
            entry['pinCount']=len(row.get('pins',[]))
            if entry['pinCount']:
                entry['initialPins']=[{k:t[k] for k in ('no','x','y')} for t in row['pins']]
            entry['assets']=[k for k in ATTACHMENTS if k in row.get('assets',{}) or row.get(k)]
            entry['idx']=i
            public.append(entry)
        token=uid()
        with self.lock:
            self._expire()
            if len(self.pending)>=8:self.pending.pop(next(iter(self.pending)))
            self.pending[token]=(time.monotonic(),rows)
        return dict(token=token,rows=public,message=message)

    def asset(self,body):
        with self.lock:
            row=self._session(body['token'])[body['idx']]
            field=body['key']
            if field not in ('photoFile','modelFile'):raise ValueError('预览类型无效')
            if field in row.get('assets',{}):return row['assets'][field][1]
            path=row.get(field,'')
            if not re.fullmatch('assets/[a-f0-9]{32}[.]'+ATTACHMENTS[field],path):raise ValueError('预览资料不存在')
            return (self.home/path).read_bytes()

    def commit(self,body):
        with self.lock:
            rows=self._session(body['token'])
            entries=body['rows']
            if not (isinstance(entries,list) and 1<=len(entries)<=RECORD_LIMIT):
                raise ValueError('请勾选要保存的器件')
            parts=self.library()
            existing={_identity(part):part['id'] for part in parts}
            pending={}
            seen=set()
            saved=[]
            for item in entries:
                index=item['idx']
                if type(index)!=int or not 0<=index<len(rows):raise ValueError('候选序号无效')
                source=rows[index]
                try:
                    part=_part(source,item)
                except ValueError as exc:
                    raise ValueError(f'第 {index+1} 项 · {exc}') from exc
                key=_identity(part)
                if key in seen:raise ValueError(f'第 {index+1} 项与本批次其他器件重复，请取消勾选重复项')
                seen.add(key)
                old_id=existing.get(key)
                if source.get('editing'):
                    part['id']=source['id']
                    saved_fields=('editing',) if source.get('pendingSize') else ('editing','terminals')
                    if not any(p=={k:v for k,v in source.items() if k not in saved_fields} for p in parts):
                        raise ValueError('该器件已由另一窗口修改，请重新打开')
                    if old_id and old_id!=part['id']:raise ValueError('型号与库中另一个器件重复')
                elif old_id:
                    raise ValueError(f'第 {index+1} 项已在共享库中，可在「我的器件」里编辑，或取消勾选该项')
                for field,(suffix,data) in source.get('assets',{}).items():
                    obj=id(data)
                    if obj not in pending:pending[obj]=('assets/'+uid()+'.'+suffix,data)
                    part[field]=pending[obj][0]
                saved.append(part)
            ids={p['id'] for p in saved}
            updated=saved+[p for p in parts if p['id'] not in ids]
            tmp=self.path.with_suffix('.'+uid()+'.tmp')
            created=[]
            try:
                for path,data in pending.values():
                    dest=self.home/path
                    with dest.open('xb') as stream:
                        created.append(dest)
                        stream.write(data)
                tmp.write_text(json.dumps(updated,ensure_ascii=False,allow_nan=False),encoding='utf-8')
                os.replace(tmp,self.path)
            except Exception:
                for dest in created:dest.unlink(missing_ok=True)
                raise
            finally:
                tmp.unlink(missing_ok=True)
            del self.pending[body['token']]
            return dict(parts=updated,saved=len(saved))
