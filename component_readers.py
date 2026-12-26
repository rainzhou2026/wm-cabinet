"""智能元器件导入的本机文件读取器。返回候选参数，不直接修改工程或器件库。"""
from io import BytesIO
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile

from defusedxml import ElementTree as ET

MAX_ROWS = 500
MAX_BYTES = 32 * 1024 * 1024
FIELDS = {
    'name': '器件名称 名称 品名 元器件名称 物料名称 name description P_ARTICLE_DESCR1',
    'brand': '品牌 制造商 厂家 品牌名称 brand manufacturer P_ARTICLE_MANUFACTURER',
    'model': '型号 规格型号 规格 产品型号 model type typenr P_ARTICLE_TYPENR',
    'order': '订货号 货号 订购号 物料编码 order ordernr sku P_ARTICLE_ORDERNR',
    'w': '宽 宽度 w width P_ARTICLE_WIDTH',
    'h': '高 高度 h height P_ARTICLE_HEIGHT',
    'd': '深 深度 厚度 d depth P_ARTICLE_DEPTH',
    'mount': '安装 安装方式 mount mounting',
    'supplier': '供货方 供货方式 supplier',
    'terminals': '端子 接点 端子号 引脚 端子编号 pins terminals',
    'specs': '额定参数 技术参数 参数 specs',
    'source': '来源 资料来源 source',
    'dims': '宽×高×深 外形尺寸 尺寸 dimensions',
}
HEADER = {alias.lower():key for key,aliases in FIELDS.items() for alias in aliases.split()}


def clean(value, limit=180):
    if value is None:
        return ''
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return ' '.join(str(value).replace('\x00', '').split())[:limit]


def numeric(value):
    token = re.fullmatch(r'(\d+(?:[.,]\d+)?|\.\d+)\s*(mm|毫米|cm|厘米|in|英寸|m|米)?', clean(value), re.I)
    if not token:
        return None
    scale = {'cm':10, '厘米':10, 'in':25.4, '英寸':25.4,'m':1000,'米':1000}.get((token[2] or '').lower(),1)
    n = float(token[1].replace(',', '.')) * scale
    return round(n, 4) if .01 <= n <= 1000000 else None


def dimensions(text):
    parts = re.split(r'\s*[xX×*]\s*', clean(text))
    if len(parts) != 3:
        return {}
    return dict(zip(('w','h','d'),(numeric(x) for x in parts)))


def _archive(data):
    try:
        z = zipfile.ZipFile(BytesIO(data))
    except zipfile.BadZipFile as exc:
        raise ValueError('文件无法解包，需未加密的标准压缩包格式') from exc
    files = z.infolist()
    if len(files)>3500 or sum(f.file_size for f in files)>128*1024*1024 or any(f.flag_bits & 1 for f in files):
        z.close()
        raise ValueError('压缩包已加密或展开后超过 128 MB / 3500 个文件')
    return z


def excel_template():
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter
    book = Workbook()
    sheet = book.active
    sheet.title = '器件'
    sheet.append(['器件名称','品牌','型号','订货号','宽(mm)','高(mm)','深(mm)','安装方式','供货方','端子号','额定参数','来源'])
    for col,width in enumerate((24,18,26,26,14,14,14,16,16,36,36,40),1):
        sheet.column_dimensions[get_column_letter(col)].width = width
        cell=sheet.cell(1,col)
        cell.fill=PatternFill('solid',fgColor='E5EFF5')
        cell.alignment=Alignment(horizontal='center')
        cell.font=Font(name='宋体',bold=True,size=11)
    for i in range(2,MAX_ROWS+2):
        for col in (3,4,10):
            sheet.cell(i,col).number_format='@'
    sheet.freeze_panes = 'A2'
    sheet.auto_filter.ref = f'A1:L{MAX_ROWS+1}'
    sheet.row_dimensions[1].height=24
    stream=BytesIO()
    book.save(stream)
    book.close()
    return stream.getvalue()


def _sheet_rows(data, ext):
    if ext=='xls':
        import xlrd
        book=xlrd.open_workbook(file_contents=data,on_demand=True)
        try:
            for sheet in book.sheets():
                yield sheet.name,(sheet.row_values(i,0,96) for i in range(sheet.nrows))
        finally:
            book.release_resources()
    else:
        import openpyxl
        with _archive(data):
            book=openpyxl.load_workbook(BytesIO(data),read_only=True,data_only=True,keep_links=False)
            try:
                for sheet in book.worksheets:
                    if sheet.sheet_state=='visible':
                        yield sheet.title,sheet.iter_rows(values_only=True, max_col=min(96,sheet.max_column or 96))
            finally:
                book.close()


