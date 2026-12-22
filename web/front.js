import {esc,icon} from './ui.js'
import {cabinet,frontEntries,hue,paintWires} from './front-render.js'
import {surfaceImage} from './appearance.js'

const groups={power:'供电与 FE',emr:'机械输出',ssr:'固态输出',ac:'进线',dc:'24 V',axis:'驱动',io:'控制',enc:'编码反馈',door:'柜门',field:'现场'}
export async function openFront(p,analysis,locate,procure){
  const list=frontEntries(p,analysis)
  const images=new Map()
  const view=analysis.overview
  await Promise.all(p.devices.filter(d=>view||d.face==='panel').map(async d=>{
    images.set(d.id,await surfaceImage(d))
    if(view&&d.face==='door'&&d.kind!=='duct')images.set(d.id+'-face',await surfaceImage(d,true))
  }))
  const el=document.createElement('dialog')
  el.className='front-view';el.setAttribute('aria-label','整柜实物接线图')
  const opts=Object.entries(groups).filter(([id])=>list.some(t=>t.w.group===id))
  el.innerHTML='<div class="front-top"><h2>整柜实物接线图</h2><span>'+esc(p.title)+'　/　'+esc(p.revision)+'</span>'+
    '<div class="front-tools"><button data-do="minus" aria-label="缩小">−</button><button data-do="fit">适应窗口</button><button data-do="plus" aria-label="放大">＋</button><button data-do="labels">线号</button></div>'+
    (procure?'<button class="outline" data-do="procure">已有硬件与采购</button>':'')+
    '<button class="outline" data-do="png">保存整柜 PNG</button><button data-do="exit" aria-label="关闭">'+icon('X')+'</button></div>'+
    '<div class="front-main"><div class="front-stage"><canvas aria-label="安装板正视，点击导线高亮两端"></canvas></div>'+
    '<div class="front-side"><div class="front-filter"><div><button data-mode="">全部</button>'+opts.map(([k,v])=>'<button data-mode="'+k+'">'+v+'</button>').join('')+'</div>'+
    '<input type="search" placeholder="查线号、端子或信号" aria-label="查线号、端子或信号"><div class="front-status"></div></div>'+
    '<div class="front-list"></div><div class="front-legend"></div></div></div>'
  document.body.append(el)
  const $=s=>el.querySelector(s),stage=$('.front-stage'),canvas=$('canvas'),c=canvas.getContext('2d')
  const {w,h}=view||p.panel
  let zoom=1,x=0,y=0,scale,ox,oy,drag,focus='',group='',shown=[],numbers=false
  const plate=document.createElement('canvas'),px=Math.min(9,(p.axisType==='servo'?6400:3800)/Math.max(w,h))
  plate.width=(w+12)*px;plate.height=(h+12)*px
  const base=plate.getContext('2d');base.scale(px,px);base.translate(6,6);cabinet(base,p,images,view)
  const draw=(ctx,all=false)=>{
    ctx.drawImage(plate,-6,-6,w+12,h+12)
    paintWires(ctx,(all?list:shown).filter(t=>t.path),all?'':focus,all||numbers)
  }
  function redraw(){
    const cw=stage.clientWidth,ch=stage.clientHeight
    const dpi=Math.max(devicePixelRatio,1.5)
    canvas.width=cw*dpi;canvas.height=ch*dpi
    scale=zoom*Math.min((cw-20)/(w+12),(ch-24)/(h+12))
    ox=cw/2+x-w/2*scale;oy=ch/2+y-h/2*scale
    c.setTransform(dpi*scale,0,0,dpi*scale,ox*dpi,oy*dpi);draw(c)
  }
  function update(){
    const input=$('input').value.toLowerCase().trim()
    shown=list.filter(({w,a,b})=>(!group||group===w.group)&&[a,b,w.no,w.signal,w.color].join(' ').toLowerCase().includes(input))
    for(const b of el.querySelectorAll('[data-mode]'))b.classList.toggle('on',group===b.dataset.mode)
    $('.front-list').innerHTML=shown.map(({w,a,b,path})=>'<button data-line="'+esc(w.id)+'"><i style="background:'+hue(w)+'"></i><b>'+esc(w.no)+'</b><span>'+esc(a)+' → '+esc(b)+'</span><small>'+esc(path?w.signal:'安装板无可用路径')+'</small></button>').join('')
    setFocus('')
  }
  function setFocus(id,reveal=false){
    const item=shown.find(t=>t.w.id===id)
    focus=item?.w.id||''
    for(const b of el.querySelectorAll('[data-line]')){
      b.classList.toggle('on',b.dataset.line===focus)
      if(reveal&&b.classList.contains('on'))b.scrollIntoView({block:'nearest'})
    }
    $('.front-status').innerHTML=item?'<b>'+esc(item.w.no+'　'+item.a+' → '+item.b)+'</b><button data-do="clear">取消高亮</button>':
        '<b>显示 '+shown.filter(t=>t.path).length+' / '+list.length+' 根</b><span>点击导线或线号追踪两端</span>'
    $('.front-legend').innerHTML=item?'<div><strong>'+esc(item.w.signal)+'</strong>　'+esc(item.w.color)+'　'+(item.w.area?esc(item.w.area)+' mm²':esc(item.w.material))+'</div>'+(locate?'<button data-do="locate" class="outline">在工作台定位此线</button>':'<small>按需求配柜预览 · 关闭后可修改需求和库存</small>'):
      (p.fixture==='assembled'?'<b>'+esc(p.title)+'</b><p>XP 与 XM 分别配 24 V 与 0 V，黄色为桥接片。XI 输入、XO 输出、XD 过门、XT 分配，现场接线至端子 B 侧。</p><p>'+esc(p.scope)+'</p>':view?'<b>单轴音圈控制柜 · 230 V AC / 24 V DC</b><p>柜门正面看灯色，背面看接线。圆点为端子，交叉处不相接。黄色短横条是桥接片，UT 单片上下贯通。</p><p>J4 和 PU210 侧面端口按手册展开，电机为厂家侧照。SH1、SH2 表示远端绝缘的屏蔽层。</p>':p.fixture==='opta-io'?'<b>J0　外部 24 V DC 进线</b><p>F1 主机及扩展　F2 机械输出　F3 固态输出。三路柜外熔断，M 为 0 V，FE 为独立功能地。A1 与 A2 通过侧面 AUX 直连。</p><p>分线块六孔共电位，上排 1–3，下排 4–6。交叉处不导通。Opta 用厂商产品照，PTFIX 为生成的正视参考图。</p>':
       '<p>显示安装板范围内的走线。过门线和现场线在分界点结束，完整对端见右侧列表。</p>')
    redraw()
  }
  function changeZoom(z,u=stage.clientWidth/2,v=stage.clientHeight/2){
    const next=Math.max(1,Math.min(8,z)),factor=next/zoom
    x=next===1?0:(x-u+stage.clientWidth/2)*factor+u-stage.clientWidth/2
    y=next===1?0:(y-v+stage.clientHeight/2)*factor+v-stage.clientHeight/2
    zoom=next;redraw()
  }
  el.onclick=e=>{
    const b=e.target.closest('button')
    if(!b)return
    const {mode,line,do:cmd}=b.dataset
    if(mode!=null){group=mode;$('input').value='';update()}
    if(line)setFocus(focus===line?'':line)
    if(cmd==='clear')setFocus('')
    if(cmd==='locate'&&locate){el.close();locate(focus)}
    if(cmd==='procure'){el.close();procure()}
    if(cmd==='exit')el.close()
    if(cmd==='labels'){numbers=!numbers;b.classList.toggle('on',numbers);redraw()}
    if(cmd==='fit')changeZoom(1)
    if(cmd==='plus'||cmd==='minus')changeZoom(zoom*(cmd==='plus'?1.4:1/1.4))
    if(cmd==='png'){
      const out=document.createElement('canvas');out.width=plate.width;out.height=plate.height
      const ctx=out.getContext('2d');ctx.scale(px,px);ctx.translate(6,6);draw(ctx,true)
      out.toBlob(blob=>{
        const a=document.createElement('a');a.href=URL.createObjectURL(blob)
        a.download=p.number+'_'+p.revision+'_整柜实物接线图.png';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),2000)
      })
    }
  }
  canvas.onwheel=e=>{e.preventDefault();changeZoom(zoom*Math.exp(-e.deltaY*.002),e.offsetX,e.offsetY)}
  canvas.onpointerdown=e=>{canvas.setPointerCapture(e.pointerId);drag=[e.clientX,e.clientY,x,y]}
  canvas.onpointermove=e=>{
    if(!drag||zoom<=1)return
    x=drag[2]+e.clientX-drag[0];y=drag[3]+e.clientY-drag[1];redraw()
  }
  canvas.onpointercancel=()=>{drag=null}
  canvas.onpointerup=e=>{
    if(!drag)return
    const [u,v]=drag;drag=null
    if(Math.hypot(e.clientX-u,e.clientY-v)>4)return
    c.save();c.resetTransform();c.lineWidth=Math.max(1.45,6/scale)
    const hit=shown.filter(t=>t.path&&c.isPointInStroke(t.path,(e.offsetX-ox)/scale,(e.offsetY-oy)/scale))
    c.restore()
    setFocus(hit[hit.findIndex(t=>t.w.id===focus)+1]?.w.id||'',true)
  }
  $('input').oninput=update
  el.onkeydown=e=>e.stopPropagation()
  const observer=new ResizeObserver(redraw)
  el.onclose=()=>{observer.disconnect();el.remove()}
  el.showModal();observer.observe(stage);update()
}
