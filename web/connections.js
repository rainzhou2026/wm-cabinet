import {source} from './appearance.js'
import {colors, faces, pinMap} from './model.js'
import {esc} from './ui.js'

const side=t=>`${t.layer||'待核'} 层 ${t.side||'侧别待核'}`
const color=w=>Object.hasOwn(colors,w.color)?colors[w.color]:'#526679'

function branch(w,other){
  const end=other?`<b>${esc(other.label)}</b><small>${esc(side(other.t))}</small><span>${esc(other.d.name)}</span>`
    :'<span class="cnx-missing">对端接点缺失</span>'
  return `<button type="button" class="cnx-wire" data-cnx-wire="${esc(w.id)}" style="--cnx-color:${color(w)}">
    <span class="cnx-conductor"><span class="cnx-label">
      <b>${esc(w.no||'线号待核')}</b><span>${esc(w.color||'颜色待核')}</span><span>${esc(w.signal||'信号待核')}</span>
    </span></span>
    <span class="cnx-end">${end}</span>
  </button>`
}

function terminal(d,t,links){
  const local=`<div class="cnx-local"><b>${esc(d.tag)}:${esc(t.no)}</b><span>${esc(t.role||'功能待核')}</span><small>${esc(side(t))}</small></div>`
  if(!links.length){
    return `<div class="cnx-pin cnx-open" data-point="${esc(t.id)}">${local}<span class="cnx-state">${['备用','本配置不接','现场接口'].includes(t.role)?t.role:'未接待核'}</span></div>`
  }
  // 多线共用一个接点。每条分支的终点对准等高导线行的中心。
  const fan=links.length===1?'':`<svg class="cnx-fan" aria-hidden="true" viewBox="0 0 24 100" preserveAspectRatio="none">
    ${links.map(({w},i)=>`<line x1="0" y1="50" x2="24" y2="${100*(i+.5)/links.length}"
      stroke="${color(w)}" stroke-width="2" vector-effect="non-scaling-stroke"/>`).join('')}
  </svg>`
  return `<div class="cnx-pin" data-point="${esc(t.id)}">${local}${fan}<div class="cnx-branches">
    ${links.map(({w,other})=>branch(w,other)).join('')}
  </div></div>`
}

