import {icon,esc} from './ui.js'

export const drawingLayers=()=>({devices:true,rail:true,duct:true,tags:true,pins:false,wires:true,numbers:false})
export const visiblePart=(d,layers)=>layers[['duct','rail'].includes(d.kind)?d.kind:'devices']
const names={devices:'器件',rail:'安装导轨',duct:'配线槽',tags:'器件位号',pins:'端子号',wires:'导线',numbers:'线号'}
const label={window:'框选放大',measure:'测量',layers:'图层'}
const tool=(id,svg)=>`<button type="button" data-draw="${id}" title="${label[id]}" aria-label="${label[id]}" aria-pressed="false">${icon(svg,16)}<span>${label[id]}</span></button>`

// 两种画布共用手势与图层开关。测量端点保存在图纸坐标内，不随视口变换漂移。
export function drawingTools({host,bar,surface,layers,redraw,toPlan,toScreen,frame,plane,activate}){
  bar.innerHTML=tool('window','SquareDashedMousePointer')+tool('measure','Ruler')+tool('layers','Layers')
  const menu=document.createElement('div'),overlay=document.createElement('div')
  menu.className='draft-layers';menu.hidden=true
  menu.innerHTML=`<div><strong>图层显示</strong><button type="button" title="关闭图层" aria-label="关闭图层">${icon('X',14)}</button></div>`+
    Object.entries(names).map(([k,v])=>`<label><input type="checkbox" data-layer="${k}">${v}</label>`).join('')
  overlay.className='draft-overlay'
  host.append(menu,overlay)
  let mode='',point,end,origin,drag,warning=''
  const buttons=bar.querySelectorAll('[data-draw]')
  function sync(){
    for(const b of buttons)b.setAttribute('aria-pressed',String(b.dataset.draw==='layers'?!menu.hidden:b.dataset.draw===mode))
    for(const input of menu.querySelectorAll('input'))input.checked=layers[input.dataset.layer]
    surface.classList.toggle('draft-cross',!!mode)
  }
  function refresh(){
    let hint=warning,shape=''
    if(mode==='window'){
      hint='拖出矩形放大　Esc 退出'
      if(drag&&origin){
        const x=Math.min(drag.x,origin.x),y=Math.min(drag.y,origin.y)
        shape=`<rect x="${x}" y="${y}" width="${Math.abs(drag.x-origin.x)}" height="${Math.abs(drag.y-origin.y)}" fill="#2b89ed24" stroke="#0065bc" stroke-dasharray="5 3"/>`
      }
    }
    if(mode==='measure'){
      if(!hint)hint=point?(end?'单击重新测量　Esc 退出':'选取第二点　Esc 退出'):'选取两点测量平面距离　Esc 退出'
      if(point){
        const a=toScreen(point),b=toScreen(end||drag||point)
        const dot=p=>`<circle cx="${p.x}" cy="${p.y}" r="4" stroke="white" fill="#0059a6" stroke-width="1.6"/>`
        shape=dot(a)
        if(end||drag){
          const q=end||drag,dx=q.x-point.x,dy=q.y-point.y,mm=Math.hypot(dx,dy).toFixed(1)
          const line=`<line x1="${a.x}" y1="${a.y}" x2="${b.x}" y2="${b.y}"`
          shape=`${line} stroke="white" stroke-width="4"/>${line} stroke="#0059a6" stroke-width="2"/>${dot(a)}${dot(b)}`
          if(!warning)hint=`${mm} mm　ΔX ${dx.toFixed(1)}　ΔY ${dy.toFixed(1)}　Esc 退出`
        }
      }
    }
    overlay.innerHTML=shape?`<svg width="100%" height="100%">${shape}</svg>`:''
    if(hint)overlay.insertAdjacentHTML('beforeend',`<span>${esc(hint)}</span>`)
    sync()
  }
  function reset(next=''){
    mode=next;point=end=drag=origin=null;warning='';menu.hidden=true;refresh()
  }
  function escape(){
    if(!menu.hidden){menu.hidden=true;sync();return true}
    if(!mode)return false
    reset();return true
  }
  bar.onclick=e=>{
    const action=e.target.closest('button')?.dataset.draw
    if(!action)return
    if(action==='layers'){
      menu.hidden=!menu.hidden
      if(!menu.hidden){
        const b=e.target.closest('button').getBoundingClientRect(),h=host.getBoundingClientRect()
        menu.style.left=Math.max(4,Math.min(h.width-menu.offsetWidth-4,b.left-h.left))+'px'
      }
      sync();return
    }
    reset(mode===action?'':action)
    if(mode)activate?.()
  }
  menu.querySelector('button').onclick=()=>escape()
  menu.onchange=e=>{
    const key=e.target.dataset.layer
    layers[key]=e.target.checked
    if(key==='numbers'&&layers.numbers)layers.wires=true
    if(key==='wires'&&!layers.wires)layers.numbers=false
    sync();redraw(key)
  }
  const pos=e=>{
    const box=surface.getBoundingClientRect()
    return {x:e.clientX-box.left,y:e.clientY-box.top}
  }
  function measure(screen,commit){
    const p=toPlan(screen),face=plane(p)
    if(!face||point&&face!==point.face){
      warning='请在同一安装面选点，示意区域无法量距'
      drag=null;return
    }
    warning=''
    if(!point)point={x:p.x,y:p.y,face}
    else if(commit){end=p;drag=null}
    else drag=p
  }
  surface.addEventListener('pointerdown',e=>{
    if(!menu.hidden)escape()
    if(!mode)return
    e.stopImmediatePropagation();e.preventDefault()
    if(!e.isPrimary||e.button!==0)return
    origin=pos(e);surface.setPointerCapture(e.pointerId)
    if(mode==='measure'){
      if(end)point=end=null
      if(!point)measure(origin,false)
      else measure(origin,true)
    }
    refresh()
  },true)
  surface.addEventListener('pointermove',e=>{
    if(!mode)return
    e.stopImmediatePropagation()
    if(!e.isPrimary)return
    if(mode==='window'&&origin)drag=pos(e)
    else if(mode==='measure'&&point&&!end)measure(pos(e),false)
    else return
    refresh()
  },true)
  surface.addEventListener('pointerup',e=>{
    if(!mode)return
    e.stopImmediatePropagation()
    if(!e.isPrimary||!origin)return
    const a=origin,b=pos(e)
    origin=drag=null
    if(mode==='window'&&Math.min(Math.abs(a.x-b.x),Math.abs(a.y-b.y))>6){
      reset();frame(a,b);return
    }
    if(mode==='measure'&&point&&!end&&Math.hypot(b.x-a.x,b.y-a.y)>5)measure(b,true)
    refresh()
  },true)
  surface.addEventListener('pointercancel',()=>{if(mode)reset()},true)
  return {reset,refresh,escape,get active(){return !!mode}}
}
