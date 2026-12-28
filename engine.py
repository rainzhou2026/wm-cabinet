"""共享布局、路径、下料和差异计算。工程只存稳定 ID 及人工输入。"""
import heapq
import json
from collections import defaultdict, Counter
from itertools import combinations
from math import isfinite
import re


def size(dev):
    return (dev['h'],dev['w']) if dev['rotation'] in (90,270) else (dev['w'],dev['h'])


def world(dev,x,y):
    u,v={0:(x,y),90:(dev['h']-y,x),180:(dev['w']-x,dev['h']-y),270:(y,dev['w']-x)}[dev['rotation']]
    return round(dev['x']+u,4),round(dev['y']+v,4)


def bounds(d):
    w,h=size(d)
    return d['x'],d['y'],d['x']+w,d['y']+h


def door_split(p):
    face=p['door']
    if face.get('mode')=='double':
        return face['w']/2 if face.get('split') is None else face['split']


def door_leaf(p,d):
    split=door_split(p)
    if d['face']!='door' or split is None:return None
    x,_,right,_=bounds(d)
    if right<=split:return 'left'
    return 'right' if x>=split else 'cross'


def hinge_at(p,face,leaf):
    hinge=p['hinge']
    right=leaf=='right'
    y=hinge.get('rightY') if right else None
    length=hinge.get('rightLength') if right else None
    return ((p[face]['w'] if right else 0,hinge['y'] if y is None else y),
            hinge['length'] if length is None else length)