def excel_rows(data,ext):
    rows=[]
    for title,values in _sheet_rows(data,ext):
        fields={}
        for number,line in enumerate(values,1):
            if number>5000:
                raise ValueError('单张工作表超过 5000 行，请按模板分批导入')
            if not fields:
                if number>12:
                    break
                normalized=[re.sub(r'[\s（()）/]|mm|毫米','',clean(v).lower()) for v in line]
                keys={i:HEADER[h] for i,h in enumerate(normalized) if h in HEADER}
                if {'model','order'} & set(keys.values()) and len(keys)>=2:
                    fields=keys
                continue
            row={key:clean(line[i],1024) for i,key in fields.items() if i<len(line) and clean(line[i])}
            if not row:
                continue
            source=row.pop('source','')
            row.update(source=clean(f'{title} · 第 {number} 行 {source}'))
            for k,v in dimensions(row.pop('dims','')).items():
                if v:row.setdefault(k,v)
            for k in ('w','h','d'):
                if k in row and not numeric(row[k]):
                    row['note']='尺寸格式不明确，请核对单位并填写毫米值。'
                row[k]=numeric(row.get(k))
            rows.append(row)
            if len(rows)>MAX_ROWS:
                raise ValueError('一次最多导入 500 条器件，请拆分表格')
        if rows:
            break
    if not rows:
        raise ValueError('没有找到器件行。请使用模板，表头包含型号或订货号及其他器件字段。')
    return rows


def from_text(text, source=''):
    """只使用明确的标注、单位和端子列表，不从电压或外观猜测针脚。"""
    if __package__:from . import hardware
    else:import hardware
    text=text.replace('：',':').replace('\r','\n').replace('−','-')
    text=re.sub(r'(?<=[\u4e00-\u9fff]) +(?=[\u4e00-\u9fff])','',text)
    row={'source':source, 'evidence':text.strip()[:3600]}
    matchers={
        'model':r'规格型号|产品型号|型号|model(?:\s*(?:number|no\.?))?|type',
        'order':r'订货号|订购号|order\s*(?:no\.?|number|code)|part\s*(?:no\.?|number)',
        'brand':r'品牌|制造商|manufacturer|brand',
        'name':r'产品名称|器件名称|product name',
        'terminals':r'端子编号|端子号|接线端子|端子|引脚|terminals?|pin(?:s| numbers)',
    }
    for key,labels in matchers.items():
        found=re.search(r'(?im)^\s*(?:'+labels+r')\s*(?::\s*|[ \t]+)([^\n;；|]{1,140})',text)
        if found:row[key]=clean(found[1])
    for key,labels in (('w','宽度|宽|width'),('h','高度|高|height'),('d','深度|深|厚度|depth')):
        found=re.search(r'(?i)(?:^|[\s,;，；])(?:'+labels+r')\s*(?:\(?[WHD]\)?)?[\s:=]*([\d.,]+\s*(?:mm|毫米|cm|厘米|in\b|英寸))',text)
        if found:row[key]=numeric(found[1])
    dims=re.search(r'(?i)(宽\s*[x×*]\s*高\s*[x×*]\s*深|[whd]\s*[x×*]\s*[whd]\s*[x×*]\s*[whd])\s*[)）\]:： ]*\s*([\d.,]+)\s*[x×*]\s*([\d.,]+)\s*[x×*]\s*([\d.,]+)\s*(?:mm|毫米)',text)
    if dims:
        order='whd' if '宽' in dims[1] else ''.join(re.findall('[whd]',dims[1].lower()))
        if len(set(order))==3:row.update({k:numeric(v) for k,v in zip(order,dims.groups()[1:])})
    elif not any(row.get(k) for k in 'whd'):
        free=re.search(r'(?i)([\d.,]+\s*[x×*]\s*[\d.,]+\s*[x×*]\s*[\d.,]+)\s*(?:mm|毫米)',text)
        if free:row['note']='发现尺寸组合 '+free[1]+' mm，原文没有标注轴顺序，请核对宽、高、深。'
    specs=re.findall(r'(?im)^[ \t]*(?:额定[^\n]{1,10}?|输入电压|输出电压|防护等级|工作电压|rated [a-z ]{2,20}|input|output)\s*[:：][ \t]*[^\n]{1,78}',text)
    row['specs']=' · '.join(map(clean,specs[:8]))
    candidates=hardware.candidates(text[:18000])
    if not (row.get('model') or row.get('order')):
        if candidates:
            row['model']=candidates[0]['code']
            if candidates[0].get('brand'):row.setdefault('brand',candidates[0]['brand'])
        else:
            pattern=r'(?i)\b(?=[A-Z0-9./-]{4,45}\b)(?=[A-Z0-9./-]*\d)[A-Z][A-Z0-9]*[-./][A-Z0-9./-]+\b'
            found=re.search(pattern,text[:5000])
            if found:row['model']=found[0]
    if not row.get('brand'):
        found=re.search(r'(?i)SIEMENS|西门子|Schneider(?: Electric)?|施耐德|MEAN\s*WELL|明纬|欧姆龙|OMRON|三菱|MITSUBISHI|Phoenix Contact|菲尼克斯|正泰|CHINT|\bABB\b|汇川|INOVANCE|德力西|DELIXI|台达|DELTA|Weidmüller|魏德米勒',text[:4000])
        if found:row['brand']=found[0]
    row['choices']=[x['code'] for x in candidates[:6]]
    return row


