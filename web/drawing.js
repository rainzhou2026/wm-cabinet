import {visiblePart,drawingLayers} from './draft-tools.js'
import {wireDiameter} from './cable.js'
import {esc} from './ui.js'
import {colors,world,size,pinMap,doorSplit} from './model.js'
import {source} from './appearance.js'
const rect=(x,y,w,h,fill,r=0,stroke='none',sw=1)=>`<rect x="${x}" y="${y}" width="${w}" height="${h}" rx="${r}" fill="${fill}" stroke="${stroke}" stroke-width="${sw}"/>`
const circle=(x,y,r,fill,stroke='none',sw=1)=>`<circle cx="${x}" cy="${y}" r="${r}" fill="${fill}" stroke="${stroke}" stroke-width="${sw}"/>`
const text=(x,y,s,n=14,fill='#30495d',weight=550)=>`<text x="${x}" y="${y}" text-anchor="middle" dominant-baseline="central" font-family="Arial, PingFang SC, sans-serif" font-weight="${weight}" font-size="${n}" fill="${fill}">${esc(s)}</text>`
const screw=(x,y,r=4)=>circle(x,y,r,'#d8e2e8','#748b99')+`<path d="M${x-r*0.65} ${y+r*0.4}l${r*1.3} -${r*.8}" stroke="#627686" stroke-width="1.5"/>`
export const defs=`<svg width="0" height="0" style="position:absolute"><defs>
<linearGradient id="steel" x1="0" y1="0" x2=".85" y2="1"><stop stop-color="#d7dee3"/><stop offset=".32" stop-color="#f5f6f7"/><stop offset=".67" stop-color="#e3e6e8"/><stop offset="1" stop-color="#cbd3d9"/></linearGradient>
<pattern id="panelDots" width="20" height="20" patternUnits="userSpaceOnUse"><circle cx="10" cy="10" r="1" fill="#78868f" opacity=".3"/></pattern>
<filter id="drop" x="-30%" y="-30%" width="160%" height="170%"><feDropShadow dx="2.4" dy="4.6" stdDeviation="3.4" flood-color="#1a2630" flood-opacity=".38"/></filter>
</defs></svg>`
function graphic(d) {
  if(d.boundary)return rect(0,0,d.w,d.h,'#223849',1)+d.pins.map(t=>text(t.x,d.h*.45,t.no,5,'white')).join('')
  const src=source(d)
  if(!src)return rect(0,0,d.w,d.h,'#ced6dc',3,'#677582')+text(d.w/2,d.h/2,'占位',Math.min(15,d.w/4,d.h/3))
  const upright=!d.photoFile&&['duct','rail'].includes(d.kind)&&d.h>d.w
  const [w,h]=upright?[d.h,d.w]:[d.w,d.h]
  const turn=upright?'translate('+h+' 0) rotate(90)':''
  const fit=d.catalogId&&!d.photoFile
  return (fit?rect(0,0,w,h,'#e0e5e8',2,'#82939f',.6):'')+
    `<image transform="${turn}" href="${esc(src)}" width="${w}" height="${h}" preserveAspectRatio="${fit?'xMidYMid meet':'none'}" opacity="${d.disabled?.32:1}"/>`
}
export function thumbnail(d){
  const src=source(d)
  return src?`<img class="thumb ${!d.photoFile&&['rail','duct'].includes(d.kind)?'stock':''}" src="${esc(src)}" draggable="false" alt="${esc(d.name)}">`:'<small>占位</small>'
}
export function draw(p,a,state,frame){
  const {face,id,start,tool,zoom,dx,dy}=state
  const layers=state.layers||drawingLayers()
  const field=face==='field'
  const {w,h}=field?{w:600,h:500}:p[face]
  const scale=Math.max(.01,Math.min((frame.width-58)/(w+68),(frame.height-108)/(h+40)))*zoom
  const W=frame.width/scale,H=frame.height/scale
  const vx=(w-W)/2-12/scale-dx/scale,vy=(h-H)/2-10/scale-dy/scale
  const stroke=n=>n/scale, fs=stroke(Math.min(15,Math.max(10,9+scale*1.6)))
  const sw=p.wires.find(w=>w.id===id)
  const bad=new Set(a.issues.filter(i=>i.level==='冲突').flatMap(i=>[i.id,...i.related]))
  const pieces=p.devices.filter(d=>d.face===face&&visiblePart(d,layers))
  const occupied=[]
  let tags=''
  function room(x,y,w,priority){
    if(!priority&&occupied.some(r=>Math.abs(r.x-x)<(r.w+w)/2+.15*fs&&Math.abs(r.y-y)<fs*1.58))return false
    occupied.push({x,y,w});return true
  }
  const order=d=>['rail','duct'].includes(d.kind)?0:1
  const dimColor='#687f91'
  const dim=(width,x,y,rotation)=>`<g transform="translate(${x} ${y}) rotate(${rotation})">
    <path d="M0 0H${width}M0 ${-fs*.65}v${fs*1.7}M${width} ${-fs*.65}v${fs*1.7}M${fs*.5} ${-fs*.33}L0 0l${fs*.5} ${fs*.33}M${width-fs*.5} ${-fs*.33}l${fs*.5} ${fs*.33}l${-fs*.5} ${fs*.33}" fill="none" stroke="${dimColor}" stroke-width="${stroke(.9)}"/>
    ${rect(width/2-2.2*fs,-fs*.8,4.4*fs,1.6*fs,'#eff4f7',3)}${text(width/2,0,width+' mm',fs,dimColor)}</g>`
  let html=field?'':dim(w,0,-fs*1.65,0)+dim(h,-fs*1.65,h,-90)
  html+=rect(0,0,w,h,field?'#ffffff88':'url(#steel)',5,'#869fae',stroke(1.2))+rect(0,0,w,h,'url(#panelDots)')+
      (field?'':[[14,14],[w-14,14],[14,h-14],[w-14,h-14]].map(([x,y])=>screw(x,y,5)).join(''))
  const split=doorSplit(p.door)
  if(face==='door'&&split){
    html+=`<g data-door-seam="${split}"><path d="M${split} 0V${h}" stroke="#486371" stroke-width="${stroke(3)}"/>`+
      [[0,split,'左门'],[split,w,'右门']].map(([l,r,label])=>
        text((l+r)/2,h+1.5*fs,label+' · '+ +(r-l).toFixed(3)+' mm',fs,'#19645e',650)).join('')+'</g>'
    for(const edge of [0,w])for(const y of [h*.18,h*.82])html+=rect(edge-fs*.28,y-fs,fs*.56,fs*2,'#637f8b',2)
  }
  for(const d of pieces.sort((a,b)=>order(a)-order(b))){
    const [bw,bh]=size(d)
    const trans={0:'',90:`translate(${d.h} 0) rotate(90)`,180:`translate(${d.w} ${d.h}) rotate(180)`,270:`translate(0 ${d.w}) rotate(270)`}[d.rotation]
    const active=id===d.id||d.pins.some(t=>sw&&[sw.from,sw.to].includes(t.id))
    const color=bad.has(d.id)?'#d04b36':'#135d9b'
    const labelWidth=Math.max(2.5*fs,fs*(d.tag.length*.64+.8))
    const labelY=order(d)?-fs*1.07:bh/2
    const labelX=order(d)?(['terminal','drive'].includes(d.kind)?bw-labelWidth/2:labelWidth/2):bw>bh?bw-labelWidth*.8:bw/2
    const label=layers.tags&&(active||bad.has(d.id)||zoom>1.25||order(d)&&d.kind!=='terminal')&&room(labelX+d.x,labelY+d.y,labelWidth,active)
    if(label)tags+=`<g data-id="${d.id}" class="part part-label" transform="translate(${d.x} ${d.y})">${rect(labelX-labelWidth/2,labelY-fs*.74,labelWidth,fs*1.48,active||bad.has(d.id)?color:'#f4f8fa',stroke(2),active?color:'#a1b3be',stroke(.8))+text(labelX,labelY,d.tag,fs,active||bad.has(d.id)?'#fff':'#243d50',650)}</g>`
    html+=`<g data-id="${d.id}" class="part" transform="translate(${d.x} ${d.y})"><title>${esc(d.tag+' · '+d.name)}</title>
      <g transform="${trans}" ${order(d)?'filter="url(#drop)"':''}>${graphic(d)}</g>
      ${active||bad.has(d.id)?rect(-4,-4,bw+8,bh+8,'none',4,color,stroke(1.8)):''}
      ${id===d.id?[[0,0],[bw,0],[bw,bh],[0,bh]].map(([x,y])=>rect(x-stroke(3),y-stroke(3),stroke(6),stroke(6),'white',1,color,stroke(1.4))).join(''):''}
</g>`
  }
  if(field)html+=text(80,34,'柜体进线口 · 示意',fs,dimColor)
  if(!p.devices.some(d=>d.face===face)){
    if(face==='door'&&split)for(const x of [split/2,(split+w)/2])html+=text(x,h/2,'拖入器件',fs,dimColor)
    else html+=text(w/2,h/2,field?'从左侧添加现场器件':'拖入器件开始布置',fs*1.25,dimColor)
  }
  if(!field){
    for(const [i,point] of [[0,{x:0,y:p.hinge.y}],[1,p.entry]]){
      if(i&&face!=='panel')continue
      html+=circle(point.x,point.y,fs*.56,'#fff',dimColor,stroke(1.3))+text(point.x+fs*2.45,point.y,i?'进线':split?'左过门':'过门',fs*.92,dimColor)
    }
    if(split){
      const y=p.hinge.rightY??p.hinge.y
      html+=circle(w,y,fs*.56,'#fff',dimColor,stroke(1.3))+text(w-fs*2.45,y,'右过门',fs*.92,dimColor)
    }
  }
  const pins=pinMap(p)
  let wireLabels=''
  const labels=[],usedPins=new Set(p.wires.flatMap(w=>[w.from,w.to]))
  const dense=p.wires.length>10
  if(layers.wires)for(const w of [...p.wires].sort((a,b)=>Number(a.id===id)-Number(b.id===id))){
    const r=a.routes[w.id]
    if(!r)continue
    const pts=face==='panel'&&r.front?r.front:r.points.filter(q=>q.face===face)
    if(field){
      const end=[pins.get(w.from),pins.get(w.to)].find(e=>e?.d.face==='field')
      if(end){
        const [x,y]=world(end.d,end.t)
        pts.push({x,y},{x,y:58},{x:36,y:58})
      }
    }
    if(pts.length<2){
      if(bad.has(w.id))for(const end of [pins.get(w.from),pins.get(w.to)]){
        if(!end||end.d.face!==face)continue
        const [x,y]=world(end.d,end.t)
        wireLabels+=`<g data-id="${w.id}" class="wire">${circle(x,y,fs*.86,'none','#ce4230',stroke(2))}${text(x,y+fs*1.8,w.no+' !',fs,'#b63a2a')}</g>`
      }
      continue
    }
    const points=pts.map((q,i)=>(!i||q.leaf!==pts[i-1].leaf?'M':'L')+q.x+','+q.y).join(' ')
    const c=bad.has(w.id)?'#d34637':Object.hasOwn(colors,w.color)?colors[w.color]:'#477387'
    const n=Math.max(1.25,Math.min(3.1,wireDiameter(w)*(dense ? .94 : 1.2)))
    html+=`<g data-id="${w.id}" class="wire" fill="none" stroke-linecap="round" stroke-linejoin="round" opacity="${sw&&id!==w.id?.38:1}">
      <title>${esc(w.no+' · '+w.signal)}</title>
      <path d="${points}" stroke="${id===w.id?'#ffd980':'#ffffffdb'}" stroke-width="${stroke(n+(id===w.id?4:1.8))}"/>
      <path d="${points}" stroke="${c}" stroke-width="${stroke(n)}" ${field||r.reason&&r.type!=='现场线'?'stroke-dasharray="6 4"':''}/>
      <path d="${points}" stroke="transparent" stroke-width="${stroke(10)}"/></g>`
    const sorted=pts.slice(1).map((q,i)=>[q,pts[i],Math.hypot(q.x-pts[i].x,q.y-pts[i].y)]).filter(([u,v])=>u.leaf===v.leaf).sort((a,b)=>b[2]-a[2])
    if(!sorted.length)continue
    const [q,z,len]=sorted[0]
    if(len>fs*4&&layers.numbers&&(!sw||!dense||sw.id===w.id)){
      const x=(q.x+z.x)/2,y=(q.y+z.y)/2,ww=fs*Math.max(3.55,w.no.length*.61+.65)
      if(labels.some(l=>Math.abs(l.x-x)<(l.ww+ww)/2+fs*.3&&Math.abs(l.y-y)<fs*1.7))continue
      if(!room(x,y,ww,id===w.id))continue
      labels.push({x,y,ww})
      wireLabels+=`<g data-id="${w.id}" class="wire">${rect(x-ww/2,y-fs*.75,ww,fs*1.5,c,stroke(3))}${text(x,y,w.no,fs*.94,['白色','黄色'].includes(w.color)?'#183649':'#fff',650)}</g>`
    }
  }
  html+=wireLabels+tags
  for(const d of pieces)for(const t of d.pins) {
    const [x,y]=world(d,t),active=start===t.id||sw&&[sw.from,sw.to].includes(t.id)
    const col=active?'#f08922':usedPins.has(t.id)?'#006f62':t.role==='备用'?'#6f8090':'#a9611a'
    const tight=d.pins.length>8&&scale<1.1
    if(!active&&!layers.pins&&tool!=='wire'&&!(state.right==='pins'&&id===d.id)&&(tight||scale<.6))continue
    const labelY=y+(t.y>d.h/2?1:-1)*fs*1.44
    const showPin=active||((layers.pins||tool==='wire'&&!tight)&&room(x,labelY,fs*(t.no.length*.62+.7),false))
    const radius=active?5:tight?2.35:tool==='wire'?4.4:3.5
    html+=`<g class="pin" data-pin="${t.id}"><title>${esc(d.tag+':'+t.no+' '+t.side+' · '+t.role)}</title>
      ${circle(x,y,stroke(tight?3:8),'transparent')}${circle(x,y,stroke(radius),active?'#ffcc72':'white',col,stroke(tight?1:1.65))}${usedPins.has(t.id)||active?circle(x,y,stroke(tight?1:1.4),col):''}
      ${showPin?text(x,labelY,t.no,fs,col,700):''}</g>`
  }
  return `<svg id="paper" viewBox="${vx} ${vy} ${W} ${H}" width="100%" height="100%">${html}</svg>`
}
