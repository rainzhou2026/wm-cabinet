"""整柜展开。复用下料计算的实际线槽路径，在铰链和出线口展开各芯。"""
from types import SimpleNamespace

if __package__:
    from .engine import size, world
    from .front_routes import tracks
else:
    from engine import size, world
    from front_routes import tracks


def overview(p,net,routes):
    left,top=410,30
    pw,ph=p['panel']['w'],p['panel']['h']
    foot=max(top+ph+15,629)
    width=max(890,left+pw)
    areas=[dict(x=0,y=0,w=388,h=157,label='01    柜门正面    /    操作与指示'),
           dict(x=0,y=174,w=388,h=302,label='02    柜门背面    /    接线侧'),
           dict(x=left,y=0,w=pw,h=ph+top,label='03    安装板    /    单轴音圈电机控制柜'),
           dict(x=0,y=foot,w=width,h=150,label='04    现场    /    线圈与光栅反馈 · 局部放大')]
    assembled=p.get('fixture')=='assembled'
    mirror=390
    if assembled:
        mirror=p['door']['w']
        offset=p.get('doorHeader',0)
        left=mirror+22 if offset else 0
        width=left+pw
        areas=[]
        if offset:
            areas=[dict(x=0,y=0,w=mirror,h=offset-10,label='01    柜门正面    /    操作与指示'),
                   dict(x=0,y=offset,w=mirror,h=ph+top-offset,label='02    柜门背面    /    接线侧')]
        areas.append(dict(x=left,y=0,w=pw,h=ph+top,label='安装板    /    '+p['title']))
    # 开门后从背面看，孔位左右互换。操作件接线面已是背照，端子号不翻转。
    field={'M1':(320,foot+46,138,70),'B1':(706,foot+39,91,58),
           'B2':(654,foot+105,193,34),'SH1':(510,foot+75,45,17),'SH2':(819,foot+71,45,17)}
    servo=p.get('axisType')=='servo'
    pair=servo and any(d['tag']=='M2' for d in p['devices'])
    if servo:
        areas.append(dict(x=0,y=foot,w=width,h=150,label='04    现场    /    电机与编码器'))
        field={'M1':(left+pw*.5-57,foot+37,114,90)}
        if pair:
            field={f'M{n}':(left+pw*x-57,foot+40,114,90) for n,x in [(1,.32),(2,.68)]}
    items=[]
    parts={}
    anchors={}
    def add(d,x,y,w,h,mode='part'):
        item=dict(id=d['id'],x=x,y=y,w=w,h=h,mode=mode,tag=d['tag'])
        items.append(item)
        if mode=='face':
            item['tag']+='  '+d['circuit']
            return
        parts[d['id']]=item
        a,b=size(d)
        for pin in d['pins']:
            u,v=world(d,pin['x'],pin['y'])
            anchors[pin['id']]=(round(x+(u-d['x'])*w/a,4),round(y+(v-d['y'])*h/b,4))
    for d in p['devices']:
        w,h=size(d)
        x,y=d['x'],d['y']
        if d['face']=='panel':
            add(d,left+x,top+y,w,h)
        elif d['face']=='door':
            add(d,mirror-x-w,top+y,w,h)
            if d['kind']!='duct' and not d.get('boundary'):
                if assembled:
                    add(d,x+w/2-18,26+(y+h/2-offset-73)*.6,36,36,'face')
                else:add(d,x+w/2-52-19,24+(y+h/2-230)*.57,38,38,'face')
        else:
            # 现场图只表达端接，放大倍率与安装板分开。
            add(d,*field.get(d.get('viewSlot',d['tag']),(x,foot+y*.4,w,h)))
    bridges=[]
    for b in p.get('bridges',[]):
        group=[parts.get(i) for i in b['ids']]
        if not group or not all(group):continue
        group.sort(key=lambda a:a['x'])
        if any(abs(l['x']+l['w']-r['x'])>.1 or l['y']!=r['y'] for l,r in zip(group,group[1:])):
            continue
        a,z=group[0],group[-1]
        bridges.append(dict(x1=a['x']+.45,x2=z['x']+z['w']-.45,y=a['y']+a['h']/2-7.2,label=b['label']))

    def transform(face,x,y):
        return (left+x if face=='panel' else mirror-x, top+y)
    # 拉开线号，保留实测所用的槽中心线不变。线束在同一个开口处逐芯分开。
    unfolded={}
    field_wires=[w for w in p['wires'] if routes[w['id']]['type']=='现场线']
    for wire in p['wires']:
        key=wire['id']
        record=routes[key]
        nodes=record['points']
        points=[]
        if nodes and all(wire[k] in anchors for k in ('from','to')):
            points=[transform(q['face'],q['x'],q['y']) for q in nodes]
            if record['type']=='现场线':
                reverse=net.pins[wire['from']][0]['face']=='field'
                if reverse:points.reverse()
                i=field_wires.index(wire)
                # 线束出口和展开到各芯的现场引线均居中。
                exit_x=left+p['entry']['x']+(i-(len(field_wires)-1)/2)*3.5
                if servo and wire.get('group')=='enc':exit_x=left+p['feedbackExit']
                target=anchors[wire['from'] if reverse else wire['to']]
                if len(points)>=3:
                    lane=foot+12
                    if pair:
                        # 各轴分组平行出柜，保留两台电机各自的真实接头位置。
                        n=int(wire['cable'][2:]) if wire['cable'] in ('CB1','CB2','CB3','CB4') else 1
                        j=i%5
                        lane=foot+6+(n-1)*5+j*2.2
                        if wire.get('group')=='enc':exit_x+=-3 if n==2 else 3
                    points=points[:-2]+[(exit_x,points[-2][1]),(exit_x,lane),(target[0],lane),target]
                if reverse:points.reverse()
            # 末段改接背照中实际螺钉，避免连到镜像位置。
            for i,k in [(0,'from'),(-1,'to')]:
                endpoint=anchors[wire[k]]
                if points[i]!=endpoint and len(points)>2:
                    other=1 if i==0 else -2
                    x,y=points[other]
                    points[other]=(endpoint[0],y) if points[i][0]==x else (x,endpoint[1])
                points[i]=endpoint
        unfolded[key]=dict(points=[dict(x=x,y=y,face='panel') for x,y in points])
    segs={i:(transform(face,*a),transform(face,*b))
          for face,face_segs in net.segs.items() for i,(a,b) in face_segs.items()}
    tracks(SimpleNamespace(parts=net.parts,p=p,pins=net.pins,segs={'panel':segs}),unfolded,unfolded=True)
    paths={k:v['front'] for k,v in unfolded.items() if v.get('front')}
    return dict(w=width,h=ph+top if assembled and not servo else foot+150,areas=areas,items=items,routes=paths,bridges=bridges)