def _win_ocr(photo):
    import asyncio
    from winsdk.windows.media.ocr import OcrEngine
    from winsdk.windows.graphics.imaging import SoftwareBitmap, BitmapPixelFormat, BitmapAlphaMode
    from winsdk.windows.storage.streams import DataWriter

    async def recognize():
        engine=OcrEngine.try_create_from_user_profile_languages()
        if engine is None and OcrEngine.available_recognizer_languages:
            engine=OcrEngine.try_create_from_language(OcrEngine.available_recognizer_languages[0])
        if not engine:
            raise ValueError('本机缺少 Windows OCR 语言包，请安装语言识别组件')
        writer=DataWriter()
        writer.write_bytes(photo.convert('RGBA').tobytes('raw','BGRA'))
        bitmap=SoftwareBitmap.create_copy_from_buffer(
            writer.detach_buffer(),BitmapPixelFormat.BGRA8,photo.width,photo.height,BitmapAlphaMode.IGNORE)
        try:
            result=await engine.recognize_async(bitmap)
            return '\n'.join(line.text for line in result.lines)
        finally:
            bitmap.close()
            writer.close()
    return asyncio.run(recognize())


def photo_text(data,attach=True):
    from PIL import Image,ImageOps
    if __package__:from .label_reader import read_label
    else:from label_reader import read_label
    with Image.open(BytesIO(data),formats=['PNG','JPEG','WEBP']) as img:
        if img.width*img.height>25000000 or getattr(img,'is_animated',False):
            raise ValueError('请使用 2500 万像素以内的单张铭牌照片')
        image=ImageOps.exif_transpose(img).convert('RGB')
    image.thumbnail((3000,3000))
    if max(image.size)<1200:
        ratio=min(2,1200/max(image.size))
        image=image.resize(tuple(round(d*ratio) for d in image.size),Image.Resampling.LANCZOS)
    try:
        text=_win_ocr(image) if sys.platform=='win32' else read_label(data)['text']
    except (ImportError,OSError,RuntimeError,ValueError) as exc:
        if not shutil.which('tesseract'):
            raise ValueError(f'本机文字识别不可用，请核对语言包。{exc}') from exc
        text=read_label(data)['text']
    out=BytesIO()
    if attach:
        image.thumbnail((1400,1400))
        image.save(out,format='JPEG',quality=90)
    return text,out.getvalue()


def pdf_text(data):
    import pypdfium2 as pdfium
    import pypdf
    parts=[]
    with BytesIO(data) as stream:
        try:
            pdf=pypdf.PdfReader(stream,strict=False)
            if pdf.is_encrypted and not pdf.decrypt(''):
                raise ValueError('请提供未加密的 PDF')
            total=len(pdf.pages)
            for i in range(min(total,32)):
                parts.append((pdf.pages[i].extract_text() or '')[:30000])
        except pypdf.errors.PdfReadError as exc:
            raise ValueError('PDF 无法读取，请检查文件') from exc
    scans=[n for n,s in enumerate(parts) if len(s.strip())<25][:4]
    if scans:
        with pdfium.PdfDocument(data) as document:
            for n in scans:
                page=document[n]
                try:
                    bitmap=page.render(scale=min(3,2350/max(page.get_size())))
                    buf=BytesIO()
                    bitmap.to_pil().save(buf,'PNG')
                    bitmap.close()
                    parts[n]+='\n'+photo_text(buf.getvalue(),False)[0]
                except ValueError:
                    if not any(s.strip() for s in parts):
                        raise
                finally:
                    page.close()
    return '\n'.join(parts),f'共 {total} 页，读取前 {len(parts)} 页，尝试识别 {len(scans)} 个图片页'


