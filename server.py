"""离线工作台。仅绑定回环地址，所有写入限制在项目目录内。"""
import argparse
import io
import json
import mimetypes
import os
import re
import threading
import webbrowser
from datetime import datetime
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from pathlib import Path
from urllib.parse import unquote, urlsplit

if __package__:
    from .engine import analyze, validate
    from .library import blank, sample, wired_sample, uid
    from .appearance import catalog, catalog_parts
    from .io_fixture import opta_sample
    from .vcm_fixture import voice_sample
    from .procurement import plan
    from .configurator import configure
    from . import hardware,label_reader,oem_store,component_center
else:
    from engine import analyze, validate
    from library import blank, sample, wired_sample, uid
    from appearance import catalog, catalog_parts
    from io_fixture import opta_sample
    from vcm_fixture import voice_sample
    from procurement import plan
    from configurator import configure
    import hardware,label_reader,oem_store,component_center

ROOT=Path(__file__).resolve().parent
SAFE=re.compile(r'[A-Za-z0-9_-]{1,80}')
ASSET=re.compile(r'assets/[a-f0-9]{32}\.(?:stl|step|stp|ema|ems|png|jpe?g)')
LOCK=threading.RLock()


def encode(obj):
    return json.dumps(obj,ensure_ascii=False,allow_nan=False,indent=2).encode()


def slug(s):
    return re.sub(r'[^\w-]+','_',s)[:48]