def validate(p):
    """拒绝损坏的结构。未匹配端点、缺参数与其他设计冲突保留给问题列表。"""
    if not isinstance(p,dict) or p.get('schemaVersion')!=1 or p.get('units')!='mm':
        raise ValueError('仅支持 schemaVersion 1，单位 mm 的工程')
    def string(o,*keys):
        if any(not isinstance(o[k],str) or len(o[k])>2048 or any(ord(c)<32 for c in o[k]) for k in keys):
            raise ValueError('检查文本字段 '+','.join(keys))
    def numeric(o,*keys,low=-100000,nullable=False):
        for k in keys:
            v=o[k]
            if nullable and v is None: continue
            if type(v) not in (int,float) or not isfinite(v) or not low<=v<=1000000:
                raise ValueError(k+' 的数值超出范围')
    for key in ('stock','requirement','scope','checks'):
        value=p.get(key,'')
        if not isinstance(value,str) or len(value)>16000 or any(ord(c)<32 and c not in '\r\n\t' for c in value):
            raise ValueError('需求或库存文本无效')
    records=p.get('siteChecks',{})
    if not isinstance(records,dict) or len(records)>1000:raise ValueError('现场记录格式无效')
    for key,row in records.items():
        if not isinstance(row,dict) or len(key)>120:raise ValueError('现场核对记录无效')
        string(row,'token','note')
        if 'value' in row:numeric(row,'value',low=.001,nullable=True)
    if 'doorHeader' in p:numeric(p,'doorHeader',low=0)
    notes=p.get('selectionNotes',{})
    if not isinstance(notes,dict) or not all(isinstance(row,list) and len(row)==2 and
        all(isinstance(s,str) and len(s)<2048 for s in row) for row in notes.values()):
        raise ValueError('选型记录无效')
    manual=p.get('manualResults',[])
    if not isinstance(manual,list):raise ValueError('厂家资料无效')
    for entry in manual:
        if not isinstance(entry,dict) or not isinstance(entry.get('model'),str):raise ValueError('资料型号缺失')
        for key in ('model','url','evidence','fit','reason'):
            if not isinstance(entry.get(key,''),str) or len(entry.get(key,''))>4096:raise ValueError('资料字段无效')
    if not isinstance(p.get('extras',[]),list): raise ValueError('附件清单无效')
    for extra in p.get('extras',[]):
        string(extra,'name','model','order','brand','tag','unit','supplier','note')
        numeric(extra,'qty',low=.0001)
    bridges=p.get('bridges',[])
    if not isinstance(bridges,list): raise ValueError('桥接清单无效')
    for b in bridges:
        string(b,'label','order')
        if not isinstance(b['ids'],list) or len(b['ids'])<2 or not all(isinstance(x,str) for x in b['ids']):
            raise ValueError('桥接端子组无效')
    string(p,'id','number','title','cabinet','revision','parent','date','reviewer','status')
    if not all(p[k].strip() for k in ('id','number','cabinet','revision','title')) or p['status'] not in ('草稿','正式'):
        raise ValueError('工程标识或状态无效')
    for s in ('panel','door'): numeric(p[s],'w','h',low=1)
    numeric(p,'depth',low=1)
    numeric(p['hinge'],'y','length',low=0)
    if p['door'].get('mode','single') not in ('single','double'):
        raise ValueError('柜门形式须为单开门或双开门')
    if 'split' in p['door']:numeric(p['door'],'split',low=0,nullable=True)
    for k in ('rightY','rightLength'):
        if k in p['hinge']:numeric(p['hinge'],k,low=0,nullable=True)
    split=door_split(p)
    if split is not None and not 0<split<p['door']['w']:
        raise ValueError('左门宽必须大于零且小于柜门总宽')
    numeric(p['entry'],'x','y')
    if not isinstance(p['rules'],dict) or any(not isinstance(p[k],list) for k in ('devices','wires','library','feedback')):
        raise ValueError('缺少器件库或回路配置')
    rules=p["rules"]
    if (not isinstance(rules.get("models"),list) or len(rules["models"])!=2
        or not isinstance(rules.get("roles"),list) or not rules["roles"]
        or any(not isinstance(r,list) or len(r)!=2 for r in rules["roles"])
        or not all(isinstance(k,str) for k in rules["models"]+sum(rules["roles"],[]))):
        raise ValueError("检查回路模板的型号与端点角色")
    if 'airGuide' in p:
        ag=p['airGuide']
        if not isinstance(ag,dict):raise ValueError('导风板定义无效')
        numeric(ag,'x','y',low=0)
        numeric(ag,'w','h','d',low=.1)
        if ag['x']+ag['w']>p['panel']['w'] or ag['y']+ag['h']>p['panel']['h']:raise ValueError('导风板越界')
    if 'feedbackExit' in p:
        numeric(p,'feedbackExit',low=0)
        if p['feedbackExit']>p['panel']['w']:raise ValueError('反馈线出口超出安装板')
    if 'bridgeSets' in rules:
        if not isinstance(rules['bridgeSets'],list) or any(not isinstance(row,list) or len(row)<3 or
                not all(isinstance(x,str) for x in row) for row in rules['bridgeSets']):
            raise ValueError('回路桥接定义无效')
    if 'connections' in rules:
        if not isinstance(rules['connections'],list):raise ValueError('回路端点表无效')
        for row in rules['connections']:
            if (not isinstance(row,dict) or not isinstance(row.get('spec'),dict)
                    or not isinstance(row.get('ends'),list) or len(row['ends'])!=2
                    or any(not isinstance(e,list) or len(e)!=8 or not all(isinstance(v,str) for v in e) for e in row['ends'])):
                raise ValueError('回路端子定义无效')
            string(row['spec'],'stage','no','signal')
    ids={p["id"]}
    def unique(o):
        s=o['id']
        if not isinstance(s,str) or not s or len(s)>128 or s in ids or not s.replace('-','').replace('_','').isalnum() or s in ('constructor','prototype'):
            raise ValueError('对象 ID 重复或不合法')
        ids.add(s)
    for group in ('devices','library'):
        for d in p[group]:
            unique(d)
            string(d,'tag','name','model','order','brand','mount','supplier','circuit','source','version','modelFile','macro','macro3d')
            if d['face'] not in ('panel','door','field') or d['kind'] not in ('drive','power','rail','duct','motor','custom','lamp','terminal','board') or d['rotation'] not in (0,90,180,270):
                raise ValueError('安装面、类型或旋转角度不支持')
            numeric(d,'w','h','d',low=0.01)
            numeric(d,'x','y')
            if 'catalogId' in d:
                string(d,'catalogId')
            if 'specs' in d:
                string(d,'specs')
            if d.get('photoFile','') != '' and not re.fullmatch(r'assets/[a-f0-9]{32}\.(?:png|jpe?g)',d['photoFile']):
                raise ValueError('请从器件属性关联有效的本地照片')
            for key in ('modelFile','macro','macro3d'):
                path=d[key]
                if path.startswith(('/','\\')) or '..' in path or ':' in path or '\\' in path:
                    raise ValueError('模型及宏须使用工程内相对路径')
            if type(d['confirmed'])!=bool: raise ValueError('器件核对状态无效')
            for h in d['holes']:
                numeric(h,'x','y')
                numeric(h,'d',low=0.01)
            if d['cutout']:
                numeric(d['cutout'],'x','y')
                numeric(d['cutout'],'w','h',low=0.01)
            for pin in d['pins']:
                unique(pin)
                string(pin,'no','layer','side','role','direction','source')
                numeric(pin,'x','y')
                numeric(pin,'capacity',nullable=True,low=0)
                if 'leadY' in pin:numeric(pin,'leadY')
    for w in p['wires']:
        unique(w)
        string(w,'no','from','to','signal','color','material','bundle','cable','core','note','stage')
        if 'group' in w: string(w,'group')
        numeric(w,'area','extraA','extraB','slack',low=0,nullable=True)
        if 'outerDiameter' in w:
            numeric(w,'outerDiameter',low=.01,nullable=True)
            if (w['outerDiameter'] or 0)>100:raise ValueError('导线外径超出范围')
        if 'fieldLength' in w: numeric(w,'fieldLength',low=0.01,nullable=True)
        for key in ('via','lockPath'):
            if not isinstance(w[key],list) or any(not isinstance(v,str) for v in w[key]): raise ValueError('路径引用无效')
        if any(type(w[k])!=bool for k in ('included','confirmed','locked')): raise ValueError('导线状态无效')
    for f in p['feedback']: string(f,'object','text','state')


