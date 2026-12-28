import {esc} from './ui.js'

// 器件正面坐标，原点在左上。局部坐标不随柜内的旋转角度改变。
export function pinMapEditor(host,device,pins,active,onMove,src='',single=false){
  const {w,h}=device
  host.innerHTML=`<div class="pm-hint"><span>点图定位，或拖动绿色端子</span><output></output></div>
    <div class="pm-pad"><div class="pm-face" style="aspect-ratio:${w}/${h};width:min(100%,${250*w/h}px)">
    ${src?`<img src="${esc(src)}" draggable="false" alt="器件正面">`:''}
    ${pins.map((t,i)=>`<button type="button" data-dot="${i}" aria-label="端子 ${esc(t.no)}" title="${esc(t.no)}" ${single&&i!==active?'disabled':''}></button>`).join('')}</div></div>`
  const face=host.querySelector('.pm-face'),dots=Array.from(face.querySelectorAll('button'))
  let current=active,drag
  function paint(){
    pins.forEach((t,i)=>{
      const dot=dots[i]
      dot.classList.toggle('current',i===current)
      dot.style.left=t.x/w*100+'%';dot.style.top=t.y/h*100+'%'
    })
    const selected=pins[current]
    host.querySelector('output').textContent=selected.no+'　'+(+selected.x.toFixed(3))+' × '+(+selected.y.toFixed(3))+' mm'
  }
  function move(x,y){
    const limit=(n,max)=>Math.min(max,Math.max(0,Math.round(n*100)/100))
    Object.assign(pins[current],{x:limit(x,w),y:limit(y,h)})
    paint();onMove(pins[current],current)
  }
  function locate(e){
    const r=face.getBoundingClientRect()
    move((e.clientX-r.left)*w/r.width,(e.clientY-r.top)*h/r.height)
  }
  face.onpointerdown=e=>{
    if(e.button||drag)return
    e.preventDefault()
    if(!single&&e.target.hasAttribute('data-dot'))current=+e.target.dataset.dot
    drag={id:e.pointerId,x:pins[current].x,y:pins[current].y}
    face.setPointerCapture(e.pointerId)
    dots[current].focus({preventScroll:true})
    if(e.target.hasAttribute('data-dot'))paint();else locate(e)
  }
  face.onpointermove=e=>{if(drag?.id===e.pointerId)locate(e)}
  face.onpointerup=e=>{if(drag?.id===e.pointerId)drag=null}
  face.onpointercancel=()=>{if(drag)move(drag.x,drag.y);drag=null}
  face.onkeydown=e=>{
    const step=e.shiftKey?1:.1
    const delta={ArrowUp:[0,-step],ArrowDown:[0,step],ArrowLeft:[-step,0],ArrowRight:[step,0]}[e.key]
    if(!delta)return
    e.preventDefault();e.stopPropagation()
    current=+e.target.dataset.dot
    move(pins[current].x+delta[0],pins[current].y+delta[1])
  }
  paint()
  return paint
}