export function showConnections(p,device,onSelect){
  const devices=p.devices.filter(d=>d.pins.length)
  const points=pinMap(p), links=new Map([...points.keys()].map(id=>[id,[]]))
  for(const w of p.wires){
    links.get(w.from)?.push({w,other:points.get(w.to)})
    if(w.to!==w.from)links.get(w.to)?.push({w,other:points.get(w.from)})
  }
  const dialog=document.createElement('dialog')
  dialog.className='cnx-dialog'
  dialog.setAttribute('aria-label','器件接线图')
  dialog.innerHTML=`<div class="cnx-head">
      <h2>器件接线图</h2>
      <span class="cnx-project">${esc(p.number)}　/　${esc(p.cabinet)}　/　${esc(p.revision)}</span>
      <select aria-label="切换器件">${devices.map(d=>`<option value="${esc(d.id)}">${esc(d.tag)}　${esc(d.name)}</option>`).join('')}</select>
      <button class="cnx-close" type="button" aria-label="关闭">×</button>
    </div>
    <div class="cnx-body">
      <div class="cnx-device" aria-live="polite"></div>
      <div class="cnx-scroll" tabindex="0" role="region" aria-label="端子及导线">
        <div class="cnx-columns"><span>本端 · 功能 · 层侧</span><span>线号 · 颜色 · 信号</span><span>对端 · 层侧 · 器件</span></div>
        <div class="cnx-lines"></div>
      </div>
    </div>
    <div class="cnx-foot"><span>接点按工程顺序展开，图片用于识别器件。</span><strong>点击导线在工作台中定位</strong></div>`
  const select=dialog.querySelector('select')
  const info=dialog.querySelector('.cnx-device')
  const scroll=dialog.querySelector('.cnx-scroll')
  const lines=dialog.querySelector('.cnx-lines')
  function render(){
    const d=devices[select.selectedIndex]
    const free=d.pins.filter(t=>!links.get(t.id).length)
    const spare=free.filter(t=>t.role==='备用').length
    const field=free.filter(t=>t.role==='现场接口').length
    const nc=free.filter(t=>t.role==='本配置不接').length
    const n=d.pins.reduce((sum,t)=>sum+Math.max(1,links.get(t.id).length),0)
    info.innerHTML=`<div class="cnx-title"><h3>${esc(d.tag)}　${esc(d.name)}</h3>
        <small>${esc(faces[d.face])}　${esc(d.model)}</small></div>
      <div class="cnx-photo">暂无器件图片</div>
      <div class="cnx-totals">
        <strong>已接 ${d.pins.length-free.length} / ${d.pins.length} 个接点</strong>
        <span>备用 ${spare}　${nc?'不接 '+nc+'　':''}${field?'外接 '+field+'　':''}未接待核 ${free.length-spare-nc-field}</span>
      </div>
      ${d.kind==='terminal'&&d.source?`<small class="cnx-source">${esc(d.source)}</small>`:''}
      ${d.kind==='board'&&source(d)?'<small class="cnx-source">移到接线行，在板上查看接点位置</small>':''}`
    const url=source(d)
    if(url){
      const photo=info.querySelector('.cnx-photo'), img=new Image()
      img.alt=d.name
      img.onerror=()=>{photo.textContent='器件图片缺失'}
      img.src=url
      photo.replaceChildren(img)
    }
    lines.style.setProperty('--cnx-rows',n)
    lines.innerHTML=d.pins.map(t=>terminal(d,t,links.get(t.id))).join('')
    scroll.scrollTop=scroll.scrollLeft=info.scrollTop=0
  }
  function pointAt(event){
    const d=devices[select.selectedIndex], photo=info.querySelector('.cnx-photo')
    if(d?.kind!=='board'||!photo)return
    photo.querySelector('.cnx-target')?.remove()
    const row=event.target.closest('[data-point]'),img=photo.querySelector('img')
    const pin=d.pins.find(t=>t.id===row?.dataset.point)
    if(!img?.naturalWidth||!pin)return
    const scale=Math.min(photo.clientWidth/img.naturalWidth,photo.clientHeight/img.naturalHeight)
    const k=d.catalogId&&!d.photoFile?Math.min(photo.clientWidth/d.w,photo.clientHeight/d.h):null
    const dot=document.createElement('span')
    dot.className='cnx-target'
    dot.style.left=photo.clientWidth/2+(pin.x/d.w-.5)*(k?k*d.w:img.naturalWidth*scale)+'px'
    dot.style.top=photo.clientHeight/2+(pin.y/d.h-.5)*(k?k*d.h:img.naturalHeight*scale)+'px'
    dot.textContent=pin.no
    photo.append(dot)
  }
  for(const key of ['pointerover','focusin'])lines.addEventListener(key,pointAt)
  for(const key of ['pointerleave','focusout'])lines.addEventListener(key,()=>info.querySelector('.cnx-target')?.remove())
  if(devices.length){
    select.selectedIndex=Math.max(0,devices.findIndex(d=>d.id===(device?.id??device)))
    select.onchange=render
    render()
  }else{
    select.hidden=true
    dialog.querySelector('.cnx-foot').hidden=true
    dialog.querySelector('.cnx-body').innerHTML='<p class="cnx-empty">工程中暂无已定义接点的器件。</p>'
  }
  dialog.onkeydown=e=>{
    e.stopPropagation()
    if((e.metaKey||e.ctrlKey)&&e.key.toLowerCase()==='s')e.preventDefault()
  }
  dialog.onclick=e=>{
    const wire=e.target.closest('[data-cnx-wire]')
    if(wire){
      dialog.close()
      onSelect(wire.dataset.cnxWire)
    }else if(e.target.closest('.cnx-close'))dialog.close()
  }
  dialog.onclose=()=>dialog.remove()
  document.body.append(dialog)
  dialog.showModal()
}
