"""按完整型号读取原厂规格。只返回检索证据，不给工程增加端子或连线。"""
from functools import lru_cache
import gzip
from html.parser import HTMLParser
from http.client import IncompleteRead
from io import BytesIO
from pathlib import Path
import re
import shutil
import subprocess
import ssl
from time import monotonic
import unicodedata
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, HTTPSHandler, Request, build_opener

if __package__:
    from .hardware import catalog,scoped_cache
else:
    from hardware import catalog,scoped_cache


# 厂家域名由本机安装目录维护。表单和下载的产品页不能添加来源。
_HOSTS = frozenset((Path(__file__).parent/'profiles'/'trusted-hosts.txt').read_text('utf-8').split())
_MEANWELL = re.compile(r"(?:NDR|EDR|MDR|HDR|SDR|TDR|WDR|DR|LRS|RSP|RS)-[1-9][0-9]{0,3}-[1-9][0-9]{0,2}(?:\.[0-9])?")
_SIEMENS = re.compile(r"(?:6ES7[0-9A-Z]{3}|6EP[0-9A-Z]{4}|6ED[0-9A-Z]{4}|6AV[0-9A-Z]{4}|6SL[0-9A-Z]{4}|3R[TV][0-9]{4})-[0-9A-Z]{5}(?:-[0-9A-Z]{4})?")
_SCHNEIDER = re.compile(r"(?:XB[45]|ZB[45]|LC1D|GV2[MP]|RXM[24]|LADN|A9[AFID])[A-Z0-9]{3,10}")
_LIMIT = 8 * 1024 * 1024


def _norm(value):
    return " ".join(unicodedata.normalize("NFKC", value).upper().split())


def _allowed(url):
    target = urlsplit(url)
    return target.scheme == "https" and target.netloc in _HOSTS and "\\" not in url


@scoped_cache
def _aliases():
    records = {}
    for key, item in catalog().items():
        url = item.get("doc", "").partition("#")[0]
        if key == "vcmp-qf":
            url = "https://catalogo-generale.abb.com/interruttori-magnetotermici/interruttori-magnetotermici/S465908"
        if not url:
            continue
        code = _norm(item["order"] or item["model"])
        for name in (item["model"], code):
            records[_norm(name)] = (code, item["brand"], item["model"], url)
    return records


def _resolve(model):
    if not isinstance(model, str) or len(model) > 90:
        return None
    code = _norm(model)
    item = _aliases().get(code)
    if item:
        code, brand, title, url = item
    if _SIEMENS.fullmatch(code):
        url = f"https://mall.industry.siemens.com/goos/catalog/Pages/mmpdata.ashx?MLFB1={code}&lang=en"
        return code, "西门子 Siemens", title if item else code, url
    if item and _allowed(url):
        return item
    if _MEANWELL.fullmatch(code):
        series = code.rsplit("-", 1)[0]
        return code, "明纬 MEAN WELL", code, f"https://www.meanwell.com/Upload/PDF/{series}/{series}-SPEC.PDF"
    if _SCHNEIDER.fullmatch(code):
        return code, "施耐德 Schneider Electric", code, f"https://www.proface.com/en/product/spec/{code}"


def supports(model: str) -> bool:
    """仅判断是否有对应检索渠道，不访问网络。"""
    return _resolve(model) is not None


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _fetch(url, *, full=False):
    if not _allowed(url):
        raise ValueError("不支持的来源")
    import certifi

    context = ssl.create_default_context()
    context.load_verify_locations(certifi.where())
    context.set_alpn_protocols(["http/1.1"])
    opener = build_opener(_NoRedirect(), HTTPSHandler(context=context))
    # 菲尼克斯部分地区站不接受压缩请求，标题已含完整型号与订货号。
    phoenix = urlsplit(url).hostname == "www.phoenixcontact.com"
    request = Request(url, headers={} if phoenix else {"Accept-Encoding": "gzip"})
    limit=32*1024*1024 if full else _LIMIT
    # 菲尼克斯部分页面会中断 urllib 分块响应，先用系统 curl 读取完整资料。
    if phoenix and full and (curl:=shutil.which('curl')):
        try:
            response=subprocess.run([curl,'-q','--silent','--fail','--globoff','--proto','=https',
                                     '--max-time','40','--max-filesize',str(limit),'--url',url],
                                    stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,timeout=45)
        except subprocess.TimeoutExpired as exc:
            raise TimeoutError('厂家资料请求超时') from exc
        complete=(response.stdout.startswith(b'%PDF-') if urlsplit(url).query=='type=pdf'
                  else response.stdout.rstrip().lower().endswith(b'</html>'))
        if response.returncode==0 and len(response.stdout)<=limit and complete:
            return response.stdout
    timeout = monotonic() + 50
    data = bytearray()
    with opener.open(request, timeout=35 if full else 8) as response:
        if response.status != 200 or int(response.headers.get("Content-Length", 0)) > limit:
            raise ValueError("原厂资料无法读取或过大")
        while len(data) <= limit:
            if monotonic() > timeout:
                raise TimeoutError
            try:
                block = response.read1(65536)
            except IncompleteRead as exc:
                raise OSError('厂家资料传输中断') from exc
            if not block:
                break
            data.extend(block)
            if phoenix and not full and b"</title>" in data:
                break
        if full and response.headers.get("Content-Length") and len(data)!=int(response.headers["Content-Length"]):
            raise OSError('厂家资料传输不完整')
        if len(data) <= limit and response.headers.get("Content-Encoding") == "gzip":
            with gzip.GzipFile(fileobj=BytesIO(data)) as stream:
                data = stream.read(limit + 1)
    if len(data) > limit:
        raise ValueError("资料过大")
    return bytes(data)


