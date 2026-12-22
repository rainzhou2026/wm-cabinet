"""从随程序或数据目录提供的 JSON 读取厂家资料规则，不执行用户代码。"""
from copy import deepcopy
from functools import lru_cache
from io import BytesIO
from pathlib import Path
from urllib.parse import urldefrag
import json
import re
import unicodedata
from PIL import Image
from pypdf import PdfReader
from pypdf.errors import PyPdfError

if __package__:
    from . import appearance
    from .front_pdf import _projector
else:
    import appearance
    from front_pdf import _projector

ROOT=Path(__file__).resolve().parent/'profiles'


def _standard(s):
    return re.sub('[‐‑–—−]','-',unicodedata.normalize('NFKC',s).upper().replace('\u00ad',''))


def compact(s):
    return re.sub(r'\s+','',_standard(s))


def expand(o,params):
    if isinstance(o,dict):return {k:expand(v,params) for k,v in o.items()}
    if isinstance(o,list):return [expand(v,params) for v in o]
    if not isinstance(o,str):return o
    for k,v in params.items():
        if o=='{'+k+'}':return v
        o=o.replace('{'+k+'}',str(v))
    return o


@lru_cache(maxsize=4)
def _read(signature):
    data={}
    for path,_,_ in signature:
        rows=json.loads(path.read_text(encoding='utf-8'))
        if not isinstance(rows,list):raise ValueError(path.name+' 应为器件规则数组')
        for record in rows:
            variants=record.pop('variants',[{}])
            for params in variants:
                d=expand(record,params)
                if d['order'] in data:raise ValueError('重复订货号 '+d['order'])
                data[d['order']]=d
    return data


def profiles():
    lib=appearance.active_library.get()
    dirs=[ROOT]+([lib.root.parent/'profiles'] if getattr(lib,'root',None) else [])
    return _read(tuple((p,p.stat().st_mtime_ns,p.stat().st_size)
                       for folder in dirs for p in sorted(folder.glob('*.json')) if not p.is_symlink()))


def labels(d):
    return (d['order'],d['model'],*d.get('aliases',[]))


def resolve(value):
    s=compact(value)
    matches=set()
    for code,d in profiles().items():
        brand=d['brand']
        prefixes=('',brand,*brand.split(),re.sub('^[一-龥]+ +','',brand))
        if any(s==compact(prefix+name) for name in labels(d) for prefix in prefixes):
            matches.add(code)
    return next(iter(matches)) if len(matches)==1 else None


def _exact(text,name,spaced=False):
    # 铭牌和输入允许分隔字符。原厂证据仅在规则中的分词处允许空白，避免拼接相邻表格列。
    parts=compact(name) if spaced else _standard(name).split()
    token=r'\s*'.join(map(re.escape,parts))
    return token and re.search(r'(?<![A-Z0-9_./+-])'+token+r'(?![A-Z0-9_./+-])',text)


def mentioned(text):
    text=_standard(text)
    for code,d in profiles().items():
        if any(_exact(text,name,spaced=True) for name in labels(d)):
            yield code


def supports(code):
    return code in profiles()


def _normal(text):
    return re.sub(r'[\s-]+','',_standard(text))


def _claim(source,text,field):
    """原厂资料可换行，截面 1...16 mm² 不能匹配成 11...16 mm²。"""
    token=_normal(field)
    if not token or token not in text:return False
    left=r'(?<![\d.,])' if token[0].isdigit() else ''
    right=r'(?!\d|[.,]\d)' if token[-1].isdigit() else ''
    if not (left or right):return True
    return bool(re.search(left+r'[\s-]*'.join(map(re.escape,token))+right,source))


def _member(data,names):
    """仅读取厂家包中指名的 EDZ、零件文本和图片，不解包到项目目录。"""
    from zipfile import ZipFile, BadZipFile
    from tempfile import TemporaryDirectory,TemporaryFile
    import os,shutil,subprocess
    if not isinstance(names,list) or not 1<=len(names)<=2:raise ValueError('原厂压缩包层数无效')
    for name in names:
        if (not isinstance(name,str) or not re.fullmatch(r'[\w .()/（）-]{1,300}',name) or
                name.startswith(('/','-')) or '..' in name or not name.lower().endswith(('.edz','.xml','.jpg','.png'))):
            raise ValueError('厂家包成员路径不合规')
        if data.startswith(b'PK'):
            try:
                with ZipFile(BytesIO(data)) as z:
                    info=z.getinfo(name)
                    if info.file_size>32*1024**2 or z.namelist().count(name)!=1:raise ValueError('原厂包成员过大或重复')
                    data=z.read(info)
            except (KeyError,BadZipFile,RuntimeError) as exc:raise ValueError('未取得指定 EDZ 文件') from exc
        elif data.startswith(b'7z\xbc\xaf\x27\x1c'):
            exe=shutil.which('bsdtar') or shutil.which('tar')
            if not exe:raise ValueError('读取 EDZ 需系统支持 bsdtar')
            root=Path(os.environ.get('CODEX_HOME') or Path.home()/'.codex')/'task-tmp'
            root.mkdir(exist_ok=True,parents=True)
            with TemporaryDirectory(dir=root,prefix='cabinet-edz-') as tmp,TemporaryFile(dir=tmp) as stream:
                stream.write(data)
                stream.seek(0)
                try:
                    result=subprocess.run([exe,'-xOf','-','--',name],stdin=stream,stdout=subprocess.PIPE,
                                          stderr=subprocess.DEVNULL,timeout=20)
                except subprocess.TimeoutExpired as exc:raise ValueError('读取原厂 EDZ 超时') from exc
                if result.returncode or not 0<len(result.stdout)<=8*1024**2:raise ValueError('原厂 EDZ 内未找到合规图文')
                data=result.stdout
        else:raise ValueError('原厂包格式不支持')
    return data


