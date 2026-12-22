"""共享离线品牌产品图、演示图和工程照片。文件路径仅从本地目录表读取。"""
from functools import lru_cache, wraps
from contextvars import ContextVar
import json
from pathlib import Path
import re

from PIL import Image

WEB=Path(__file__).resolve().parent / "web"


# 每个数据目录有自己的增量库。并行请求按上下文隔离，发布后按代次更新派生索引。
active_library=ContextVar('active_library',default=None)


def scoped_cache(func):
    cached=lru_cache(maxsize=8)(lambda version:func())
    @wraps(func)
    def read():
        lib=active_library.get()
        return cached(lib.version if lib else None)
    return read


@lru_cache(maxsize=1)
def builtins_catalog():
    if __package__:
        from .vcm_parts import catalog as motion
    else:
        from vcm_parts import catalog as motion
    entries=json.loads((WEB / "catalog.json").read_text(encoding="utf-8"))
    # 旧工程继续保留最初的外观和端点。
    entries['mean-dr']['order']='DR-15-24'
    entries.update(motion())
    for key, item in entries.items():
        for field in ('connectorViews','panes','original','originalCrop','originalUrl','originalLicense'):
            item.pop(field,None)
        item.update(author='wm-cabinet',license='MIT',view='端子位置示意图')
        if not item.get('faceImage'):
            item.update(image=key+'.png',crop=[0,0,600,600])
    return entries


@scoped_cache
def catalog():
    lib=active_library.get()
    return {**builtins_catalog(),**lib.entries} if lib else builtins_catalog()


def image_path(entry,field='image'):
    filename=entry[field]
    if filename in entry.get('storedImages',[]):
        lib=active_library.get()
        if lib is None:return None
        return lib.image(entry['localKey'],filename)
    return WEB/'products'/filename


def product(d):
    record=catalog().get(d.get("catalogId"))
    if record and all(record[k]==d.get(k) for k in ("brand","model")) and (
            record['order']==d.get('order') or (d.get('catalogId')=='mean-dr' and not d.get('order'))):
        return record


def catalog_parts(keys=None):
    """按目录创建独立器件定义，用户放置时再复制到工程。"""
    if __package__:
        from .library import device
    else:
        from library import device
    result=[]
    for key,item in catalog().items():
        if key == 'opta-pmc' or (keys is not None and key not in keys):
            continue
        w,h,depth=item["size"]
        pins=[]
        # 插接点以校正后的正视面定义，已经保存的工程不重新生成接点。
        for y,labels,positions in item["rows"]:
            for i,label in enumerate(labels):
                no,role=label.split("/",1)
                x=positions[i] if positions else (i+.5)/len(labels)
                pins.append((no,round(w*x,3),round(h*y,3),role))
        d=device(item["kind"],item["tag"]+"1",item["name"],65,95,w,h,depth,pins,mount=item["mount"])
        for k in ("brand","model","order"):
            d[k]=item[k]
        d.update(catalogId=key, circuit=item["group"], source=("六孔内部共电位，上排 1–3、下排 4–6 为工程孔号 · " if item.get("common") else "")+item["dimensionSource"]+" · "
                 +("端子位置为示意" if pins else "端子未建模")+" · "+(item["doc"] or item["url"]))
        for pin in d["pins"]:
            pin.update(direction="上" if pin["y"]<h/2 else "下", capacity=None,
                       source="端子标记待复核，位置为示意 · "+(item["doc"] or item["url"]))
        if item.get('face'):
            d['face']=item['face']
        if item.get('passive'):
            d['passive']=True
        if item.get('holes'):
            d['holes']=[dict(v) for v in item['holes']]
        if item.get('electrical'):
            d['source']=' · '.join([item['dimensionSource'],item['electrical'],item['doc']])
            for t in d['pins']:
                t.update(capacity=1,source=t['role']+' · 每孔一线 · '+item['doc'])
        result.append(d)
    return result


@lru_cache(maxsize=1)
def _parts():
    return json.loads((WEB / "parts.json").read_text(encoding="utf-8"))


@lru_cache(maxsize=128)
def _image_info(path):
    with Image.open(path) as image:
        return (*image.size, image.getexif().get(274, 1))


def _file(d, root):
    value=d.get("photoFile")
    if not value:
        if d.get("catalogId"):
            entry=product(d)
            return image_path(entry) if entry else None
        return WEB/"parts.png" if d["kind"] in _parts() else None
    if root is None or not re.fullmatch(r'assets/[a-f0-9]{32}\.(?:png|jpe?g)',value):
        return None
    path=(Path(root)/value).resolve()
    if path.is_file() and path.is_relative_to(Path(root).resolve()/"assets"):
        return path


def picture(c, d, root, x, y, width, height, *, fit=False, rotate=True, overlay=None, exact=False):
    """外观按包络旋转。图集使用 PDF 裁剪框，整张图在文档中只嵌入一次。"""
    path=_file(d,root)
    if path is None:
        return False
    aw,ah,orientation=_image_info(path)
    custom=bool(d.get("photoFile"))
    entry=None if custom else product(d)
    if entry:
        sx,sy,sw,sh=entry["crop"] or (0,0,aw,ah)
    else:
        sx,sy,sw,sh=(0,0,aw,ah) if custom else _parts()[d["kind"]]
    angle=d["rotation"] if rotate else 0
    if not custom and rotate and d["kind"] in ("duct","rail") and d["h"]>d["w"]:
        angle+=90
    # ReportLab 嵌入原始像素。让页面变换与浏览器解读的 EXIF 方向一致。
    angle += {3:180, 5:90, 6:90, 7:90, 8:270}.get(orientation,0)
    c.saveState()
    c.translate(x+width/2,y+height/2)
    c.rotate(-angle)
    if orientation in (2,7):
        c.scale(-1,1)
    if orientation in (4,5):
        c.scale(1,-1)
    if angle%180:
        width,height=height,width
    if (fit or entry) and not exact:
        fw,fh=entry["size"][:2] if entry else (sw,sh)
        factor=min(width/fw,height/fh)
        width,height=fw*factor,fh*factor
    if entry and entry.get("panes"):
        if __package__:
            from .front_pdf import paint_front
        else:
            from front_pdf import paint_front
        paint_front(c,path,aw,ah,width,height,entry["panes"])
        c.restoreState()
        return True
    c.saveState()
    clip=c.beginPath()
    clip.rect(-width/2,-height/2,width,height)
    c.clipPath(clip,stroke=0)
    c.drawImage(str(path), -width/2-sx*width/sw, height/2-(ah-sy)*height/sh,
                width=aw*width/sw, height=ah*height/sh, mask="auto")
    c.restoreState()
    if overlay:
        overlay(c,width,height)
    c.restoreState()
    return True