def _matches(text, code):
    pattern = re.escape(code).replace(r"\ ", r"\s+")
    return re.search(r"(?<![A-Z0-9/-])" + pattern + r"(?![A-Z0-9/-]|[.,][0-9])", _norm(text))


def _outputs(page, code):
    """同一规格表必须列数一致，且电压与型号后缀相符。"""
    rows = {}
    for line in page.splitlines():
        line = _norm(line)
        for key in ("MODEL", "DC VOLTAGE", "RATED CURRENT", "RATED POWER"):
            if line.startswith(key + " "):
                if key in rows:
                    return {}
                rows[key] = line[len(key):].split()
    models = rows.get("MODEL", [])
    if models.count(code) != 1 or not all(_MEANWELL.fullmatch(x) for x in models):
        return {}
    index = models.index(code)
    values = {}
    for label, unit, key in (("DC VOLTAGE", "V", "output_v"), ("RATED CURRENT", "A", "current_a"),
                             ("RATED POWER", "W", "power_w")):
        cells = rows.get(label, [])
        if len(cells) != len(models) or not all(re.fullmatch(r"[0-9]+(?:\.[0-9]+)?" + unit, s) for s in cells):
            return {}
        values[key] = float(cells[index][:-1])
    if any(float(x.rsplit("-", 1)[1]) != float(y[:-1]) for x, y in zip(models, rows["DC VOLTAGE"])):
        return {}
    return values


def _pdf(data, code, host):
    from pypdf import PdfReader

    doc = PdfReader(BytesIO(data))
    meanwell = host == "www.meanwell.com"
    for n, page in enumerate(doc.pages[:3 if meanwell else 8], start=1):
        text = page.extract_text(extraction_mode="layout" if meanwell else "plain")
        # 部分原厂规格表使用私用区映射的 ASCII 字形。
        text = text.translate({i: i-0xf000 for i in range(0xf020, 0xf07f)})
        if not _matches(text, code):
            continue
        evidence = f"原厂 PDF 第 {n} 页列有 {code}"
        facts = {}
        if meanwell:
            if not any(_norm(row).startswith("MODEL ") and code in _norm(row).split() for row in text.splitlines()):
                continue
            facts = _outputs(text, code)
            if facts:
                evidence += (f" · 直流输出 {facts['output_v']:g} V，额定电流 {facts['current_a']:g} A，"
                             f"额定功率 {facts['power_w']:g} W")
        return evidence, facts, f"#page={n}"
    return "", {}, ""


class _Page(HTMLParser):
    def __init__(self):
        super().__init__()
        self.hidden = False
        self.heading = False
        self.titles = []
        self.body = []

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style", "noscript"):
            self.hidden = True
        if tag in ("title", "h1"):
            self.heading = True

    def handle_endtag(self, tag):
        if tag in ("script", "style", "noscript"):
            self.hidden = False
        if tag in ("title", "h1"):
            self.heading = False

    def handle_data(self, data):
        if not self.hidden and data.strip():
            self.body.append(data.strip())
            if self.heading:
                self.titles.append(data.strip())