def _read_text(data,rule):
    if rule.get('archive'):
        raw=_member(data,rule['archive'])
        if not rule['archive'][-1].lower().endswith('.xml'):raise ValueError('原厂包证据须指向零件 XML')
        return raw.decode('utf-8-sig')
    if data.startswith(b'%PDF-'):
        pdf=PdfReader(BytesIO(data))
        pages=rule.get('pages') or range(1,min(40,len(pdf.pages))+1)
        return ' '.join(pdf.pages[n-1].extract_text() for n in pages)
    if __package__:from .manual_lookup import _Page
    else:from manual_lookup import _Page
    page=_Page()
    page.feed(data.decode('utf-8',errors='replace'))
    page.close()
    return ' '.join(page.body)


def _validate_marks(item,im):
    """复用相同图片布局前验证尺寸和螺钉特征，防止同系列图幅、朝向改变。"""
    if item.get('imageSize') and list(im.size)!=item['imageSize']:
        raise ValueError('原厂图尺寸已变更，需重新标定')
    if not item.get('checkScrews'):return
    gray=im.convert('L')
    for y,labels,xs in item['rows']:
        pane=next(p for p in item['panes'] if p['span'][0]<=y<p['span'][1])
        lo,hi=pane['span']
        convert=_projector(pane['quad'])[0]
        for no,x in zip(labels,xs):
            sx,sy=map(round,convert(x,(y-lo)/(hi-lo)))
            if gray.getpixel((sx,sy))>item['checkScrews']:
                raise ValueError('照片与螺钉定位不符 · '+no)


def _reader(fetch):
    if __package__:from . import manual_lookup
    else:import manual_lookup
    documents={}
    def obtain(link):
        url=urldefrag(link).url
        if not manual_lookup._allowed(url):raise ValueError('厂家资料链接未获支持')
        if url not in documents:documents[url]=fetch(url)
        return documents[url]
    return obtain


def _verify(code,obtain):
    if __package__:from . import oem_rules
    else:import oem_rules
    item=deepcopy(profiles()[code])
    item.pop('manualCheck',None)
    if item['kind'] in ('breaker','relay'):item['kind']='custom'
    try:
        matched=False
        identities={compact(item[k]) for k in ('model','order')}
        for rule in item['evidence']:
            source=_standard(_read_text(obtain(rule['url']),rule))
            text=_normal(source)
            if not rule['match']:raise ValueError('缺少规格核对字段')
            for field in rule['match']:
                if compact(field) in identities:
                    if not _exact(source,field):raise ValueError('厂家原文未核实 · '+field[:80])
                    matched=True
                elif not _claim(source,text,field):
                    raise ValueError('厂家原文未核实 · '+field[:80])
        if not matched:raise ValueError('缺少与该器件一致的完整型号证据')
        if 'audit' in item:oem_rules.attach(item)
        return item
    except PyPdfError as e:
        raise ValueError('厂家 PDF 无法解析') from e


def verify(code,fetch):
    """单独补查原厂文字和接线依据，已入库图片不再下载。"""
    return _verify(code,_reader(fetch))


def discover(code,fetch):
    obtain=_reader(fetch)
    item=_verify(code,obtain)
    try:
        data=obtain(item['imageUrl'])
        if item.get('imageArchive'):data=_member(data,item['imageArchive'])
        if item.get('imagePage'):
            pdf=PdfReader(BytesIO(data))
            pic=pdf.pages[item['imagePage']-1].images[item['imageIndex']].image
            out=BytesIO()
            pic.convert('RGBA').save(out,format='PNG')
            data=out.getvalue()
        with Image.open(BytesIO(data)) as im:
            if im.getexif().get(274,1)!=1 or im.width*im.height>25000000:
                raise ValueError('产品图旋转或尺寸超限')
            _validate_marks(item,im)
            ext={'PNG':'png','JPEG':'jpg','WEBP':'webp'}[im.format]
    except PyPdfError as e:
        raise ValueError('厂家 PDF 无法解析') from e
    item['image']='oem-'+code.lower()+'.'+ext
    return item,{item['image']:data}
