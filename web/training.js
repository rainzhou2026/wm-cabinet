import {api,esc,icon} from './ui.js'
import {colors} from './model.js'
import {source} from './appearance.js'
import {arrange,check,clear,connect,course,history,newBoard,perPage,remove} from './training-model.js'

const modes={practice:'接线练习',demo:'逐步演示',exam:'接线考试'}
const palette=['蓝色','红色','橙色','绿色','紫色','黑色']
const btn=(key,txt,ic='',cls='',disabled=false,title=txt)=>`<button type="button" data-lab="${key}" class="${cls}" title="${esc(title)}" aria-label="${esc(title)}" ${disabled?'disabled':''}>${ic?icon(ic,16):''}${esc(txt)}</button>`
const time=ms=>[Math.floor(ms/60000),Math.floor(ms/1000)%60].map(n=>String(n).padStart(2,'0')).join(':')
const hue=color=>colors[color]==='#f9fcff'?'#8593a2':Object.hasOwn(colors,color)?colors[color]:'#2569b7'
const num=i=>String(i+1).padStart(2,'0')

// 实训期间只读工程，练习和考试使用各自的接线板。
export async function openTraining(p,analysis,preferCurrent=false){
  if(document.querySelector('#training-lab'))return
  const lab=document.createElement('dialog')
  lab.id='training-lab'
  lab.setAttribute('aria-label','无觅智柜电气实训')
  lab.innerHTML='<div class="lab-loading">正在准备实训端子和参考接线…</div>'
  document.body.append(lab)
  lab.showModal()
  const $=selector=>lab.querySelector(selector)
  const sources={dual:'双轴伺服柜',servo:'单轴伺服柜',current:'当前工程'}
  const projects=new Map([['current',{p,analysis,...course(p)}]])
  const practices=new Map(),submissions=new Map()
  let origin,lesson=0,data,reference,pins,board,mode='practice',exam=null,report=null
  let current=0,selected=-1,start='',editing='',color=palette[0],tab='targets',checked=false
  let rate=1,frame,playing=false,fraction=1,prevTime=0,timer,notice='',bad=false,loading=false
  const inExam=()=>mode==='exam'&&exam&&!report
  const canEdit=()=>mode==='practice'||inExam()
  const page=()=>Math.floor(current/perPage)
  const name=id=>pins.get(id).name
  const describe=w=>`${esc(name(w.from))} <span class="lab-join">—</span> ${esc(name(w.to))}`
  const warnOnLeave=e=>{
    if(inExam()||submissions.size||[...practices.values()].some(b=>b.lines.length)){e.preventDefault();e.returnValue=''}
  }
  const resize=new ResizeObserver(()=>{if($('.lab-surface'))draw()})
  window.addEventListener('beforeunload',warnOnLeave)
  lab.onclose=()=>{
    pause()
    clearInterval(timer)
    resize.disconnect()
    window.removeEventListener('beforeunload',warnOnLeave)
    lab.remove()
  }
  const resetPick=()=>{selected=-1;start='';editing='';notice='';bad=false}
  function feedback(msg,error=false){
    notice=msg;bad=error
    const node=$('.lab-status')
    if(node){node.textContent=notice;node.classList.toggle('bad',bad)}
  }
  function changeMode(next){
    if(inExam())return
    pause()
    clearInterval(timer)
    resetPick()
    mode=next
    exam=null;report=null
    if(mode==='exam'||mode==='demo')current=0
    if(mode==='demo')fraction=0
    const key=origin+'/'+lesson
    if(!practices.has(key))practices.set(key,newBoard())
    board=mode==='practice'?practices.get(key):newBoard()
    if(mode==='exam'&&submissions.has(key)){
      const previous=submissions.get(key)
      report=previous.report;exam=previous.exam;board=previous.board
    }
    checked=false;tab='targets'
    render(true)
  }
  async function load(key,index=0){
    if(loading||inExam())return
    loading=true;pause()
    try{
      if(!projects.has(key)){
        const sample=await api('new',{sample:key})
        projects.set(key,{...sample,...course(sample.p)})
      }
      if(!lab.open)return
      const item=projects.get(key)
      if(!item.sets[index])throw Error('该工程还没有可供练习的有效接线。请先在工作台中完成接线，或选择内置样柜。')
      origin=key;data=item;pins=data.pins;lesson=index
      reference=data.sets[lesson].lines
      current=0
      changeMode('practice')
    }catch(e){
      if(!lab.open)return
      if(data){render();feedback(e.message,true)}
      else if(key!=='current'&&projects.get('current').sets.length){
        loading=false;await load('current');feedback('样柜载入失败，已使用当前工程。'+e.message,true)
      }else lab.innerHTML=`<div class="lab-loading">${esc(e.message)}${btn('exit','返回工作台','ChevronLeft')}</div>`
    }finally{loading=false}
  }
  function ask(title,message,yes,accept){
    const box=document.createElement('dialog')
    box.className='lab-confirm'
    box.innerHTML=`<h3>${esc(title)}</h3><p>${esc(message)}</p><div>${btn('cancel','取消') }${btn('accept',yes,'','lab-primary')}</div>`
    lab.append(box)
    box.oncancel=e=>e.stopPropagation()
    box.onclose=e=>{e.stopPropagation();box.remove()}
    box.onclick=e=>{
      e.stopPropagation()
      const action=e.target.closest('button')?.dataset.lab
      if(action){box.close();if(action==='accept')accept()}
    }
    box.showModal()
  }
  function exit(){
    if(inExam())return ask('放弃本次考试？','本次答卷不会评分，练习记录仍保留在实训窗口。','放弃考试',()=>{exam=null;changeMode('practice')})
    if([...practices.values()].some(b=>b.lines.length)||submissions.size){
      return ask('退出电气实训？','本次练习和成绩将在退出时清除，设计工程保持原样。','退出实训',()=>lab.close())
    }
    lab.close()
  }
  function pick(id){
    if(!canEdit()||!pins.has(id))return
    if(!start){
      resetPick();start=id;render()
      return
    }
    if(start===id){
      if(editing){feedback('请选另一个端子，或取消改接。',true);return}
      resetPick();render();return
    }
    const at=editing?selected:-1
    const err=connect(board,pins,editing==='from'?id:start,editing==='from'?start:id,at<0?color:board.lines[at].color,at)
    if(err){feedback(err,true);return}
    resetPick()
    selected=at<0?board.lines.length-1:at
    const w=board.lines[selected]
    notice=(at<0?'已连接  ':'已改接  ')+name(w.from)+' — '+name(w.to)
    render()
  }
  function focusWire(i){
    pause();resetPick();selected=i;tab='mine'
    const w=board.lines[i]
    color=w.color
    const index=reference.findIndex(v=>v.from===w.from||v.to===w.from)
    if(index>=0)current=index
    render(true)
  }
  function chooseTarget(i){
    resetPick();current=i;tab='targets'
    if(mode==='demo'){pause();fraction=1}
    render(true)
  }
  function openPins(){
    const box=document.createElement('dialog')
    box.className='lab-confirm lab-finder'
    const entries=Array.from(pins)
    box.innerHTML=`<h3>选择${start?'另一端':'起点'} · 全柜 ${pins.size} 个端子</h3>
      <input autofocus aria-label="搜索全柜端子" placeholder="搜索位号、端子号、功能或型号">
      <section></section><div>${btn('cancel','关闭')}</div>`
    lab.append(box)
    const input=box.querySelector('input'),list=box.querySelector('section')
    input.oninput=()=>{
      const q=input.value.toLowerCase().trim()
      list.innerHTML=entries.map(([id,{d,t,name}],i)=>[name,t.role,d.model,d.circuit].join(' ').toLowerCase().includes(q)?
        `<button data-index="${i}" type="button"><b>${esc(name)}</b><small>${esc(t.role||d.circuit||d.model)}</small></button>`:'').join('')||'<p>没有找到匹配的端子</p>'
      list.scrollTop=0
    }
    input.oninput()
    box.onclose=e=>{e.stopPropagation();box.remove()}
    box.oncancel=e=>e.stopPropagation()
    box.onclick=e=>{
      e.stopPropagation()
      const b=e.target.closest('button')
      if(!b)return
      box.close()
      if(b.dataset.index!=null)pick(entries[Number(b.dataset.index)][0])
    }
    box.showModal()
  }
  function submit(){
    if(!inExam())return
    ask('交卷并评分？',`已连接 ${board.lines.length} 根，目标 ${reference.length} 根。交卷后可逐条查看漏接和错接。`,'确认交卷',()=>{
      clearInterval(timer)
      report={...check(reference,board.lines),elapsed:Date.now()-exam.started}
      submissions.set(origin+'/'+lesson,{exam,board,report})
      resetPick();current=0;tab='targets'
      render(true)
    })
  }
  function begin(){
    if(inExam())return
    resetPick();current=0;tab='targets'
    exam={started:Date.now()};report=null;board=newBoard()
    clearInterval(timer)
    timer=setInterval(()=>{const el=$('.lab-clock');if(el)el.textContent=time(Date.now()-exam.started)},500)
    render(true)
  }
  function pause(){
    playing=false
    cancelAnimationFrame(frame)
  }
  function animate(now){
    if(!playing||mode!=='demo'||!lab.open)return
    fraction+=Math.min(now-prevTime,120)*rate/2400
    prevTime=now
    if(fraction>=1){
      if(current===reference.length-1){fraction=1;pause();render(true);return}
      current++;fraction=0;render(true)
    }else applyProgress()
    frame=requestAnimationFrame(animate)
  }
  function play(){
    if(playing){pause();render();return}
    if(fraction>=1){
      if(current===reference.length-1)current=0
      fraction=0
    }
    playing=true;prevTime=performance.now()
    render(true);frame=requestAnimationFrame(animate)
  }
  function applyProgress(){
    const path=$('.lab-drawing')
    if(path)path.style.strokeDashoffset=String(1-Math.min(1,fraction*1.28))
    const badge=$('.lab-route.is-current .lab-wire-tag')
    if(badge&&mode==='demo')badge.style.opacity=fraction>=.5?'1':'0'
    const meter=$('.lab-meter i')
    if(meter&&mode==='demo')meter.style.width=(100*(current+Math.min(1,fraction))/reference.length)+'%'
  }

  // 弹窗中的端子全部来自工程快照。图上交叉不导通，跨页时用全柜端子表选择。
  function pinButton(id){
    const {d,t,name}=pins.get(id),src=source(d)
    const focus=mode==='demo'||(mode==='practice'&&!start&&selected<0&&tab==='targets')?reference[current]:board.lines[selected]
    const active=focus&&(focus.from===id||focus.to===id)
    const on=mode==='demo'?reference.slice(0,current+1):board.lines
    const used=on.some(w=>w.from===id||w.to===id)
    const desc=t.role||d.circuit||d.model||d.kind
    const picture=src?`<img alt="" src="${esc(src)}">`:icon('CircuitBoard',26)
    return `<button data-terminal="${esc(id)}" title="${esc(name+' · '+desc)}" aria-label="${esc(name)}" type="button"
       class="lab-pin ${active?'is-focus':''} ${start===id?'is-picked':''} ${used?'is-wired':''}"
       ${!canEdit()?'aria-disabled="true"':''}>
       <span class="lab-pin-img">${picture}</span><span class="lab-part"><b>${esc(d.tag)}</b><small>${esc(desc)}</small></span>
       <span class="lab-contact">${esc(t.no)}${name!==d.tag+':'+t.no?`<small>${esc(t.layer)}层${esc(t.side)}</small>`:''}</span>
       <i></i></button>`
  }
  function draw(){
    const canvas=$('.lab-surface')
    if(!canvas)return
    const svg=$('.lab-tracks'),box=canvas.getBoundingClientRect()
    const pts=new Map([...canvas.querySelectorAll('[data-terminal]')].map(el=>{
      const r=el.querySelector('i').getBoundingClientRect()
      return [el.dataset.terminal,{x:r.left+r.width/2-box.left,y:r.top+r.height/2-box.top}]
    }))
    const demo=mode==='demo'
    const wires=demo?reference.slice(page()*perPage,current+1):board.lines
    const marks=report||(checked?check(reference,wires):null)
    const parts=[]
    let raised=''
    wires.forEach((w,i)=>{
      const a=pts.get(w.from),b=pts.get(w.to)
      if(!a||!b)return
      const active=demo?i===current%perPage:i===selected
      const same=Math.abs(b.x-a.x)<5
      const slot=(i%6-2.5)
      const bend=same?(a.x<box.width/2?1:-1)*(80+slot*10):0
      const mid=(a.x+b.x)/2+slot*14
      const d=`M ${a.x} ${a.y} C ${same?a.x+bend:mid} ${a.y}, ${same?b.x+bend:mid} ${b.y}, ${b.x} ${b.y}`
      const error=marks&&marks.results[i]<0
      const ink=error?'#cb3f46':marks?'#00836e':hue(w.color)
      const title=demo?w.no:`导线 ${num(i)}`
      const glow=active?'#9bc8ff':'#f9fcff'
      const tx=same?a.x+.75*bend:(a.x+b.x)/2+.75*slot*14,ty=(a.y+b.y)/2
      const path=`<g ${demo?'':`data-cable="${i}"`} class="lab-route ${active?'is-current':''}">
        <title>${esc(title+'  '+name(w.from)+' — '+name(w.to))}</title>
        ${demo&&active&&fraction<1?'':`<path d="${d}" stroke="${glow}" stroke-width="${active?10:7}"/>`}
        <path d="${d}" stroke="${ink}" stroke-width="${active?4.8:3.5}" ${demo&&active?'class="lab-drawing" pathLength="1" stroke-dasharray="1 1"':''} />
        ${active?`<g class="lab-wire-tag" transform="translate(${tx} ${ty})">
          <rect x="-36" y="-12" width="72" height="24" rx="5" fill="#203646" stroke="white" stroke-width="1.5"/>
          <text y="4.5" text-anchor="middle" fill="white">${esc(String(title).slice(0,8))}</text>
        </g>`:''}
        ${demo?'':`<path d="${d}" stroke="transparent" stroke-width="17" class="lab-hit" />`}
      </g>`
      if(active)raised=path
      else parts.push(path)
    })
    svg.innerHTML=parts.join('')+raised+(start?`<path class="lab-rubber" stroke="${hue(color)}" stroke-width="2.5" stroke-dasharray="6 5"/>`:'')
    canvas.onpointermove=start?e=>{
      const pt=pts.get(start),r=canvas.getBoundingClientRect()
      if(pt)svg.querySelector('.lab-rubber')?.setAttribute('d',`M ${pt.x} ${pt.y} L ${e.clientX-r.left} ${e.clientY-r.top}`)
    }:null
    canvas.onpointerleave=()=>svg.querySelector('.lab-rubber')?.removeAttribute('d')
    applyProgress()
  }

  function top(){
    const locked=inExam()
    const items=Object.entries(modes).map(([id,label],i)=>btn(id,label,['Cable','BookOpen','ListChecks'][i],mode===id?'chosen':'',locked&&id!=='exam')).join('')
    const projectsList=Object.entries(sources).map(([id,title])=>`<option value="${id}" ${id===origin?'selected':''} ${id==='current'&&!projects.get('current').sets.length?'disabled':''}>${title}</option>`).join('')
    return `<div class="lab-head">
      <div class="lab-logo"><img src="mark.svg" alt="">无觅智柜 <span>V0.3.0 · 电气实训版</span></div>
      <div class="lab-modes">${items}</div>
      ${btn('exit',locked?'放弃考试':preferCurrent?'返回接线图':'返回工作台',locked?'X':'ChevronLeft','lab-exit')}
    </div>
    <div class="lab-tools">
      <label>样柜 <select aria-label="样柜" data-source ${locked?'disabled':''}>${projectsList}</select></label>
      <label>任务 <select aria-label="练习任务" data-lesson ${locked?'disabled':''}>${data.sets.map(({name,lines},i)=>`<option value="${i}" ${lesson===i?'selected':''}>${esc(name)} · ${lines.length} 根</option>`).join('')}</select></label>
      <div class="lab-space"></div>
      ${canEdit()?btn('pins','全柜端子','Search')+btn('undo','','Undo2','',!board.undo.length,'撤销')+btn('redo','','Redo2','',!board.redo.length,'重做')+btn('clear','清空','RotateCcw','',!board.lines.length):
        mode==='demo'?`<label>速度 <select aria-label="演示速度" data-speed>${[0.5,1,1.5,2].map(n=>`<option ${n===rate?'selected':''} value="${n}">${n} ×</option>`).join('')}</select></label>`:''}
      ${mode!=='exam'?btn('front','对照整柜图','PanelTop'):''}
    </div>`
  }
  function consoleBar(){
    const w=board.lines[selected]
    if(mode==='demo'){
      const task=reference[current]
      return `<div class="lab-bar lab-demo">
        ${btn('prev','上一步','ChevronLeft','',!current)}
        ${btn('play',playing?'暂停':fraction>=1&&current===reference.length-1?'重新播放':fraction>0&&fraction<1?'继续播放':'播放演示','','lab-primary')}
        ${btn('next','下一步','ChevronRight','',current===reference.length-1)}
        <strong>${esc(task.no)}　${describe(task)}</strong><span>${esc(task.color)}</span>
        <div class="lab-space"></div><span>${current+1} / ${reference.length}</span></div>`
    }
    if(!canEdit())return `<div class="lab-bar">${icon('ListChecks')}${report?'选择右侧任务核对标准端点，选择我的接线查看错接。':'按参考工程中的端子配对评分，线色和点选顺序不计分。'}</div>`
    if(editing||start)return `<div class="lab-bar lab-connect">${icon('Cable')}<b>${editing?'保留':'起点'}　${esc(name(start))}</b><span>${editing?'点击新的'+(editing==='from'?'起点':'终点'):'请选择另一端，也可从全柜端子中查找'}</span><div class="lab-space"></div>${btn('cancel','取消','X')}</div>`
    const paint=`<div class="lab-palette">${palette.map(c=>`<button type="button" aria-pressed="${color===c}" aria-label="${c}" data-lab="color:${c}" style="--swatch:${hue(c)}" title="${c}"></button>`).join('')}</div>`
    if(w)return `<div class="lab-bar"><b class="lab-pair">${describe(w)}</b>${paint}<div class="lab-space"></div>
      ${btn('from','改起点','Replace') }${btn('to','改终点','Replace') }${btn('delete','删线','Trash2','lab-danger') }${btn('cancel','','X','','','取消选中')}</div>`
    return `<div class="lab-bar"><b>线色</b>${paint}<span>依次点击两个端子接线，点击导线可修改或删除。</span></div>`
  }
  function workArea(){
    const extra=[start,board.lines[selected]?.from,board.lines[selected]?.to]
    const sides=arrange(pins,reference.slice(page()*perPage,page()*perPage+perPage),extra,!!inExam())
    const count=Math.ceil(reference.length/perPage)
    const rails=sides.map((side,i)=>`<div class="lab-bank bank-${i}">${side.map(pinButton).join('')}</div>`).join('')
    return `<div class="lab-work">
      <div class="lab-title">${icon('CircuitBoard',19)}<b>端子展开图</b><span title="${esc(data.p.title)}">${esc(data.p.title)}</span>
        <div class="lab-space"></div>
        ${count>1?btn('backpage','','ChevronLeft','',!page(),'上一组')+`<b>第 ${page()+1} / ${count} 组</b>`+btn('nextpage','','ChevronRight','',page()+1>=count,'下一组'):'<small>交叉导线互不相连</small>'}
      </div>
      <div class="lab-scroll">
        <div class="lab-surface">
          ${rails}<svg class="lab-tracks" aria-label="接线区域" role="img"></svg>
        </div>
      </div>
      ${consoleBar()}
    </div>`
  }

  function sidePanel(){
    const lines=board.lines,total=reference.length,demo=mode==='demo'
    const marks=report||(checked?check(reference,lines):null)
    const hasExam=inExam(),first=mode==='exam'&&!exam
    if(first)return `<div class="lab-side lab-intro">
      ${icon('ListChecks',36)}<h2>接线考试</h2>
      <strong>${esc(data.sets[lesson].name)} · ${total} 根</strong>
      <p>从空白接线板开始，按右侧的线号和信号完成配对。考试期间隐藏参考答案，交卷后逐条核对。</p>
      <p>正确配对数 ÷（目标线数 ＋ 错接数）× 100，四舍五入。满分需全部接对且没有多余线。用时仅作记录。</p>
      <p>建议先看逐步演示。考试与练习分开记录，随时可以返回练习。</p>
      <div class="lab-space"></div>${btn('begin','开始考试','ListChecks','lab-primary')}
    </div>`
    const progress=demo?current+fraction:marks?marks.correct:lines.length
    const status=demo?`第 ${current+1} 步`:marks?.exact?'全部正确':marks?'正确配对':'已接导线'
    const heading=report?`<div class="lab-score"><strong>${marks.score}<small> 分</small></strong><span>用时 ${time(report.elapsed)}</span></div>`:
      `<div class="lab-progress"><b>${status}</b>${hasExam?`<span class="lab-clock">${time(Date.now()-exam.started)}</span>`:''}<span><strong>${demo?current+1:progress}</strong> / ${total}</span></div>`
    const task=reference[current]
    const caption=marks?`<div class="lab-counts"><b>正确 ${marks.correct}</b><span>漏接 ${marks.missing}</span><span>错接 ${marks.extra}</span></div>`:
      demo?`<p>${esc(task.signal||'端子连接')} · ${esc(task.color||'未指定线色')}</p>`:
      hasExam?'<p>根据线号和信号接线，交卷后显示答案。</p>':
      '<p>按线表连接端子，起点与终点可互换。</p>'
    const tabs=demo?'<div class="lab-tabs"><b>标准接线顺序</b></div>':`<div class="lab-tabs">
      ${btn('targets',hasExam?'考试任务':'任务线表','',tab==='targets'?'active':'')}
      ${btn('mine','我的接线 · '+lines.length,'',tab==='mine'?'active':'')}</div>`
    const mine=tab==='mine',list=mine?lines:reference
    const rows=list.map((w,i)=>{
      const found=marks&&(mine?marks.results[i]:marks.matched[i])
      const active=mine?selected===i:current===i
      const tag=marks?(found>=0?'正确':mine?'错接':'漏接'):demo&&i<current?'已演示':''
      const match=mine&&found>=0&&marks?reference[found]:null
      const label=mine?'导线 '+num(i)+(match?' · '+match.no:''):w.no+'　'+(w.signal||'未命名信号')
      return `<button type="button" class="lab-item ${active?'active':''}" data-${mine?'attempt':'target'}="${i}">
        <span class="lab-line-label"><i style="background:${hue(w.color)}"></i><b>${esc(label)}</b>
        ${tag?`<em class="${found<0?'err':''}">${tag}</em>`:''}</span>
        ${mine||!hasExam?`<span class="lab-ends">${describe(w)}</span>`:''}
        </button>`
    }).join('')
    const action=demo?btn('practice','自己接线','Cable','lab-primary'):
      hasExam?btn('submit','交卷评分','FileCheck2','lab-primary'):
      report?btn('begin','重新考试','RotateCcw')+btn('review','复盘答卷','BookOpen','lab-primary'):
      btn('check',checked?'重新校线':'自动校线','CheckCheck','lab-primary')
    return `<div class="lab-side"><div class="lab-stats">${heading}
      <div class="lab-meter"><i style="width:${Math.min(100,100*progress/total)}%"></i></div>${caption}</div>
      ${tabs}<div class="lab-items">${rows||'<p>还没有接线。点击两个端子，完成第一根线。</p>'}</div>
      <div class="lab-submit">${action}</div>
    </div>`
  }
  function render(scroll=false){
    if(!lab.open)return
    const oldList=$('.lab-items')?.scrollTop||0,oldCanvas=$('.lab-scroll')?.scrollTop||0
    const focus=document.activeElement
    const token=focus?.dataset?.terminal||focus?.dataset?.lab
    const tip=notice||(data.omitted?'已略过 '+data.omitted+' 条重复或无效的参考线。':
      mode==='demo'?'选择线表中的任意一步，或播放连续演示。':inExam()?'考试中 · 交卷前可撤销或改接。':
      origin==='current'?'当前工程作参考，仅核对端子配对。':'仅作模拟练习，接线结果不写入工程。')
    resize.disconnect()
    lab.innerHTML=`${top()}<div class="lab-main">${workArea()}${sidePanel()}</div>
      <div class="lab-foot">${icon('Info',14)}<span class="lab-status ${bad?'bad':''}" role="status">${esc(tip)}</span><div class="lab-space"></div><span>仅对照参考线表 · 不作为施工或送电依据</span></div>`
    const list=$('.lab-items')
    if(list){
      list.scrollTop=oldList
      const active=list.querySelector('.active')
      if(active&&(scroll||tab==='mine'))active.scrollIntoView({block:'nearest'})
    }
    $('.lab-scroll').scrollTop=scroll?0:oldCanvas
    if(token)Array.from(lab.querySelectorAll('button')).find(b=>b.dataset.terminal===token||b.dataset.lab===token)?.focus({preventScroll:true})
    draw()
    resize.observe($('.lab-surface'))
  }
  function action(cmd){
    if(!cmd||loading)return
    if(cmd==='exit')return exit()
    if(Object.hasOwn(modes,cmd)){
      if(mode!==cmd&&!inExam())changeMode(cmd)
      return
    }
    if(cmd==='front'&&mode!=='exam'){
      pause();render()
      return import('./front.js').then(m=>m.openFront(data.p,data.analysis,null,null,null,reference[current].id))
    }
    if(cmd==='backpage'||cmd==='nextpage'){
      const n=page()+(cmd==='backpage'?-1:1)
      if(n<0||n*perPage>=reference.length)return
      current=n*perPage
      if(!start)resetPick()
      if(mode==='demo'){pause();fraction=1}
      tab='targets';render(true);return
    }
    if(mode==='demo'){
      if(cmd==='play')play()
      if(cmd==='next'&&current+1<reference.length)chooseTarget(current+1)
      if(cmd==='prev'&&current>0)chooseTarget(current-1)
      return
    }
    if(cmd==='begin'&&mode==='exam')return begin()
    if(cmd==='submit')return submit()
    if(cmd==='review'&&report){
      const copy=board.lines
      const restore=()=>{
        changeMode('practice')
        board.undo.push(board.lines);board.lines=copy.slice();board.redo=[]
        checked=true;notice='已将答卷复制到练习中。修改错接后可继续校线，成绩不会改变。'
        render(true)
      }
      if(practices.get(origin+'/'+lesson).lines.length)return ask('使用答卷复盘？','答卷会替换当前练习的接线，可以撤销这一步。','复盘',restore)
      return restore()
    }
    if(cmd==='mine'||cmd==='targets'){tab=cmd;render(true);return}
    if(!canEdit())return
    if(cmd==='pins')return openPins()
    if(cmd==='clear')return ask('清空接线板？','只清除这项任务中的接线，可以撤销。','清空',()=>{clear(board);resetPick();render()})
    if(cmd==='undo'||cmd==='redo'){history(board,cmd);resetPick()}
    if(cmd==='cancel')resetPick()
    if(cmd==='delete'&&selected>=0){remove(board,selected);resetPick();notice='已删除导线，可撤销。'}
    if((cmd==='from'||cmd==='to')&&selected>=0){
      editing=cmd;start=board.lines[selected][cmd==='from'?'to':'from'];notice='';bad=false
    }
    if(cmd.startsWith('color:')){
      color=cmd.slice(6)
      const w=board.lines[selected]
      if(w&&w.color!==color)connect(board,pins,w.from,w.to,color,selected)
    }
    if(cmd==='check'&&mode==='practice'){
      resetPick();checked=true
      const result=check(reference,board.lines)
      tab=result.extra?'mine':'targets'
      notice=result.exact?'全部接线与参考线表一致。':`漏接 ${result.missing} 根，错接 ${result.extra} 根。修改后会自动更新。`
      if(result.extra)selected=result.results.findIndex(n=>n<0)
      else if(result.missing)current=result.matched.indexOf(-1)
      render(true);return
    }
    render()
  }
  lab.onchange=e=>{
    if(e.target.matches('[data-speed]'))rate=Number(e.target.value)
    if(e.target.matches('[data-source]'))load(e.target.value)
    if(e.target.matches('[data-lesson]'))load(origin,Number(e.target.value))
  }
  lab.onclick=e=>{
    if(loading||e.target.closest('.lab-confirm'))return
    const el=e.target.closest('button,[data-cable]')
    if(!el)return
    const {terminal,target,attempt,cable,lab:cmd}=el.dataset
    if(terminal!=null)return pick(terminal)
    if(target!=null)return chooseTarget(Number(target))
    if(attempt!=null||cable!=null)return focusWire(Number(attempt??cable))
    action(cmd)
  }
  lab.onkeydown=e=>{
    e.stopPropagation()
    if(e.target.closest('.lab-confirm,input,select'))return
    if((e.ctrlKey||e.metaKey)&&['z','y'].includes(e.key.toLowerCase())){
      e.preventDefault();action(e.key.toLowerCase()==='y'||e.shiftKey?'redo':'undo')
    }
    if(e.key==='Delete'&&selected>=0){e.preventDefault();action('delete')}
  }
  lab.oncancel=e=>{
    e.preventDefault()
    if(start||selected>=0){resetPick();render()}
    else exit()
  }
  await load(preferCurrent&&projects.get('current').sets.length?'current':'dual')
}