def _html(data, code, host):
    page = _Page()
    page.feed(data.decode("utf-8", errors="replace"))
    body = " ".join(" ".join(page.body).split())
    title = next((h for h in page.titles if _matches(h, code)), "")
    if host == "mall.industry.siemens.com":
        if not _matches(body, code) or not re.search(r"Supply voltage|General information|Product type designation|Technical data", body, re.I):
            return "", {}, ""
        title = body[body.upper().find(code):].partition("General information")[0]
        dims = {}
        section = re.search(r'\bDimensions\s+Width\s+([\d.,]+)\s*mm\s+Height\s+([\d.,]+)\s*mm\s+Depth\s+([\d.,]+)\s*mm\b',body,re.I)
        if section and all(re.fullmatch(r'\d+(?:[.,]\d+)?',n) for n in section.groups()):
            dims = {key:float(n.replace(',','.')) for key,n in zip('whd',section.groups())}
        io = re.search(r"(\d+) DI ([0-9.]+) V DC; (\d+) DO ([0-9.]+) V DC; (\d+) AI ([0-9.-]+) V DC", title)
        if io:
            di, vin, do, vout, ai, voltage = io.groups()
            return (f"原厂产品页 · {code} · 数字输入 {di} 路 DC {vin} V，数字输出 {do} 路 DC {vout} V，"
                    f"模拟输入 {ai} 路 DC {voltage} V"), {"di": int(di), "do": int(do), "ai": int(ai), **dims}, ""
        if dims:return f"原厂产品页 · {code} · 外形尺寸",dims,""
    elif host == "www.proface.com":
        if not title or "Product or component type" not in body:
            return "", {}, ""
        title = body[body.find(title):].partition(" Main ")[0]
    elif host == "catalogo-generale.abb.com":
        if not (_matches(body, code) and _matches(body, "S202 C16")):
            return "", {}, ""
        title = f"S202-C16 · {code}"
        if _matches(body, "S202 C16 INTERRUTTORE AUTOMATICO 6KA 2P"):
            title += " · 双极断路器，6 kA"
    if not title or re.search(r"not found|404 error|access denied", title, re.I):
        return "", {}, ""
    return "原厂产品页 · " + " ".join(title.split()[:22])[:175], {}, ""


@lru_cache(maxsize=128)
def _read(code, url, period):
    data = _fetch(url)
    host = urlsplit(url).hostname
    if data.startswith(b"%PDF-"):
        return _pdf(data, code, host)
    if url.lower().endswith(".pdf"):
        raise ValueError("原厂未返回 PDF")
    return _html(data, code, host)


def lookup(model: str) -> dict:
    """仅 verified 表示原厂资料列有完整型号，不代表已核验端子定义。"""
    result = dict(model=model.strip()[:90] if isinstance(model, str) else "", brand="", title="",
                  source="", url="", status="unsupported", verified=False, facts={},
                  evidence="暂无该型号的原厂检索渠道，请核对完整型号或订货号。")
    try:
        # 已入库的厂家档案保留采集时间和来源，离线重复配柜无需重下资料。
        if isinstance(model,str):
            if __package__:from . import oem_rules
            else:import oem_rules
            entry=next((d for d in catalog().values() if
                        _norm(model) in (_norm(d['order']),_norm(d['model']))),None)
            if entry and (ref:=oem_rules.evidence(entry)):
                url=ref[1]['link']
                return dict(result,brand=entry['brand'],title=entry['model'],url=url,
                            source=urlsplit(url).hostname,status="verified",verified=True,
                            evidence=ref[1]['reference'],facts=entry.get('facts',{}))
            if entry and entry.get('localKey'):
                return dict(result,brand=entry['brand'],title=entry['model'],url=entry['doc'],
                            source=urlsplit(entry['doc']).hostname,status="verified",verified=True,
                            evidence=f"原厂入库记录 · {entry['collected']} · {entry['dimensionSource']}",
                            facts=entry['facts'])
        item = _resolve(model)
        if not item:
            return result
        code, brand, title, url = item
        result.update(brand=brand, title=title, url=url, source=urlsplit(url).hostname)
        evidence, facts, fragment = _read(code, url, int(monotonic() // 1800))
        if evidence:
            result.update(status="verified", verified=True, url=url + fragment, evidence=evidence, facts=dict(facts))
        else:
            result.update(status="unverified", evidence="已读取原厂资料，未能确认完整型号或订货号。")
    except Exception:
        result.update(status="unavailable", evidence="暂时无法读取原厂资料，可打开原厂链接核对。")
    return result