class Storage:
    def __init__(self,home):
        self.home=home.resolve()
        self.registry=oem_store.Registry(self.home)
        self.components=component_center.Center(self.home)
        for name in ('projects','assets','exports'):
            (self.home/name).mkdir(parents=True,exist_ok=True)

    def file(self,key,rev):
        if not SAFE.fullmatch(key) or not SAFE.fullmatch(rev):
            raise ValueError('工程 ID 或修订号仅支持字母、数字、下划线或短横线')
        return self.home/'projects'/key/(rev+'.json')

    def load(self,key,rev):
        file=self.file(key,rev)
        if not file.is_file(): raise ValueError('未找到保存版本')
        return json.loads(file.read_text('utf-8')),str(file.stat().st_mtime_ns)

    def parent(self,p):
        return self.load(p['id'],p['parent'])[0] if p['parent'] else None

    def index(self):
        result=[]
        for f in sorted((self.home/'projects').glob('*/*.json'),key=lambda f:f.stat().st_mtime,reverse=True):
            try:
                p=json.loads(f.read_text('utf-8'))
                result.append({k:p[k] for k in ('id','revision','parent','title','number','cabinet','date','status')})
            except (ValueError,KeyError): continue
        return result

    def save(self,p,stamp=None):
        validate(p)
        file=self.file(p['id'],p['revision'])
        if file.exists():
            old,s=self.load(p['id'],p['revision'])
            if old==p: return s
            if stamp!=s: raise ValueError('同名版本已存在或已由另一窗口更新。请重开或另存版本')
            if old['parent']!=p['parent']: raise ValueError('来源版本不能改变')
            if old['status']=='正式' or any(item['id']==p['id'] and item['parent']==p['revision'] for item in self.index()):
                raise ValueError('正式版及已派生的来源版本受保护，请另存新版本')
        elif stamp: raise ValueError('原文件已变动，请另存工程')
        if p['parent']==p['revision']: raise ValueError('修订号与来源版本相同')
        info=analyze(p,self.parent(p))
        if p['status']=='正式' and (not p['reviewer'].strip() or info['issues']):
            raise ValueError('须完成资料核对、清除问题并填写电气负责人才能标为正式')
        file.parent.mkdir(exist_ok=True)
        tmp=file.with_suffix('.'+uid()+'.tmp')
        try:
            with tmp.open('xb') as fh:
                fh.write(encode(p))
                fh.flush()
                os.fsync(fh.fileno())
            os.replace(tmp,file)
        finally:
            tmp.unlink(missing_ok=True)
        return str(file.stat().st_mtime_ns)

    def action(self,action,b):
        with self.registry.bind():
            return self._action(action,b)

    def _action(self,action,b):
        if action=='parts-library':return dict(parts=self.components.library())
        if action=='parts-lookup':return self.components.preview('model',query=b)
        if action=='parts-search':return self.components.preview('search',query=b)
        if action=='parts-edit':return self.components.preview('library',query=b)
        if action=='parts-confirm':return self.components.commit(b)
        if action=='parts-cancel':
            with self.components.lock:self.components.pending.pop(b.get('token'),None)
            return {}
        if action.startswith('switchgear-'):
            if __package__: from . import switchgear
            else: import switchgear
            return switchgear.handle(self.home,action.removeprefix('switchgear-'),b)
        if action=='enrich':return self.registry.enrich(b)
        if action=='ocr-candidates':return hardware.candidates(b['text'])
        if action=='identify':return hardware.identify(b.get('stock',''))
        if action=='manual':return hardware.lookup_with_context(b.get('model'),b.get('context',{}))
        if action=='configure':
            return configure(b.get('requirement',''),b.get('stock',''))
        if action=='procure':
            validate(b['p'])
            return plan(b['p'])
        if action=='catalog':
            return dict(products=catalog(),parts=catalog_parts())
        if action=='eplan-status':
            if __package__: from .eplan import detect_eplan29
            else: from eplan import detect_eplan29
            return detect_eplan29()
        if action=='eplan-build':
            if __package__: from .eplan import build_adapter
            else: from eplan import build_adapter
            return build_adapter(str(b.get('platformBin','')).strip().strip('"'))
        if action=='eplan-import':
            if __package__: from .eplan import import_native
            else: from eplan import import_native
            now=datetime.now().strftime('%Y%m%d-%H%M%S-%f')
            out=self.home/'exports'/('eplan_import_'+now)
            res=import_native(str(b.get('path','')).strip().strip('"'),out,
                              variant_bin=str(b.get('variantBin','')).strip().strip('"'))
            p=res['project']
            validate(p)
            return dict(p=p,analysis=analyze(p),stamp=None,report=res['report'],rawFile=res['rawFile'])
        if action=='new':
            mode=b.get('sample')
            if mode in ('servo','dual'):
                if __package__:from . import servo_panel
                else:import servo_panel
                req=servo_panel.recipe('双轴伺服' if mode=='dual' else '')['example']
                self.registry.enrich(dict(requirement=req))
                return configure(req)
            p=voice_sample() if mode=='voice' else opta_sample() if mode=='opta' else wired_sample() if mode=='wired' else sample() if mode else blank()
            return dict(p=p,analysis=analyze(p),stamp=None)
        if action=='index': return self.index()
        if action in ('load','export','eplan','tables'):
            p,s=self.load(b['id'],b['revision'])
            a=analyze(p,self.parent(p))
            if action=='load':return dict(p=p,stamp=s,analysis=a)
            if s!=b['stamp']: raise ValueError('保存版本已变化，重新打开后再导出')
            now=datetime.now().strftime('%Y%m%d-%H%M%S-%f')
            prefix='_'.join(slug(p[k]) for k in ('number','cabinet','revision'))
            out=self.home/'exports'/(prefix+'_'+action+'_'+now)
            out.mkdir()
            if action=='eplan':
                if __package__: from .eplan import prepare, export_native
                else: from eplan import prepare, export_native
                if b.get('native'):
                    result=export_native(
                        out,p,a,
                        variant_bin=str(b.get('variantBin','')).strip().strip('"'),
                        template_zw9=str(b.get('templateZw9','')).strip().strip('"'),
                        macro_root=str(b.get('macroRoot','')).strip().strip('"') or str(self.home),
                    )
                else:
                    result=prepare(out,p,a)
            else:
                if __package__: from .production import export_package,export_tables
                else: from production import export_package,export_tables
                files=export_package(out,p,a,asset_root=self.home) if action=='export' else export_tables(out,p,a)
                result=dict(files=[Path(name).name for name in files],status=p['status']+' · 已在本机导出')
            return {**result,'directory':str(out),'folder':out.name}
        p=b['p']
        if action=='save': return dict(stamp=self.save(p,b.get('stamp')))
        if action=='analyze': return analyze(p,self.parent(p))
        raise ValueError('未知操作')


