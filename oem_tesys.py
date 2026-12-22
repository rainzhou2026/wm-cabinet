"""从原厂同一订货号的规格表和原图核对 TeSys D 与 iC60N。

只复用同一机械壳体的投影和端号布局。电流、附件和接线范围必须在本型号资料中成立。
"""
from copy import deepcopy
from io import BytesIO
import re

from PIL import Image

if __package__:
    from . import oem_data, oem_rules
else:
    import oem_data, oem_rules


def supports(code):
    return bool(re.fullmatch(r'LC1D\d{2}BD|A9F742\d{2}',code)) and not oem_data.supports(code)


def _switch(code):
    # 仅处理直流标准线圈，限制为相同主触点及导轨外壳。不同架壳不能沿用投影。
    raw=oem_data.profiles()['LC1D09BD']
    amp=int(code[4:6])
    if not 9<=amp<=18:raise ValueError('接触器电流等级超出已标定的 45 mm 壳体')
    d=deepcopy(raw)
    for field in ('order','model','view','dimensionSource','imageUrl','doc','url'):
        d[field]=d[field].replace('LC1D09BD',code).replace('440-v-9-a',f'440-v-{amp}-a')
    d.update(aliases=['TeSys Deca '+code])
    d['facts']['current_a']=amp
    d['electrical']=d['electrical'].replace('额定 9 A',f'额定 {amp} A').replace('内置双向限峰二极管','线圈集成抑制器')
    marks=[v.replace('LC1D09BD',code).replace('9 A (',f'{amp} A (').replace(
        'Built-in bidirectional peak limiting diode suppressor','Coil technology With integral suppression device')
        for v in raw['evidence'][0]['match']]
    d.update(evidence=[dict(url=d['doc'],pages=[1,2,3],match=marks)],
             audit=dict(reference=code+' 原厂数据表第 1–3 页 · 主极、辅助触点、24 V DC 线圈与外形尺寸',
                        terms=[dict(range=[1,4],method='主回路和控制回路带端头单根软铜线，1.7 N·m。A1 正、A2 负')]))
    return d


def _breaker(code):
    amp=int(code[-2:])
    if not 1<=amp<=4:raise ValueError('该电流等级需要相应的 iC60N 规格表和机械图')
    d=deepcopy(oem_data.profiles()['A9F74206'])
    for k in ('order','model','name','dimensionSource','url','imageUrl','view'):
        d[k]=d[k].replace('74206',code[-5:]).replace(' C6',f' C{amp}')
    d['url']=d['url'].replace('-6a-c-',f'-{amp}a-c-').replace('-10ka-','-50ka-')
    d.update(kind='custom',aliases=[f'iC60N 2P C{amp}',f'iC60N C{amp} 2P'],doc=d['url'],
             dimensionSource=code+' · 施耐德新加坡原厂产品规格，35 mm DIN 导轨')
    d['facts'].update(current_a=amp,icu_ka_230v=50)
    d['electrical']=d['electrical'].replace('，6 A。',f'，{amp} A。').replace('20 kA','50 kA')
    marks=[code,f'Acti9 iC60N, 2P, {amp}A, C curve','50 kA Icu at 220...240 V AC',
           '(W) 36mm x (H) 85mm x (D) 78.5mm','Mounting support 35 mm DIN rail',
           '1...25 mm2, rigid, copper','1...16 mm2, flexible with ferrule, copper',
           '14 mm for top or bottom connection','2 N.m top or bottom']
    d.update(evidence=[dict(url=d['doc'],match=marks)],
             audit=dict(reference=code+' · Acti9 iC60N 2P 原厂规格、螺钉及导轨安装',
                        terms=[dict(range=[1,16],method='单根软铜线，剥线 14 mm，紧固 2 N·m，两极分别接 L 和 N')]))
    return d


def verify(code,fetch):
    if not supports(code):raise ValueError('请核对施耐德完整订货号')
    item=_switch(code) if code.startswith('LC1D') else _breaker(code)
    for row in item['evidence']:
        source=oem_data._standard(oem_data._read_text(fetch(row['url']),row))
        # iC60 产品页把上一条的 IEC 标准号和下一条的 Icu 数值连在了一起。
        source=re.sub(r'(IEC 60947-2)(?=\d+ KA ICU AT )',r'\1 ',source)
        text=oem_data._normal(source)
        if not oem_data._exact(source,code):raise ValueError('原厂资料未包含完整型号 '+code)
        for field in row['match']:
            if not oem_data._claim(source,text,field):raise ValueError('原厂规格未匹配 · '+field)
    return oem_rules.attach(item)


def discover(code,fetch):
    item=verify(code,fetch)
    data=fetch(item['imageUrl'])
    with Image.open(BytesIO(data)) as im:
        if im.format!='JPEG' or im.getexif().get(274,1)!=1:raise ValueError('原厂图片格式或朝向变化')
        oem_data._validate_marks(item,im)
    item['image']='oem-'+code.lower()+'.jpg'
    return item,{item['image']:data}