def dist(a,b):
    return abs(a[0]-b[0])+abs(a[1]-b[1])


def project(pt,seg):
    a,b=seg
    return tuple(min(max(pt[i],a[i]),b[i]) for i in (0,1))


def duct_joint(a,b,box_a,box_b):
    """在实际相接的槽口取一个公共点。两侧投影到槽心后仍按正交路径计长。"""
    left,top=max(box_a[0],box_b[0]),max(box_a[1],box_b[1])
    right,bottom=min(box_a[2],box_b[2]),min(box_a[3],box_b[3])
    dx,dy=right-left,bottom-top
    # 只容许浮点舍入误差。隔空、仅碰角和并排贴边均不能跨槽。
    eps=1e-8
    if min(dx,dy)<-eps or max(dx,dy)<=eps:
        return None
    ha=a[0][1]==a[1][1]
    hb=b[0][1]==b[1][1]
    if ha==hb:
        if ha and a[0][1]==b[0][1]:
            return left,a[0][1]
        if not ha and a[0][0]==b[0][0]:
            return a[0][0],top
        if (dx if ha else dy)>eps:
            return None
        return (left+right)/2,(top+bottom)/2
    h,v=(a,b) if ha else (b,a)
    return min(max(v[0][0],left),right),min(max(h[0][1],top),bottom)


