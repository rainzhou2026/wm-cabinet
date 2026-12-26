"""固定公开目录的查询入口。仅接收短搜索词，返回可供人工复核的纯文本。"""
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from html import unescape
import json
import re
import ssl
from time import monotonic
from urllib.parse import urlencode,urlsplit
from urllib.request import Request,build_opener,HTTPRedirectHandler,HTTPSHandler

import certifi

if __package__:
    from .component_readers import clean,numeric
    from . import appearance
else:
    from component_readers import clean,numeric
    import appearance

HOSTS=('www.proface.com','www.phoenixcontact.com','plc-direct.com','www.plc-direct.com')


def _check(url):
    parts=urlsplit(url)
    if parts.scheme!='https' or parts.netloc not in HOSTS:
        raise ValueError('资料站发生跨域跳转，已取消读取')


class _Redirect(HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        _check(newurl)
        return super().redirect_request(req,fp,code,msg,headers,newurl)


def _fetch(url):
    _check(url)
    context=ssl.create_default_context()
    context.load_verify_locations(certifi.where())
    client=build_opener(HTTPSHandler(context=context),_Redirect())
    request=Request(url,headers={'User-Agent':'WM-Cabinet/0.5 (component catalog search)'})
    with client.open(request,timeout=10) as response:
        data=response.read(4*1024*1024+1)
        if len(data)>4*1024*1024:raise ValueError('资料页过大')
        return data.decode('utf-8','replace'),response.geturl()


def _strip(text):
    return ' '.join(unescape(re.sub(r'<[^>]*>',' ',text)).split())


def manufacturer(code):
    if re.fullmatch('[0-9]{7,10}',code):
        body,url=_fetch('https://www.phoenixcontact.com/en-us/search?'+urlencode(dict(q=code)))
        title=re.search(r'(?is)<title>([^<]+)</title>',body)
        if not title or code not in title[1] or '/products/' not in url:return []
        name=_strip(title[1]).split('|')[0].split(' - ')
        row=dict(model=name[0],name=name[1] if len(name)>1 else name[0],brand='Phoenix Contact',order=code)
        article=_strip(body)
        for k,label in zip('whd',('Width','Height','Depth')):
            match=re.search(r'\b'+label+r' (\d+(?:[.,]\d+)?) mm\b',article)
            if match:row[k]=numeric(match[1])
        return [dict(row,source=url,provider='菲尼克斯厂家页',evidence=clean(title[1]))]
    if not re.fullmatch(r'(?:LC[12]|LR[D3]|LAD|A9|XB[45]|ZB[45]|GV[23]|RXM|TM[23]|BMX|NSY|ATV|LRE)[A-Z0-9-]{2,25}',code):return []
    body,url=_fetch('https://www.proface.com/en/product/spec/'+code)
    if not re.search(r'<h1[^>]*>\s*'+re.escape(code)+r'\s*</h1>',body,re.I):return []
    fields={k:_strip(v) for k,v in re.findall(r'data-key="D_([A-Z0-9_]+)">[^<]*</div>\s*<div class="field-items">\s*<span>(.*?)</span>',body,re.S)}
    name=fields.get('PRODUCT_OR_COMPONENT_TYPE')
    if not name:return []
    display={'Contactor':'接触器','Circuit breaker':'断路器','Thermal overload relay':'热过载继电器',
             'Miniature circuit breaker':'小型断路器','Push-button':'按钮'}.get(name,clean(name))
    return [dict(brand='Schneider Electric',name=display,model=code,order=code,
                 w=numeric(fields.get('WIDTH')),h=numeric(fields.get('HEIGHT')),d=numeric(fields.get('DEPTH')),
                 source=url,provider='施耐德产品规格页',evidence=clean(' · '.join(s for s in (code,name,fields.get('RANGE'),fields.get('DEVICE_SHORT_NAME')) if s)))]


def _supplier(query):
    url='https://plc-direct.com/search/suggest.json?'+urlencode({'q':query,'resources[type]':'product'})
    body,_=_fetch(url)
    results=[]
    for item in json.loads(body)['resources']['results']['products'][:10]:
        link=item.get('url','').split('?')[0]
        if not re.fullmatch('/products/[a-z0-9_-]+',link,re.I):continue
        title=clean(item.get('title'))
        brand=clean(item.get('vendor'))
        if not title:continue
        model=title.removesuffix(' '+brand).removeprefix(brand+' ').strip()
        if brand and ' '+brand.casefold() in model.casefold():
            model=model[:model.casefold().find(' '+brand.casefold())].strip()
        if len(model)>65:model=''
        results.append(dict(provider='PLC Direct 供应商',brand=brand,model=model,name=title,
                       evidence=title,source='https://plc-direct.com'+link,
                       note='供应商目录候选，请核对完整型号，并按厂家尺寸图补充缺项。'))
    return results


@lru_cache(maxsize=32)
def _online(query,period):
    code=re.sub(r'\s','',query.upper())
    results=[]
    failed=[]
    with ThreadPoolExecutor(2) as pool:
        for name,job in [('厂家',pool.submit(manufacturer,code)),('供应商',pool.submit(_supplier,query))]:
            try:results.extend(job.result())
            except (ValueError,KeyError,OSError,TypeError,AttributeError):
                failed.append(name)
    return results,failed


def search(query,brand):
    query=clean(query,80)
    if len(query)<2 or not re.fullmatch(r'[\w .,+/#()-]+',query):raise ValueError('请输入至少两个字的关键词或型号')
    hits,failed=_online(query,int(monotonic()//900))
    hits=list(hits)
    local=[]
    for entry in appearance.catalog().values():
        values=' '.join(str(entry.get(k) or '') for k in ('model','brand','name','order','group'))
        if query.casefold().replace(' ','') in values.casefold().replace(' ',''):
            local.append(dict(provider='本机资料库',brand=entry['brand'],name=entry['name'],model=entry['model'],
                              order=entry['order'],source=entry.get('doc') or entry.get('url','')))
    hits.extend(local[:15])
    if brand:hits.sort(key=lambda d:brand.casefold() not in d.get('brand','').casefold())
    note='、'.join(failed)+'资料站暂时不可用。' if failed else ''
    if not hits:note+='没有找到相关条目，请换用完整订货号或从规格书导入。'
    return hits,note
