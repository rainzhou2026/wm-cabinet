import {size,world} from './model.js'
import {esc,icon} from './ui.js'
import {source} from './appearance.js'
import {visiblePart} from './draft-tools.js'

export const within=(r,p)=>p.x>=r.x&&p.y>=r.y&&p.x<=r.x+r.w&&p.y<=r.y+r.h

export function sheetData(p,view){
  const byId=new Map(p.devices.map(d=>[d.id,d]))
  const items=(view?.items||p.devices.filter(d=>d.face==='panel').map(d=>{
    const [w,h]=size(d)
    return {id:d.id,x:d.x,y:d.y,w,h,mode:'part'}
  })).map(i=>({...i,d:byId.get(i.id)}))
  const all={name:'整柜总览',x:-6,y:-6,w:(view||p.panel).w+12,h:(view||p.panel).h+12}
  const sheets=[all]
  // 只有安装板和柜门背面沿用原工程毫米坐标。现场和柜门操作面单独缩放。
  for(const a of view?.areas||[]){
    const name=a.label.split('/')[0].replace(/^\d+\s*/,'').trim()
    const field=name==='现场'
    let box=a
    if(field){
      const parts=items.filter(t=>t.d.face==='field')
      if(parts.length){
        const x=Math.max(a.x,Math.min(...parts.map(i=>i.x))-120)
        const right=Math.min(a.x+a.w,Math.max(...parts.map(i=>i.x+i.w))+60)
        if(right>x)box={...a,x,w:right-x}
      }
    }
    const side=field?'field':name==='安装板'?'panel':name==='柜门正面'?'face':'door'
    sheets.push({...box,name:field?'现场接线':name,side})
  }
  const plane=pt=>{
    if(!view)return within({x:0,y:0,...p.panel},pt)?'panel':null
    for(const area of sheets.slice(1)){
      if(!['panel','door'].includes(area.side)||!within(area,pt)||pt.y<area.y+18)continue
      if(area.side==='panel'&&pt.y<area.y+area.h-p.panel.h)continue
      if(p.axisType==='servo'&&area.side==='door'&&pt.y>=327&&pt.y<=868&&pt.x>42&&pt.x<1072)return null
      return area.side
    }
    return null
  }
  for(const item of items){
    const d=item.d,[w,h]=size(d)
    item.center={x:item.x+item.w/2,y:item.y+item.h/2}
    item.pins=item.mode==='face'?[]:d.pins.map(t=>{
      const [x,y]=world(d,t)
      return {x:item.x+(x-d.x)*item.w/w,y:item.y+(y-d.y)*item.h/h,no:t.no}
    })
  }
  return {sheets,items,plane}
}