class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args): pass

    def send_data(self,data,kind='application/json; charset=utf-8',status=200,download=False):
        self.send_response(status)
        self.send_header('Content-Type',kind)
        self.send_header('Cache-Control','no-store')
        self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('Content-Security-Policy',"default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; frame-ancestors 'none'; object-src 'none'")
        if download:self.send_header('Content-Disposition','attachment')
        self.send_header('Content-Length',str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def local(self):
        port=self.server.server_port
        return self.headers.get('Host') in (f'127.0.0.1:{port}',f'localhost:{port}')

    def do_GET(self):
        if not self.local():return self.send_error(403)
        key=unquote(urlsplit(self.path).path).lstrip('/') or 'index.html'
        store=self.server.store
        if key.startswith('oem/'):
            bits=key.split('/')
            file=store.registry.image(*bits[1:]) if len(bits)==3 else None
            if file is None:return self.send_error(404)
            root=store.registry.root
        elif key.startswith('exports/') and len(key.split('/'))>=3 and key.endswith(('.xlsx','.pdf','.json','.csv','.txt','.elk','.zw1')):
            root=store.home/'exports'
            file=store.home/key
        elif ASSET.fullmatch(key):
            root=store.home/'assets'
            file=store.home/key
        else:
            root=ROOT/'web'
            file=root/key
        if not file.resolve().is_relative_to(root) or not file.is_file():
            return self.send_error(404)
        kind=mimetypes.guess_type(key)[0] or 'application/octet-stream'
        self.send_data(file.read_bytes(),kind,download=key.startswith('exports/'))

    def do_POST(self):
        origin=self.headers.get('Origin')
        if not self.local() or (origin and origin!='http://'+self.headers['Host']) or self.headers.get('X-Workbench')!='local':
            return self.send_error(403)
        try:
            size=int(self.headers.get('Content-Length','0'))
            if size<1 or size>32*1024*1024: raise ValueError('文件为空或超过 32 MB')
            data=self.rfile.read(size)
            key=urlsplit(self.path).path
            if key=='/api/parts-template':
                return self.send_data(component_center.readers.excel_template(),
                    'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',download=True)
            elif key=='/api/parts-asset':
                body=json.loads(data)
                blob=self.server.store.components.asset(body)
                return self.send_data(blob,'image/jpeg' if body['key']=='photoFile' else 'application/octet-stream')
            elif key.startswith('/api/parts-read/'):
                ext=key.split('/')[-1]
                name=unquote(self.headers.get('X-Filename',''))
                with self.server.store.registry.bind():
                    result=self.server.store.components.preview(ext,data,name)
            elif key=='/api/read-label':
                result=label_reader.read_label(data)
                result['candidates']=self.server.store.action('ocr-candidates',result)
            elif key.startswith('/asset/') and key[7:] in ('stl','stp','step','ema','ems','png','jpg','jpeg'):
                if key[7:] in ('png','jpg','jpeg'):
                    from PIL import Image
                    try:
                        with Image.open(io.BytesIO(data)) as img:
                            if img.format != ('PNG' if key.endswith('png') else 'JPEG') or img.width * img.height > 25000000:
                                raise ValueError('请选用 2500 万像素以内、扩展名与内容一致的 PNG 或 JPEG')
                            img.load()
                    except (OSError, Image.DecompressionBombError) as exc:
                        raise ValueError('无法读取器件照片') from exc
                rel='assets/'+uid()+'.'+key[7:]
                with (self.server.store.home/rel).open('xb') as f:f.write(data)
                result=dict(file=rel)
            else:
                obj=json.loads(data)
                action=key.removeprefix('/api/')
                if action in ('identify','manual','configure','enrich','parts-lookup','parts-search'):
                    result=self.server.store.action(action,obj)
                else:
                    with LOCK: result=self.server.store.action(action,obj)
            self.send_data(encode(result))
        except (TypeError,KeyError,ValueError,AttributeError,IndexError,OverflowError,RecursionError) as e:
            self.send_data(encode(dict(error='请核对工程字段 · '+str(e)[:300])),status=400)
        except Exception as e:
            self.send_data(encode(dict(error='操作未完成 · '+str(e)[:300])),status=500)


def serve():
    parser=argparse.ArgumentParser()
    parser.add_argument('--port',type=int,default=8765)
    default_data=Path.cwd()/'workspace' if __package__ else ROOT/'workspace'
    parser.add_argument('--data',type=Path,default=default_data)
    parser.add_argument('--open',action='store_true')
    args=parser.parse_args()
    http=ThreadingHTTPServer(('127.0.0.1',args.port),Handler)
    http.store=Storage(args.data)
    addr=f'http://127.0.0.1:{http.server_port}/'
    print('电控柜设计工作台  '+addr+'    按 Ctrl+C 停止',flush=True)
    if args.open:webbrowser.open(addr)
    try:http.serve_forever()
    except KeyboardInterrupt: pass
    finally:http.server_close()


if __name__=='__main__':serve()
