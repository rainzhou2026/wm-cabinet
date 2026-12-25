import {drawingTools,drawingLayers,visiblePart} from './draft-tools.js'
import {sheetData,within,annotate,partInfo} from './front-sheet.js'
import {esc,icon} from './ui.js'
import {cabinet,frontEntries,hue,paintWires} from './front-render.js'
import {surfaceImage} from './appearance.js'

const groups={power:'供电与 FE',emr:'机械输出',ssr:'固态输出',ac:'进线',dc:'24 V',axis:'驱动',io:'控制',enc:'编码反馈',door:'柜门',field:'现场'}
export async function openFront(p,analysis,locate,procure,issues,initialWire){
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
  const {sheets,items,plane}=sheetData(p,view)
  const layers=drawingLayers()
  const notes=(p.fixture==='assembled'?'<p>XP、XM 分别接 24 V 和 0 V。XI 为输入，XO 为输出，XD 为过门端子，XT 为分配端子。现场线接端子 B 侧。</p><p>'+esc(p.scope)+'</p>':view?'<b>单轴音圈控制柜 · 230 V AC / 24 V DC</b><p>柜门正面看灯色，背面看接线。圆点为端子，交叉处不相接。黄色短横条是桥接片，UT 单片上下贯通。</p><p>J4 和 PU210 侧面端口按手册展开，电机为厂家侧照。SH1、SH2 表示远端绝缘的屏蔽层。</p>':p.fixture==='opta-io'?'<b>J0　外部 24 V DC 进线</b><p>F1 主机及扩展　F2 机械输出　F3 固态输出。三路柜外熔断，M 为 0 V，FE 为独立功能地。A1 与 A2 通过侧面 AUX 直连。</p><p>分线块六孔共电位，上排 1–3，下排 4–6。交叉处不导通。Opta 用厂商产品照，PTFIX 为生成的正视参考图。</p>':
       '<p>显示安装板范围内的走线。过门线和现场线画到分界点，另一端见接线表。</p>')
  const tabs=[...sheets.map(r=>r.name),'接线表'].map((name,i)=>
    `<button role="tab" data-sheet="${i}">${i===sheets.length?icon('Table2',15):''}${esc(name)}</button>`).join('')
  const tool=(cmd,name,label,text='')=>`<button data-do="${cmd}" title="${label}" aria-label="${label}">${icon(name,16)}${text&&'<span>'+text+'</span>'}</button>`
  const pending=(analysis.issues||[]).filter(i=>i.level==='待核实')
  const conflicts=(analysis.issues||[]).filter(i=>i.level==='冲突')
  const checks=[conflicts.length&&conflicts.length+' 项冲突',pending.length&&pending.length+' 项待核实'].filter(Boolean).join('　')
  el.innerHTML=`
    <div class="front-top">
      ${tool('exit','ChevronLeft',initialWire?'返回实训':locate?'返回工作台':'返回配柜预览',initialWire?'返回实训':locate?'工作台':'返回')}
      <h2>整柜接线图</h2><span class="front-project" title="${esc(p.title)}">${esc(p.title)}</span>
      ${locate?tool('training','Cable','以当前工程练习接线','电气实训'):''}
      ${procure?tool('procure','ClipboardList','已有硬件与采购','库存与采购'):''}
      ${tool('png','Download','保存整柜 PNG','导出 PNG')}
      ${tool('side','PanelRight','显示或隐藏侧栏','侧栏')}
    </div>
    <div class="front-main">
      <div class="front-drawing">
        <div class="front-tools">
          <div class="draft-actions"></div>
          <button data-do="labels" aria-pressed="false" title="显示或隐藏线号">${icon('Cable',15)}<span>线号</span></button>
          <div class="front-zoom">
            ${tool('minus','Minus','缩小')}<output title="相对于当前图纸的缩放比例">100%</output>${tool('plus','Plus','放大')}
            ${tool('fit','Scan','适应窗口','适应窗口')}
          </div>
        </div>
        <div class="front-stage">
          <div class="front-paper" aria-hidden="true">
            <div class="front-stamp">
              <span class="front-key"><i></i>接线端点${view?.bridges?.length?'<i></i>桥接片':''}<span>交叉处不连接</span></span>
              <span>工程号 <b>${esc(p.number)}</b></span><span>柜号 <b>${esc(p.cabinet)}</b></span>
              <span>版本 <b>${esc(p.revision)}</b></span><span>${esc(p.status)}</span>
            </div>
          </div>
          <canvas aria-label="整柜实物接线图，点击导线追踪两端"></canvas>
        </div>
        <div class="front-bottom">
          <span class="front-hint">滚轮缩放　拖动平移　单击导线追踪两端</span>
          ${checks&&issues?'<button class="front-checks" data-do="issues" title="查看校验结果">'+esc(checks)+icon('ChevronRight',13)+'</button>':'<span class="front-checks">'+esc(checks)+'</span>'}
        </div>
      </div>
      <div class="front-split" role="separator" aria-orientation="vertical" aria-label="调整侧栏宽度" tabindex="0" title="拖动调整宽度，双击复位"></div>
      <div class="front-side">
        <div class="front-part" hidden></div>
        <div class="front-filter">
          <div class="front-head"><h3>接线表</h3><span class="front-count" aria-live="polite"></span>
            <select aria-label="筛选回路"><option value="">全部回路</option>${opts.map(([id,title])=>`<option value="${id}">${title}</option>`).join('')}</select>
          </div>
          <label class="front-find">${icon('Search',15)}<input type="search" placeholder="查找线号、端子或信号" aria-label="查找线号、端子或信号"><kbd>Ctrl+F</kbd></label>
        </div>
        <div class="front-lines">
          <div class="front-cols"><span>线号</span><span>起点</span><span>终点</span><span>信号</span><span class="register-only">颜色</span><span class="register-only">截面 mm²</span><span class="register-only">线材</span><span class="register-only">工序</span><span class="register-only">电缆</span></div>
          <div class="front-list"></div>
        </div>
        <div class="front-legend"></div>
        <details class="front-notes"><summary>${icon('ChevronDown',15)}接线说明</summary><div>${notes}</div></details>
      </div>
    </div>
    <div class="front-docs" role="tablist" aria-label="图纸页签">${tabs}</div>`
  document.body.append(el)
  const $=s=>el.querySelector(s),stage=$('.front-stage'),canvas=$('canvas'),c=canvas.getContext('2d')
  const paper=$('.front-paper'),search=$('.front-find input'),filter=$('.front-filter select'),lines=$('.front-list')
  const props=$('.front-part'),side=$('.front-side'),split=$('.front-split')
  const clamp=(v,lo,hi)=>Math.max(lo,Math.min(v,hi))
  let sheet=sheets[0],register=false,zoom=1,x=0,y=0,scale,ox,oy,drag,selected,part,shown=[],area=null,hits=[]
  const at=pt=>({x:pt.x*scale+ox,y:pt.y*scale+oy})
  const toPlan=pt=>({x:(pt.x-ox)/scale,y:(pt.y-oy)/scale})
  const original=view||p.panel
  const plate=document.createElement('canvas'),px=Math.min(9,(p.axisType==='servo'?6400:3800)/Math.max(original.w,original.h))
  plate.width=(original.w+12)*px;plate.height=(original.h+12)*px
  function basePlate(options=layers){
    const ctx=plate.getContext('2d')
    ctx.resetTransform();ctx.clearRect(0,0,plate.width,plate.height)
    ctx.scale(px,px);ctx.translate(6,6)
    cabinet(ctx,p,images,view,options)
  }
  basePlate()
  const tools=drawingTools({
    host:stage,bar:$('.draft-actions'),surface:canvas,layers,toPlan,toScreen:at,
    plane:pt=>within(sheet,pt)&&plane(pt),
    frame:(a,b)=>{
      const u=toPlan(a),v=toPlan(b)
      area={x:Math.min(u.x,v.x),y:Math.min(u.y,v.y),w:Math.abs(u.x-v.x),h:Math.abs(u.y-v.y)}
      redraw()
    },
    redraw:key=>{
      if(['devices','rail','duct'].includes(key))basePlate()
      if(part&&!visiblePart(part.d,layers))closePart()
      if(!layers.wires&&selected)setFocus('')
      else redraw()
    }
  })
  function redraw(){
    const cw=stage.clientWidth,ch=stage.clientHeight
    if(!cw||!ch||register)return
    const {w,h}=sheet,dpi=Math.max(devicePixelRatio,1.5)
    const pad=cw<600?10:24
    const stamp=cw>=600&&ch>380&&(ch-pad*2-34)*w/h>570?34:0
    const baseScale=Math.min((cw-pad*2)/w,(ch-pad*2-stamp)/h)
    if(area){
      zoom=clamp(Math.min((cw-32)/area.w,(ch-32)/area.h)/baseScale,1,14)
      x=(sheet.x+w/2-area.x-area.w/2)*zoom*baseScale
      y=(sheet.y+h/2-area.y-area.h/2)*zoom*baseScale
    }
    scale=zoom*baseScale
    const whole=zoom===1
    const pw=w*scale,ph=h*scale
    if(whole){x=0;y=-stamp/2}
    else{
      const limitX=Math.max(0,(pw-cw)/2+12),limitY=Math.max(0,(ph-ch)/2+12)
      x=clamp(x,-limitX,limitX)
      y=clamp(y,-limitY,limitY)
    }
    ox=(cw-pw)/2+x-sheet.x*scale;oy=(ch-ph)/2+y-sheet.y*scale
    paper.hidden=!whole
    if(whole)Object.assign(paper.style,{width:pw+'px',height:(ph+stamp)+'px'})
    $('.front-stamp').hidden=!stamp
    canvas.classList.toggle('zoomed',!whole)
    $('.front-zoom output').textContent=Math.round(zoom*100)+'%'
    $('[data-do="minus"]').disabled=whole
    $('[data-do="plus"]').disabled=zoom>=14
    $('[data-do="labels"]').setAttribute('aria-pressed',String(layers.numbers))
    if(canvas.width!==Math.round(cw*dpi)||canvas.height!==Math.round(ch*dpi)){
      canvas.width=Math.round(cw*dpi);canvas.height=Math.round(ch*dpi)
    }
    const top=at(sheet)
    c.resetTransform();c.clearRect(0,0,canvas.width,canvas.height)
    c.save();c.scale(dpi,dpi)
    c.beginPath();c.rect(top.x,top.y,pw,ph);c.clip()
    c.save();c.translate(ox,oy);c.scale(scale,scale)
    c.imageSmoothingQuality=zoom<=2?'medium':'low'
    c.drawImage(plate,-6,-6,original.w+12,original.h+12)
    const cables=layers.wires?shown.filter(t=>t.path):[]
    if(!selected)paintWires(c,cables,null,false,scale)
    c.restore()
    const inView=items.filter(i=>within(sheet,i.center))
    hits=annotate(c,inView,part,layers,scale,{at,w:cw,h:ch},selected?[]:cables)
    if(selected){
      c.translate(ox,oy);c.scale(scale,scale)
      paintWires(c,cables,selected.w.id,false,scale)
    }
    c.restore()
    tools.refresh()
  }
  function closePart(){
    props.hidden=true;side.classList.remove('inspecting');part=null
  }
  function showPart(item){
    setFocus('')
    if(el.classList.contains('no-side'))$('[data-do="side"]').click()
    part=item
    side.classList.add('inspecting');props.hidden=false
    props.innerHTML=partInfo(part.d,list,locate)
    redraw()
  }
  function openSheet(i){
    sheet.camera={zoom,x,y,area}
    register=i===sheets.length
    el.classList.toggle('register',register)
    $('[data-do="side"]').disabled=register
    if(!register)sheet=sheets[i]
    ;({zoom=1,x=0,y=0,area=null}=sheet.camera||{})
    for(const tab of el.querySelectorAll('[data-sheet]')){
      const on=Number(tab.dataset.sheet)===i
      tab.setAttribute('aria-selected',String(on))
      if(on)tab.scrollIntoView({block:'nearest',inline:'nearest'})
    }
    tools.reset();closePart()
    search.value='';filter.value=''
    update()
  }
  function related(t){
    if(register||!sheet.side)return true
    const face=sheet.side==='face'?'door':sheet.side
    return t.ends.some(end=>end?.d.face===face)||t.points.some(pt=>within(sheet,pt))
  }
  function trace(id){
    openSheet(0)
    setFocus(id)
    if(selected?.path)fitLine()
  }
  function update(){
    const input=search.value.toLowerCase().trim()
    const matches=list.filter(related)
    shown=matches.filter(({w,a,b})=>(!filter.value||w.group===filter.value)&&[a,b,w.no,w.signal,w.color].join(' ').toLowerCase().includes(input))
    const routed=shown.filter(t=>t.path).length
    $('.front-count').textContent=(shown.length===matches.length?'':shown.length+' / ')+matches.length+' 根'+
      (routed<shown.length?'，'+(shown.length-routed)+' 根无路径':'')
    lines.innerHTML=shown.map(({w,a,b,path})=>{
      const signal=path?w.signal:'安装板无可用路径'
      return `<button data-line="${esc(w.id)}" title="${esc([w.no,a+' → '+b,signal,w.color].join('　'))}">
        <b><i class="${w.color==='黄绿双色'?'earth':''}" style="background-color:${hue(w)}"></i>${esc(w.no)}</b>
        <span>${esc(a)}</span><span>${esc(b)}</span><small>${esc(signal)}</small>${register?[w.color,w.area||'—',w.material,w.stage,w.cable].map(v=>'<span>'+esc(v||'—')+'</span>').join(''):''}</button>`
    }).join('')||`<div class="front-empty">${list.length?'没有匹配的导线<button data-do="reset">清除筛选</button>':'当前工程还没有接线'}</div>`
    $('.front-lines').scrollTop=0
    setFocus('')
  }
  function setFocus(id,fromCanvas=false){
    selected=shown.find(t=>t.w.id===id)
    for(const b of lines.querySelectorAll('[data-line]')){
      const on=b.dataset.line===id
      b.classList.toggle('on',on)
      b.setAttribute('aria-pressed',String(on))
    }
    const legend=$('.front-legend'),hint=$('.front-hint')
    legend.hidden=!selected
    if(selected){
      const {w,a,b,path}=selected
      layers.wires=true
      const spec=[w.color,w.area&&w.area+' mm²',w.material,w.cable,w.core,w.stage].filter(Boolean)
      const pair=w.no+'　'+a+' → '+b
      hint.textContent=pair
      $('.front-notes').open=false
      legend.innerHTML=`<div class="front-status"><b>${esc(pair)}</b>${tool('clear','X','取消高亮')}</div>
        <div>${esc(w.signal)}</div><div class="front-spec">${esc(spec.join('　'))}</div>
        <div class="front-actions">${register||sheet.side==='face'?tool('trace','Route','在整柜图追踪','在整柜图追踪'):path?tool('linefit','ZoomIn','放大此线','放大此线'):''}
        ${locate?tool('locate','LocateFixed','在工作台定位此线','在工作台定位'):''}</div>`
    }else{
      hint.textContent=sheet.side==='face'?'点击操作件查看端子和接线':'单击导线追踪两端　Shift + 单击选取器件'
      legend.replaceChildren()
    }
    if(selected)lines.querySelector('button.on').scrollIntoView({block:'nearest'})
    if(!register&&selected?.path&&!fromCanvas&&zoom>1&&sheet.side!=='face'){
      const outside=t=>t.x*scale+ox<0||t.x*scale+ox>stage.clientWidth||t.y*scale+oy<0||t.y*scale+oy>stage.clientHeight
      if(outside(selected.points[0])||outside(selected.points.at(-1)))return fitLine()
    }
    redraw()
  }
  function changeZoom(z,u=stage.clientWidth/2,v=stage.clientHeight/2){
    const next=clamp(z,1,14),factor=next/zoom
    area=null
    x=(x-u+stage.clientWidth/2)*factor+u-stage.clientWidth/2
    y=(y-v+stage.clientHeight/2)*factor+v-stage.clientHeight/2
    zoom=next;redraw()
  }
  function fitLine(){
    if(sheet.side&&selected.points.some(pt=>!within(sheet,pt)))return trace(selected.w.id)
    const xs=selected.points.map(t=>t.x),ys=selected.points.map(t=>t.y)
    const margin=36
    area={x:Math.min(...xs)-margin,y:Math.min(...ys)-margin,
      w:Math.max(...xs)-Math.min(...xs)+2*margin,h:Math.max(...ys)-Math.min(...ys)+2*margin}
    redraw()
  }
  el.onclick=e=>{
    const b=e.target.closest('button')
    if(!b)return
    const {line,do:cmd}=b.dataset
    if(cmd==='training')return import('./training.js').then(m=>m.openTraining(p,analysis,true))
    if(b.dataset.sheet!=null)return openSheet(Number(b.dataset.sheet))
    if(b.dataset.trace)return trace(b.dataset.trace)
    if(cmd==='trace'&&selected)return trace(selected.w.id)
    if(cmd==='backlist'){closePart();redraw();return}
    if(cmd==='partopen'&&part&&locate){el.close();locate(part.d.id);return}
    if(line){
      setFocus(selected?.w.id===line?'':line)
    }
    if(cmd==='side'){
      const hidden=el.classList.toggle('no-side')
      b.setAttribute('aria-pressed',String(!hidden))
    }
    if(cmd==='reset'){search.value='';filter.value='';update();search.focus()}
    if(cmd==='clear')setFocus('')
    if(cmd==='linefit'&&selected?.path)fitLine()
    if(cmd==='locate'&&locate){el.close();locate(selected.w.id)}
    if(cmd==='issues'&&issues){el.close();issues()}
    if(cmd==='procure'&&procure){el.close();procure()}
    if(cmd==='exit')el.close()
    if(cmd==='labels'){layers.numbers=!layers.numbers;if(layers.numbers)layers.wires=true;redraw()}
    if(cmd==='fit'){tools.reset();changeZoom(1)}
    if(cmd==='plus'||cmd==='minus')changeZoom(zoom*(cmd==='plus'?1.4:1/1.4))
    if(cmd==='png'){
      const out=document.createElement('canvas');out.width=plate.width;out.height=plate.height
      const ctx=out.getContext('2d');ctx.scale(px,px);ctx.translate(6,6)
      // 输出保持原始图面、标注与全量走线，不受当前页签和可见图层影响。
      try{
        basePlate(null)
        ctx.drawImage(plate,-6,-6,original.w+12,original.h+12)
        paintWires(ctx,list.filter(t=>t.path),'',true)
      }finally{basePlate()}
      out.toBlob(blob=>{
        const a=document.createElement('a');a.href=URL.createObjectURL(blob)
        a.download=p.number+'_'+p.revision+'_整柜实物接线图.png';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),2000)
      })
    }
  }
  function resizeSide(value){
    const w=clamp(Math.round(value),322,Math.max(322,el.clientWidth-550))
    el.style.setProperty('--wire-width',w+'px')
    split.setAttribute('aria-valuenow',String(w))
  }
  split.onpointerdown=e=>{e.preventDefault();split.setPointerCapture(e.pointerId)}
  split.onpointermove=e=>{if(split.hasPointerCapture(e.pointerId))resizeSide(el.getBoundingClientRect().right-e.clientX)}
  split.ondblclick=()=>el.style.removeProperty('--wire-width')
  split.onkeydown=e=>{
    if(['ArrowLeft','ArrowRight'].includes(e.key)){
      e.preventDefault()
      resizeSide(side.clientWidth+(e.key==='ArrowLeft'?20:-20))
    }
  }
  lines.ondblclick=e=>{
    const id=e.target.closest('[data-line]')?.dataset.line
    if(id&&register)trace(id)
  }
  canvas.onwheel=e=>{e.preventDefault();changeZoom(zoom*Math.exp(-e.deltaY*.002),e.offsetX,e.offsetY)}
  canvas.onpointerdown=e=>{canvas.setPointerCapture(e.pointerId);drag=[e.clientX,e.clientY,x,y]}
  canvas.onpointermove=e=>{
    if(!drag||zoom<=1)return
    area=null
    x=drag[2]+e.clientX-drag[0];y=drag[3]+e.clientY-drag[1];redraw()
  }
  canvas.onpointercancel=()=>{drag=null}
  canvas.onpointerup=e=>{
    if(!drag)return
    const [u,v]=drag;drag=null
    if(Math.hypot(e.clientX-u,e.clientY-v)>4)return
    const mouse={x:e.offsetX,y:e.offsetY},pt=toPlan(mouse)
    if(!within(sheet,pt)){closePart();setFocus('');return}
    const badge=hits.find(b=>within(b,mouse))
    if(badge&&!selected)return showPart(badge.item)
    const under=items.filter(i=>visiblePart(i.d,layers)&&within(i,pt)&&within(sheet,i.center))
    const device=under.find(i=>!['rail','duct'].includes(i.d.kind))||under.at(-1)
    c.save();c.resetTransform();c.lineWidth=Math.max(1.45,6/scale)
    const hit=layers.wires?shown.filter(t=>t.path&&c.isPointInStroke(t.path,pt.x,pt.y)):[]
    c.restore()
    if(badge&&!hit.length)return showPart(badge.item)
    if(device&&(!hit.length||e.shiftKey))return showPart(device)
    closePart()
    setFocus(hit[hit.findIndex(t=>t.w.id===selected?.w.id)+1]?.w.id||'',true)
  }
  search.oninput=filter.onchange=update
  el.onkeydown=e=>{
    e.stopPropagation()
    if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='f'){
      e.preventDefault()
      if(part){closePart();redraw()}
      if(!register&&el.classList.contains('no-side'))$('[data-do="side"]').click()
      search.focus();search.select()
    }else if(e.key==='Escape'&&tools.escape()){
      e.preventDefault()
    }else if(e.key==='Escape'&&part){
      e.preventDefault();closePart();redraw()
    }else if(e.target.dataset.sheet!=null&&['ArrowLeft','ArrowRight'].includes(e.key)){
      e.preventDefault()
      const next=e.key==='ArrowLeft'?e.target.previousElementSibling:e.target.nextElementSibling
      if(next){next.click();next.focus()}
    }else if(e.key==='Escape'&&selected&&!(e.target===search&&search.value)){
      e.preventDefault();setFocus('')
    }else if(e.target.dataset.line&&['ArrowUp','ArrowDown'].includes(e.key)){
      const next=e.key==='ArrowUp'?e.target.previousElementSibling:e.target.nextElementSibling
      e.preventDefault()
      if(next){next.focus({preventScroll:true});setFocus(next.dataset.line)}
    }
  }
  const observer=new ResizeObserver(redraw)
  el.onclose=()=>{observer.disconnect();el.remove()}
  el.showModal();el.focus({preventScroll:true});observer.observe(stage);openSheet(0)
  if(initialWire)trace(initialWire)
}