// 用屏幕像素控制字号，优先显示选中器件；在密排端子上避开相互遮挡的标注。
export function annotate(c,items,selected,layers,scale,screen,cables){
  const placed=[],hits=[]
  const paint=(pos,title,font,active,part,offset)=>{
    const {x,y}=pos
    const tw=Math.ceil(title.length*font*.62)+7,th=font+5
    for(const dy of offset){
      const box={x:Math.round(x-tw/2),y:Math.round(y-th/2+dy),w:tw,h:th}
      if(box.x<0||box.x+tw>screen.w||box.y<0||box.y+th>screen.h)continue
      if(placed.some(b=>b.x<box.x+tw+2&&box.x<b.x+b.w+2&&b.y<box.y+th+1&&box.y<b.y+b.h+1))continue
      placed.push(box)
      c.fillStyle=active?'#0c5692':part?'#fffefa':'#e9f4ff'
      c.fillRect(box.x,box.y,tw,th)
      c.lineWidth=1;c.strokeStyle=active?'#093d6c':'#637988'
      c.strokeRect(box.x+.5,box.y+.5,tw-1,th-1)
      c.font=`600 ${font}px Consolas, "Microsoft YaHei UI", monospace`
      c.fillStyle=active?'white':'#182a37'
      c.fillText(title,box.x+tw/2,box.y+th/2,tw-4)
      if(part)hits.push({...box,item:part})
      return
    }
  }
  const order=selected?[selected,...items.filter(i=>i!==selected)]:items
  const px=Math.max(10,Math.min(15,Math.round(9+scale*1.7)))
  c.save();c.textAlign='center';c.textBaseline='middle'
  for(const item of order){
    const {d,w,h,center}=item,active=item===selected
    if(!visiblePart(d,layers))continue
    const pos=screen.at(center)
    if(pos.x+w*scale/2<0||pos.x-w*scale/2>screen.w||pos.y+h*scale/2<0||pos.y-h*scale/2>screen.h)continue
    if(active){
      c.strokeStyle='#0669b8';c.lineWidth=2
      c.strokeRect(pos.x-w*scale/2-3,pos.y-h*scale/2-3,w*scale+6,h*scale+6)
    }
    if(!layers.tags||!active&&['rail','duct'].includes(d.kind))continue
    if(!active&&d.kind==='terminal'&&w*scale<16)continue
    if(!active&&w*scale<8&&h*scale<12)continue
    const above=-h*scale/2-px*.5-5
    const choices=item.mode==='face'?[-above]:d.kind==='terminal'?[0,above]:[above,-above,0]
    paint(pos,d.tag,px,active,item,choices)
  }
  const pins=[]
  if(layers.pins)for(const item of order){
    if(!visiblePart(item.d,layers))continue
    for(const pin of item.pins){
      const pos=screen.at(pin)
      if(pos.x<0||pos.y<0||pos.x>screen.w||pos.y>screen.h)continue
      c.fillStyle='#114c77';c.beginPath();c.arc(pos.x,pos.y,2.3,0,2*Math.PI);c.fill()
      const delta=(pin.y>item.center.y?1:-1)*(px/2+7)
      pins.push({pos,no:pin.no,delta})
    }
  }
  // 密集接插件先画接点，再排号，避免后绘制的接点压在文字上。
  for(const {pos,no,delta} of pins)paint(pos,no,Math.max(px-1,10),false,null,[delta,-delta])
  if(layers.numbers)for(const {w,points} of cables){
    const longest=points.slice(1).map((q,i)=>({x:(q.x+points[i].x)/2,y:(q.y+points[i].y)/2,
      span:Math.hypot(q.x-points[i].x,q.y-points[i].y)})).sort((a,b)=>b.span-a.span)
    for(const seg of longest){
      const n=placed.length
      if(seg.span*scale<25)continue
      paint(screen.at(seg),w.no,Math.max(10,px-1),false,null,[0])
      if(placed.length>n)break
    }
  }
  c.restore()
  return hits
}

export function partInfo(d,list,locate){
  const img=source(d)
  const facts=[['品牌',d.brand],['型号',d.model],['订货号',d.order],['宽 × 高 × 深',[d.w,d.h,d.d].join(' × ')+' mm'],['安装方式',d.mount],['回路',d.circuit]]
  const rows=d.pins.map(pin=>{
    const related=list.filter(t=>t.w.from===pin.id||t.w.to===pin.id)
    return `<tr class="${related.length?'connected':''}"><td>${esc(pin.no)}</td><td>${esc(pin.role||'待核实')}</td><td>${related.map(({w,a,b})=>
      `<button data-trace="${esc(w.id)}" title="在图纸追踪">${esc(w.no)} → ${esc(w.from===pin.id?b:a)}</button>`).join('')||'—'}</td></tr>`
  }).join('')
  return `<div class="front-head"><button data-do="backlist">${icon('ChevronLeft')}接线表</button><strong>器件属性</strong></div>
    <div class="part-scroll">
    <div class="part-title">${img?`<img src="${esc(img)}" alt="">`:''}<b>${esc(d.tag)}　${esc(d.name)}</b></div>
    <dl>${facts.map(([k,v])=>`<dt>${k}</dt><dd>${esc(v||'—')}</dd>`).join('')}</dl>
    <h4>端子定义　${d.pins.length} 个${rows?'<label><input type="checkbox" data-connected>仅看已接</label>':''}</h4>
    ${rows?`<table><thead><tr><th>端子</th><th>功能</th><th>线号与对端</th></tr></thead><tbody>${rows}</tbody></table>`:'<p>该器件没有端子记录</p>'}
    </div>${locate?'<button class="part-open" data-do="partopen">'+icon('LocateFixed')+'在工作台定位</button>':''}`
}