def _drawing(data,ext):
    from ezdxf import readfile,units,disassemble
    from ezdxf.path import make_path
    with tempfile.TemporaryDirectory() as temp:
        file=Path(temp)/('part.'+ext)
        file.write_bytes(data)
        if ext=='dwg':
            tool=Path(sys.executable).parent/'tools'/'LibreDWG'/'dwg2dxf.exe'
            cmd=str(tool) if tool.is_file() else shutil.which('dwg2dxf')
            if not cmd:
                raise ValueError('此源码环境缺少 LibreDWG dwg2dxf，请使用完整 Windows 安装版')
            proc=subprocess.run([cmd,'part.dwg'],cwd=temp,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
                                timeout=50,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
            file=file.with_suffix('.dxf')
            if not file.exists() or proc.returncode:
                raise ValueError('DWG 无法转换，请从 CAD 另存为 DXF 后重试')
        if file.stat().st_size>90*1024*1024:
            raise ValueError('图纸较大，请只导出器件的单一正视图')
        doc=readfile(file)
    try:
        factor=units.conversion_factor(doc.units,units.MM) if doc.units else 1.0
    except (TypeError,ValueError):
        raise ValueError('无法判断图纸单位，请导出毫米制 DXF')
    if len(doc.modelspace())>60000:
        raise ValueError('请只保留器件的单一正视图')
    points=[]
    circles=[]
    paths=[]
    for index,entity in enumerate(disassemble.recursive_decompose(doc.modelspace())):
        if index>60000 or len(points)>200000:
            raise ValueError('图纸过于复杂，请导出单一零件正视图')
        if entity.dxftype() not in ('LINE','LWPOLYLINE','POLYLINE','ARC','CIRCLE','ELLIPSE','SPLINE'):
            continue
        layer=doc.layers.get(entity.dxf.layer) if entity.dxf.layer in doc.layers else None
        if layer and (layer.is_off() or layer.is_frozen()):
            continue
        try:
            path=make_path(entity)
            coords=[(p.x*factor,p.y*factor) for p in path.flattening(0.05/factor,segments=8)]
        except (ValueError,TypeError,AttributeError):
            continue
        if not coords:continue
        points.extend(coords)
        if len(points)<=12000:paths.append(coords)
        if entity.dxftype()=='CIRCLE':
            center=entity.ocs().to_wcs(entity.dxf.center)
            circles.append((center.x*factor,center.y*factor,2*entity.dxf.radius*factor))
    if len(points)<2:raise ValueError('模型空间没有可读取的二维轮廓，请提供单个零件的正视图')
    xs,ys=zip(*points)
    left,top=min(xs),max(ys)
    width,height=round(max(xs)-left,3),round(top-min(ys),3)
    if not (0<width<=1000000 and 0<height<=1000000):
        raise ValueError('未识别到有效的宽、高，请检查图纸单位和视图')
    holes=[dict(x=round(x-left,3),y=round(top-y,3),d=round(d,3))
           for x,y,d in circles if 0.01<=d<min(width,height) and left<=x<=left+width and top-height<=y<=top]
    if len(holes)>300:raise ValueError('候选圆孔超过 300 个，请只保留零件正视图')
    outline=[[[round(x-left,3),round(top-y,3)] for x,y in path] for path in paths]
    return dict(w=width,h=height,holes=holes,outline=outline,
                note=('图纸未标单位，暂按毫米读取。' if not doc.units else '')+
                '按模型空间正视图测量。候选圆可能是装饰线或沉孔，请勾选需要的安装孔并补填深度。')


def _step(data):
    from OCP.STEPControl import STEPControl_Reader
    from OCP.IFSelect import IFSelect_RetDone
    from OCP.Bnd import Bnd_Box
    from OCP.BRepBndLib import BRepBndLib
    from OCP.BRepMesh import BRepMesh_IncrementalMesh
    from OCP.StlAPI import StlAPI_Writer
    with tempfile.TemporaryDirectory() as temp:
        src=Path(temp)/'part.step'
        dest=src.with_suffix('.stl')
        src.write_bytes(data)
        reader=STEPControl_Reader()
        if reader.ReadFile(str(src))!=IFSelect_RetDone or not reader.TransferRoots():
            raise ValueError('STEP 文件没有可用实体，请检查导出格式')
        shape=reader.OneShape()
        box=Bnd_Box()
        BRepBndLib.AddOptimal_s(shape,box,False,False)
        bounds=box.Get()
        dims=[round(bounds[i+3]-bounds[i],3) for i in range(3)]
        if not all(.01<=d<=1000000 for d in dims):
            raise ValueError('未识别到有效三维外形，请导出实体模型')
        mesh=BRepMesh_IncrementalMesh(shape,max(.04,max(dims)*.001),False,.32,False)
        writer=StlAPI_Writer()
        writer.ASCIIMode=False
        if not mesh.IsDone() or not writer.Write(shape,str(dest)):
            raise ValueError('STEP 无法生成预览网格')
        if dest.stat().st_size>MAX_BYTES:
            raise ValueError('模型网格超过 32 MB，请先简化模型')
        return dict(w=dims[0],h=dims[1],d=dims[2],assets={'modelFile':('stl',dest.read_bytes())},
                    note='按 STEP 的 X、Y、Z 轴计算宽、高、深。请核对安装方向。入库后用转换后的 STL 显示三维外形。')


def geometry(data,ext):
    return _step(data) if ext in ('stp','step') else _drawing(data,ext)


def _lang(text):
    text=clean(text,1024)
    segments=re.findall(r'(?:^|;)([a-z]{2}_[A-Z]{2}|[a-z]{2}):([^;]+)',text)
    return next((v for k,v in segments if k.startswith('zh')),segments[0][1] if segments else text)


def _tag(name):
    return name.split('}')[-1].lower()


def edz_rows(data):
    """只在内存读取部件 XML 及引用的 EMA，不执行宏，不按包内路径写文件。"""
    rows=[]
    with _archive(data) as archive:
        files=archive.infolist()
        macros=[f for f in files if f.filename.lower().endswith('.ema') and 0<f.file_size<=MAX_BYTES]
        cache={}
        for doc in files:
            if not doc.filename.lower().endswith(('.xml','.parts','.edzxml')) or doc.file_size>16*1024*1024:
                continue
            try:
                root=ET.fromstring(archive.read(doc))
            except ET.ParseError:
                continue
            for part in root.iter():
                if _tag(part.tag) not in ('part','article','product'):
                    continue
                attrs={_tag(k):v for k,v in part.attrib.items()}
                for prop in part:
                    key=prop.get('name') or prop.get('identname') or prop.tag
                    attrs[_tag(key)]=prop.get('value') or prop.text or ''
                row={HEADER[k]:_lang(value) for k,value in attrs.items() if k in HEADER and clean(value)}
                partnr=attrs.get('p_article_partnr') or attrs.get('partnr') or ''
                if not (partnr or row.get('order') or row.get('model')):
                    continue
                row.setdefault('model',partnr or row.get('order',''))
                row['source']=clean('EPLAN EDZ · '+partnr+' · '+doc.filename)
                for k in ('w','h','d'):
                    row[k]=numeric(row.get(k))
                row['assets']={}
                missing=[]
                for k,ref in attrs.items():
                    if 'macro' not in k or '.ema' not in ref.lower():
                        continue
                    base=ref.replace('\\','/').split('/')[-1].lower().split('.ema')[0]+'.ema'
                    matched=[f for f in macros if f.filename.replace('\\','/').split('/')[-1].lower()==base]
                    target='macro' if 'symbol' in k or 'schematic' in k else 'macro3d'
                    if len(matched)==1 and target not in row['assets']:
                        f=matched[0]
                        if f not in cache:cache[f]=archive.read(f)
                        row['assets'][target]=('ema',cache[f])
                    else:
                        missing.append(base)
                if missing or (macros and not row['assets']):
                    row['note']='存在未明确匹配的宏，请核对宏类型和关联文件。'
                rows.append(row)
                if len(rows)>MAX_ROWS:
                    raise ValueError('EDZ 超过 500 个部件，请分批导出')
    if not rows:
        raise ValueError('未找到可读部件 XML。请使用含部件数据的未加密 EDZ 包。')
    return rows
