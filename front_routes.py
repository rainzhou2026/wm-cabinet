"""将共用槽中心线展开为平行线道。原路径和下料长度不随显示方式变化。"""
from collections import defaultdict


def tracks(net,routes,*,unfolded=False):
    """每段保留原来的进出线槽，端部只绕开同一器件的邻排螺钉。"""
    drawings, runs = {}, defaultdict(list)
    for w in net.p["wires"]:
        r=routes[w["id"]]
        pts=[]
        for q in r["points"]:
            if q["face"]!="panel":
                continue
            point=(q["x"],q["y"])
            if pts and pts[-1]==point:
                continue
            if len(pts)>1 and any(pts[-2][i]==pts[-1][i]==point[i] for i in (0,1)):
                pts.pop()
            pts.append(point)
        if len(pts)<2:
            continue
        lines=[]
        for k,(a,b) in enumerate(zip(pts,pts[1:])):
            # axis 是线段保持不变的那一维，0 为竖向、1 为横向。
            axis=int(a[1]==b[1])
            lo,hi=sorted((a[1-axis],b[1-axis]))
            line=dict(axis=axis,pos=a[axis],lo=lo,hi=hi)
            lines.append(line)
            if 0<k<len(pts)-2:
                runs[axis,a[axis]].append(line)
        drawings[w["id"]]=(w,pts,lines)
    for (axis,center),items in runs.items():
        # 区间不重合的两条走线可以共用一条线道，拐角也要给邻线留出位置。
        ends=[]
        for line in sorted(items,key=lambda l:(l["lo"],-l["hi"])):
            index=next((i for i,end in enumerate(ends) if end+14<line["lo"]),len(ends))
            if index==len(ends):ends.append(0)
            ends[index]=line["hi"]
            line["slot"]=index
        span=min((min(net.parts[key]['w'],net.parts[key]['h'])
                  for key,(a,b) in net.segs['panel'].items() if a[axis]==b[axis]==center),default=16)
        if unfolded:
            # 展开图允许占用槽沿净空，密集门线不压在一起。
            span=max(span,min(span+12,2.15*len(ends)+1))
        pitch=min(2.7,max(0,span-2)/max(1,len(ends)-1))
        for line in items:
            line["pos"]=round(center+(line["slot"]-(len(ends)-1)/2)*pitch,3)
    for uid,(w,pts,lines) in drawings.items():
        start,end=[pts[0]],[pts[-1]]
        for at,side,index in ((start,'from',0),(end,'to',-1)):
            d,t=net.pins[w[side]]
            if (unfolded and net.p.get('fixture')!='assembled') or d['face']!='panel' or d['rotation'] or len(lines)<3 or lines[index]['axis']!=0:
                continue
            # 浮在外排引线上方会使内排同列端子看似短接，出线先走旁边的空隙。
            dy=1 if t['y']>d['h']/2 else -1
            neighbors=[p['x'] for p in d['pins'] if (p['y']-t['y'])*dy>0]
            x,y=at[0]
            nearest=min(neighbors,key=lambda j:abs(t['x']-j),default=None)
            if nearest is not None and abs(t['x']-nearest)<1.45:
                # 以外排螺钉为基准，避免照片中两排略有错位导致相邻引线汇到同一条缝。
                offset=2.24 if min(abs(nearest+2.24-j) for j in neighbors)>1.85 else -2.24
                dx=nearest-t['x']+offset
                at.append((round(x+dx,3),round(y+dy*2.65,3)))
                lines[index]['pos']=at[-1][0]
        bends=[]
        for a,b in zip(lines,lines[1:]):
            if a["axis"]!=b["axis"]:
                bends.append((a['pos'],b['pos']) if a['axis']==0 else (b['pos'],a['pos']))
        routes[uid]['front']=[dict(x=x,y=y,face='panel') for x,y in start+bends+end[::-1]]
    # 高密度插座同排可能从几个针脚同时引线。保留孔心，先在插头尾部展开再平行入槽。
    sockets=defaultdict(list)
    for w in net.p['wires']:
        line=routes[w['id']].get('front',[])
        if len(line)<3:continue
        for key,i,j in (('from',0,1),('to',-1,-2)):
            d,t=net.pins[w[key]]
            if d['kind']!='drive' or not t['no'].startswith('CN1:'):continue
            a,b=line[i],line[j]
            if a['y']==b['y'] and a['x']-b['x']>48:
                sockets[d['id']].append((a['y'],-a['x'],i,line))
    for socket in sockets.values():
        if len(socket)<2:continue
        socket.sort(key=lambda row:row[:2])
        center=(socket[0][0]+socket[-1][0])/2
        pitch=max(3.9,(socket[-1][0]-socket[0][0])/(len(socket)-1))
        for n,(y,neg_x,i,line) in enumerate(socket):
            at=round(center+(n-(len(socket)-1)/2)*pitch,3)
            x=-neg_x
            # 避开横向相邻针脚，不让不同芯看起来接在同一个孔。
            a=dict(line[i],x=x-1.4,y=round(y+max(-1,min(1,at-y)),3))
            b=dict(a,x=x-18,y=at)
            if i==0:
                line[1]['y']=at
                line[1:1]=[a,b]
            else:
                line[-2]['y']=at
                line[-1:-1]=[b,a]