class Network:
    """沿线槽中心线分段。接点只接入最近的槽，断开时不会跳到远处线槽。"""
    def __init__(self,p):
        self.p=p
        self.parts={d['id']:d for d in p['devices']}
        self.leaves={i:door_leaf(p,d) for i,d in self.parts.items()}
        self.pins={t['id']:(d,t) for d in p['devices'] for t in d['pins']}
        self.segs={'panel':{},'door':{}}
        self.boxes={}
        for i,d in self.parts.items():
            if d['kind']!='duct' or d['face']=='field': continue
            self.boxes[i]=bounds(d)
            a,b,c,e=self.boxes[i]
            if c-a>e-b: b=e=(b+e)/2
            else: a=c=(a+c)/2
            self.segs[d['face']][i]=((a,b),(c,e))

    def section(self,face,start,end,via,lock,exits=None,channel=None,leaf=None):
        segs=self.segs[face]
        if leaf:
            segs={k:v for k,v in segs.items() if self.leaves[k]==leaf}
        if channel:
            allowed=(None,'aux','control') if channel=='aux' else (None,channel)
            segs={k:v for k,v in segs.items() if self.parts[k].get('channel') in allowed}
        title='安装板' if face=='panel' else {'left':'左门','right':'右门'}.get(leaf,'柜门')
        if not segs:
            if leaf:
                crossing=[self.parts[k]['tag'] for k in self.segs['door'] if self.leaves[k]=='cross']
                if crossing:
                    raise ValueError(title+'无可用线槽，'+'、'.join(crossing)+' 跨越双开门中缝，请按门扇分开布置')
            raise ValueError(title+'没有线槽')
        nodes={k:set(v) for k,v in segs.items() if not self.parts[k].get('disabled')}
        def entry(pt):
            # 按端子实际出线方向选槽，避免朝侧槽横穿一排相邻螺钉。
            direction=(exits or {}).get(pt)
            choices=[]
            if direction:
                axis,sign=direction
                for key,seg in segs.items():
                    u=project(pt,seg)
                    if u[1-axis]==pt[1-axis] and (u[axis]-pt[axis])*sign>0:
                        choices.append(key)
            k=min(choices or segs,key=lambda i:dist(pt,project(pt,segs[i])))
            q=project(pt,segs[k])
            if k not in nodes: raise ValueError(self.parts[k]['tag']+' 线槽已断开')
            if (pt[0]==0 or (door_split(self.p) and pt[0]==self.p[face]['w'])) and dist(pt,q)>80:
                raise ValueError(title+'过门点未接入线槽')
            nodes[k].add(q)
            return q,k
        a,first=entry(start)
        b,last=entry(end)
        if lock and (first!=lock[0] or last!=lock[-1] or set(lock)-nodes.keys()):
            raise ValueError(title+'锁定的线槽路径失效，请解锁重选')
        if lock: nodes={k:v for k,v in nodes.items() if k in lock}
        graph=defaultdict(list)
        def connect(u,v,k):
            if u!=v:
                graph[u].append((v,k))
                graph[v].append((u,k))
        for i,j in combinations(nodes,2):
            joint=duct_joint(segs[i],segs[j],self.boxes[i],self.boxes[j])
            if joint is None: continue
            for k in (i,j):
                foot=project(joint,segs[k])
                nodes[k].add(foot)
                connect(foot,joint,k)
        stops=[a]
        for k in via:
            if k not in nodes:
                tag=self.parts.get(k,{}).get('tag','')
                raise ValueError(f'{title}必经线槽已断开或不可用 · {tag}，请检查必经线槽设置')
            u,v=segs[k]
            mid=((u[0]+v[0])/2,(u[1]+v[1])/2)
            nodes[k].add(mid)
            stops.append(mid)
        stops.append(b)
        for k,s in nodes.items():
            seq=sorted(s)
            for u,v in zip(seq,seq[1:]):
                connect(u,v,k)
        route=[start,(start[0],a[1]),a]
        path=[first]
        stop_ids=[first,*via,last]
        for index,(src,dst) in enumerate(zip(stops,stops[1:])):
            prev={src:None}
            queue=[(0,src)]
            best={src:0}
            while queue:
                n,u=heapq.heappop(queue)
                if u==dst: break
                if n>best[u]: continue
                for v,k in graph[u]:
                    alt=n+dist(u,v)
                    if alt<best.get(v,float('inf')):
                        prev[v]=(u,k)
                        best[v]=alt
                        heapq.heappush(queue,(alt,v))
            if dst not in prev:
                tags=' → '.join(self.parts[k]['tag'] for k in stop_ids[index:index+2])
                hint='请检查锁定路径或解锁重选' if lock else '请检查槽口是否接合、跨排竖槽是否缺失或停用'
                raise ValueError(f'{title}线槽不连通 · {tags}，{hint}')
            seq=[]
            while dst!=src:
                u,k=prev[dst]
                seq.append((dst,k))
                dst=u
            for pt,k in reversed(seq):
                route.append(pt)
                if path[-1]!=k: path.append(k)
        if last!=path[-1]: path.append(last)
        if lock and path!=lock: raise ValueError(title+'锁定路径改变，请解锁重选')
        route.extend([(end[0],b[1]),end])
        points=[dict(x=x,y=y,face=face) for i,(x,y) in enumerate(route) if not i or (x,y)!=route[i-1]]
        return points,path,sum(dist(a,b) for a,b in zip(route,route[1:]))

    def route(self,w):
        r=dict(points=[],path=[],length=None,cut=None,reason='',type='柜内线')
        if w['from'] not in self.pins or w['to'] not in self.pins:
            r['reason']='端子不存在，请重新指定'+('起点' if w['from'] not in self.pins else '终点')
            return r
        def end(k):
            d,t=self.pins[w[k]]
            return d['face'],world(d,t['x'],t['y']),self.leaves[d['id']]
        fa,a,la=end('from')
        fb,b,lb=end('to')
        if 'cross' in (la,lb):
            r['reason']='器件跨越双开门中缝，请先移至单扇门内'
            return r
        field='field' in (fa,fb)
        if field:
            r['type']='现场线'
            if fa==fb:
                r['reason']='现场段待测'
                return r
            point=self.p['entry']
            x=self.p.get('feedbackExit',point['x']) if w.get('group')=='enc' else point['x']
            if fa=='field':fa,a='panel',(x,point['y'])
            else:fb,b='panel',(x,point['y'])
        elif fa!=fb or la!=lb:r['type']='过门线'
        # 双门之间的导线必须经过两侧铰链和安装板，不能把活动门缝当成连续槽。
        if fa==fb and la!=lb:
            ha,na=hinge_at(self.p,'door',la)
            hb,nb=hinge_at(self.p,'door',lb)
            legs=[('door',a,ha,la),('panel',hinge_at(self.p,'panel',la)[0],hinge_at(self.p,'panel',lb)[0],None),
                  ('door',hb,b,lb)]
            length=na+nb
        elif fa!=fb:
            ha,length=hinge_at(self.p,fa,la or lb)
            hb,_=hinge_at(self.p,fb,la or lb)
            legs=[(fa,a,ha,la),(fb,hb,b,lb)]
        else:
            legs=[(fa,a,b,la)]
            length=0
        try:
            lock=w['lockPath'] if w['locked'] else []
            faces={(face,leaf) for face,_,_,leaf in legs}
            if any(k not in self.parts or self.parts[k]['kind']!='duct' or
                   (self.parts[k]['face'],self.leaves[k]) not in faces for k in w['via']+lock):
                raise ValueError('必经点或锁定线槽失效，请重选')
            for face,start,endpt,leaf in legs:
                local=lambda keys:[k for k in keys if k in self.segs[face] and self.leaves[k]==leaf]
                if w['locked'] and not local(lock): raise ValueError('锁定路线不完整，请重新选择')
                exits={}
                leads={}
                if self.p.get('fixture') in ('voice','assembled'):
                    for endpoint in ('from','to'):
                        d,t=self.pins[w[endpoint]]
                        directions=['上','右','下','左']
                        if d['face']==face and t['direction'] in directions:
                            side=(directions.index(t['direction'])+d['rotation']//90)%4
                            at=world(d,t['x'],t['y'])
                            if t.get('leadY'):
                                offset=world(d,t['x'],t['y']+t['leadY'])
                                leads[at]=offset
                                at=offset
                            exits[at]=[(1,-1),(0,1),(1,1),(0,-1)][side]
                channel=None
                if self.p.get('axisType')=='servo' and face=='panel':
                    channel='power' if w.get('group') in ('ac','field') else 'control'
                    if channel=='control' and any(self.pins[w[k]][0].get('auxDuct') for k in ('from','to')):
                        channel='aux'
                aa,bb=leads.get(start,start),leads.get(endpt,endpt)
                pts,path,n=self.section(face,aa,bb,local(w['via']),local(lock),exits,channel,leaf)
                if aa!=start:pts.insert(0,dict(x=start[0],y=start[1],face=face))
                if bb!=endpt:pts.append(dict(x=endpt[0],y=endpt[1],face=face))
                n+=dist(start,aa)+dist(endpt,bb)
                if leaf:
                    for pt in pts:pt['leaf']=leaf
                r['points'].extend(pts)
                r['path'].extend(path)
                length+=n
            if field:
                if not w.get('fieldLength'):
                    r['reason']='现场段待测'
                    return r
                length+=w['fieldLength']
            r['length']=round(length,3)
            slack=0 if w['included'] or len(legs)==1 else w['slack']
            if None in (w['extraA'],w['extraB'],slack):
                r['reason']='工艺或过门余量待核实'
            else: r['cut']=round(length+w['extraA']+w['extraB']+slack,3)
        except ValueError as exc:
            r.update(reason=str(exc),points=[],path=[])
        return r


def inspect(p,net,routes,audit,issues):
    detected={i['id'] for i in issues if i['level']=='冲突' and not i.get('site')}
    def depth(d):return audit['devices'].get(d['id'],{}).get('mountedDepth',d['d'])
    def add(obj,reason,basis='工程规则',level='冲突',related=None):
        issues.append(dict(id=obj['id'],level=level,reason=reason,basis=basis,related=related or []))
    def pending(o,why,basis): add(o,why,basis,'待核实')
    ds=p['devices']
    ws=p['wires']
    counts=Counter(w[k] for w in ws for k in ('from','to'))
    for group,key,label in [(ds,'tag','位号'),(ws,'no','线号')]:
        ns=Counter(o[key].strip().upper() for o in group)
        for o in group:
            val=o[key].strip().upper()
            if not val: add(o,label+'为空')
            elif ns[val]>1 and (key=='tag' or p['rules'].get('numbering')!='同电位共号'):
                add(o,label+'重复 · '+val,'项目编号规则')
    for face in ('panel','door'):
        if not 0<=p['hinge']['y']<=p[face]['h'] or p['hinge']['length']<p['depth']:
            add(p,'过门点越界或跨接长度小于柜深','安装面尺寸 / 柜深')
            break
    if door_split(p):
        (_,y),length=hinge_at(p,'door','right')
        if y>min(p['panel']['h'],p['door']['h']) or length<p['depth']:
            add(p,'右门过门点越界或跨接长度小于柜深','右门过门点 / 柜深')
    if not (0<=p['entry']['x']<=p['panel']['w'] and 0<=p['entry']['y']<=p['panel']['h']):
        add(p,'进线口位于安装板外','安装板尺寸')
    for d in ds:
        face=d['face']
        if face!='field':
            x,y,x2,y2=bounds(d)
            if net.leaves[d['id']]=='cross':
                add(d,'跨越双开门中缝 · '+d['tag']+'，请移至一扇门内或分开布置','柜门分界 / 旋转后包络')
            if min(x,y)<0 or x2>p[face]['w'] or y2>p[face]['h'] or depth(d)>p['depth']:
                add(d,'安装越界 · '+('柜门' if face=='door' else '安装板'),'旋转后包络 / 柜深')
            if d['kind']=='duct' and d.get('disabled'):
                add(d,'线槽已断开','路径网络')
            if not d['holes'] and not d['cutout'] and d['mount']!='导轨' and not d.get('boundary') and d['id'] not in audit['patterns']:
                pending(d,'缺少孔位或开孔尺寸','安装方式 · '+d['mount'])
            for hole in d['holes']:
                x,y=world(d,hole['x'],hole['y'])
                if min(x,y,p[face]['w']-x,p[face]['h']-y)<hole['d']/2:
                    add(d,'孔位超出安装面','孔中心与半径')
            cut=d['cutout']
            if cut and (min(cut['x'],cut['y'])<0 or cut['x']+cut['w']>d['w'] or cut['y']+cut['h']>d['h']):
                add(d,'开孔超出器件包络','开孔坐标与尺寸')
        if d.get('brand')=='演示' or d['model'].startswith('DEMO-') or '演示' in d['source']:
            pending(d,'演示数据，请按实物替换并核对',d['source'] or '无实物资料')
        elif (d['id'] not in detected and d['id'] not in audit['devices'] and d['id'] not in audit['boundaries']
              and (not d['confirmed'] or not all(d[k] for k in ('source','model','order','supplier')))):
            pending(d,'型号、尺寸与端子资料待核实',d['source'] or '缺少资料来源')
        indexes=Counter((t['no'],t['layer'],t['side']) for t in d['pins'])
        if d.get('catalogId') and not d['pins'] and not d.get('passive'):
            pending(d,'品牌器件尚未定义端子','按订货号核对端子图，在端子栏录入')
        missing=[t['no']+'('+t['side']+')' for t in d['pins']
                 if not counts[t['id']] and t['role'] not in ('备用','本配置不接','现场接口')]
        if missing:
            pending(d,'未接待核 · '+'、'.join(missing),'端子表 · 核实用途，按资料标记备用接点')
        for t in d['pins']:
            name=t['no']+' '+t['side']
            if not (0<=t['x']<=d['w'] and 0<=t['y']<=d['h']):
                add(d,name+' 坐标超出器件包络','端子局部坐标')
            if not t['no'] or indexes[t['no'],t['layer'],t['side']]>1: add(d,name+' 端子标识为空或重复','端子号、层号、内外侧')
            if t['capacity'] is not None and counts[t['id']]>t['capacity']:
                add(d,name+' 接线数超过 '+str(t['capacity']),t['source'] or '端子容量','冲突',
                    [w['id'] for w in ws if t['id'] in (w['from'],w['to'])])
            if counts[t['id']] and (t['capacity'] is None or not t['source']):
                pending(d,name+' 允许接线数或来源缺失','端子定义')
    for group in p.get('bridges',[]):
        parts=[net.parts.get(i) for i in group['ids']]
        if not all(parts) or any(d['kind']!='terminal' or d['face']!='panel' or d['rotation'] for d in parts) or any(
                abs(a['x']+a['w']-b['x'])>.1 or a['y']!=b['y'] for a,b in zip(parts,parts[1:])):
            add(p,'桥接片跨距或端子位置不符 · '+group['label'],'桥接端子须相邻并对齐')
    for a,b in combinations(ds,2):
        if 'field' in (a['face'],b['face']): continue
        same=a['face']==b['face']
        if same and (a['kind']==b['kind']=='duct' or ('rail' in (a['kind'],b['kind']) and a['kind']!=b['kind'] and 'duct' not in (a['kind'],b['kind']))): continue
        if not same and depth(a)+depth(b)<=p['depth']: continue
        l,t,r,u=bounds(a)
        x,y,x2,y2=bounds(b)
        if not same:
            # 安装板与柜门使用各自左上角坐标，关门后按两个面的中心对齐。
            dx=(p[a['face']]['w']-p[b['face']]['w'])/2
            dy=(p[a['face']]['h']-p[b['face']]['h'])/2
            x+=dx;x2+=dx;y+=dy;y2+=dy
        if max(l,x)<min(r,x2) and max(t,y)<min(u,y2):
            part=('安装板' if a['face']=='panel' else '柜门')+'重叠' if same else '安装板与柜门关闭干涉'
            add(a,f"{part} · {a['tag']} / {b['tag']}",'矩形包络和净深','冲突',[b['id']])
    for w in ws:
        route=routes[w['id']]
        if w['from']==w['to']: add(w,'起点与终点相同')
        reason=route['reason']
        auto=audit['wires'].get(w['id'])
        if reason and not (reason=='现场段待测' and auto and auto['factory']):
            level='待核实' if '待' in reason else '冲突'
            add(w,reason,'线槽网络 / 余量',level,[d['id'] for d in ds if d.get('disabled') and d['tag'] in reason])
        if not auto and w['id'] not in detected and ('演示' in w['material'] or not w['confirmed'] or not w['area'] or not all(w[k] for k in ('color','stage','material'))):
            pending(w,'线材、截面与工艺待核实','接线与下料')
    if not ds: add(p,'尚未布置器件','空白工程','建议')
    return sorted(issues,key=lambda i:['冲突','待核实','建议'].index(i['level']))


LABELS=dict(tag='位号',name='名称',brand='品牌',model='型号',order='订货号',supplier='供货方',face='安装面',
            x='X / mm',y='Y / mm',w='宽度',h='高度',d='深度',rotation='旋转',mount='安装方式',holes='孔位',
            cutout='开孔',pins='端子',disabled='线槽断开',confirmed='核对',no='线号',to='终点',signal='信号',
            color='颜色',area='截面',bundle='线束',cable='电缆',core='芯号',note='端接说明',stage='工序',
            fieldLength='现场段实测',extraA='起点余量',extraB='终点余量',slack='活动余量',included='已含活动环',via='必经点',locked='锁定',
            path='线槽',length='路径长 / mm',cut='下料长 / mm',material='线材',source='来源',circuit='回路',
            panel='安装板',door='柜门',depth='柜深',hinge='过门点',entry='进线口',rules='规则',status='状态')
LABELS.update(outerDiameter='绝缘外径 / mm',stock='已有硬件',requirement='需求说明',extras='随柜附件')
LABELS['from']='起点'
LABELS['photoFile']='器件照片'
LABELS['catalogId']='品牌图库'


def changes(p,parent,routes):
    if not parent:return []
    def rows(doc,r):
        ds={d['id']:d['tag'] for d in doc['devices']}
        ends={t['id']:d['tag']+':'+t['no']+' '+t['layer']+'层'+t['side'] for d in doc['devices'] for t in d['pins']}
        for d in doc['devices']:
            yield d['id'],(d['tag'],d)
        for w in doc['wires']:
            row={**w,**r[w['id']]}
            for k in ('from','to'): row[k]=ends.get(row[k],'端子缺失')
            for k in ('path','via'):row[k]=' → '.join(ds.get(v,'缺失') for v in row[k])
            yield w['id'],(w['no'],row)
        yield doc['id'],(doc['cabinet'],{k:doc.get(k) for k in ('panel','door','depth','hinge','entry','airGuide','rules','status','stock','requirement','extras','siteChecks')})
    net=Network(parent)
    old=dict(rows(parent,{w['id']:net.route(w) for w in parent['wires']}))
    new=dict(rows(p,routes))
    diff=[]
    def fmt(v):
        if v is None:return '待核实'
        return v if isinstance(v,str) else json.dumps(v,ensure_ascii=False)
    for i in dict.fromkeys([*old,*new]):
        label,prev=old.get(i,('',{}))
        name,curr=new.get(i,('',{}))
        def change(k,a,b):
            diff.append(dict(id=i,label=name or label,field=LABELS.get(k,k),old=fmt(a),new=fmt(b)))
        if i not in old or i not in new:
            change('新增' if curr else '删除',label,name)
            continue
        for k in sorted(prev.keys()|curr.keys()):
            if k not in ('id','points','front','lockPath') and prev.get(k)!=curr.get(k):
                change(k,prev.get(k),curr.get(k))
        if prev.get('points')!=curr.get('points') and prev.get('length')==curr.get('length') and prev.get('path')==curr.get('path'):
            change('路径坐标',prev['points'],curr['points'])
    return diff


def analyze(p,parent=None):
    validate(p)
    net=Network(p)
    routes={w['id']:net.route(w) for w in p['wires']}
    if __package__:
        from .front_routes import tracks
    else:
        from front_routes import tracks
    tracks(net,routes)
    if __package__:from .manual_audit import audit
    else:from manual_audit import audit
    report,issues=audit(p,net,routes)
    out=dict(routes=routes,audit=report,issues=inspect(p,net,routes,report,issues),changes=changes(p,parent,routes))
    if __package__:from .circuits import preview
    else:from circuits import preview
    template=preview(p)
    if template is not None:
        out['template']=template
        different=[i for i in template if i['status']!='保留']
        if different or not template:
            reason=f'与选型回路有 {len(different)} 处差异，请在回路模板中核对' if template else '缺少原始选型，无法比对回路'
            conflict=any(i['status']=='冲突' for i in different)
            out['issues'].insert(0,dict(id=p['id'],level='冲突' if conflict else '待核实',reason=reason,basis='回路模板',related=[]))
    if p.get('fixture') in ('voice','assembled'):
        if __package__:
            from .vcm_view import overview
        else:
            from vcm_view import overview
        out['overview']=overview(p,net,routes)
    return out
