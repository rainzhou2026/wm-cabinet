import {openFront} from './front.js'
import {switchgearRequest} from './switchgear-request.js'
import {api,esc,icon} from './ui.js'
import {openRecord} from './catalog.js'
import {brandParts,source,surfaceImage,enrichModels} from './appearance.js'
import {cabinet,frontEntries,paintWires} from './front-render.js'

const examples=[
  ['启停与指示','单相 220 V，6 路输入、4 路输出，每路输出 80 mA，启停按钮，2 盏指示灯','xb5avb3'],
  ['干接点扩展','24 V 直流，Opta，16 路输入、8 路干接点输出','opta-dig'],
  ['传感器采集','24 V，4 路 PNP 传感器，3 路输出，1 个启动按钮，1 盏绿灯','s7-1200'],
  ['直流配电','单相 220 V 进线转 24 V，直流分配 6 路，每路输出 100 mA','vcmp-ndr'],
  ['双轴伺服柜','单相 220 V 双轴伺服，X 轴 400 W，Y 轴 200 W，西门子 1215C，汇川 SV660P，脉冲加方向，启停复位和分轴状态指示','oem-sv660ps1r6i'],
  ['单轴伺服柜','单相 220 V，单轴 400 W 伺服，西门子 1212C，汇川 SV660PS2R8I，脉冲加方向，启停复位，运行和故障灯','oem-01050202'],
  ['单轴音圈电机','单轴音圈电机振动台，单相 230 V 输入，24 V 控制，ABZ 光栅反馈，启停按钮和三色指示。','vcma-escon'],
  ['Opta 数字量回读','Opta Lite + D1608S 数字量回读，外部 24 V 直流供电，4 路机械触点和 8 路固态输出。','opta-03']
]

function schemes(){
  return `<div class="cfg-examples"><h3>从需求示例开始</h3><small>点击填入左侧，按实际点数、负载和安装尺寸修改。</small>
    ${examples.map(([label,text,key],i)=>{
      const part=brandParts.find(d=>d.catalogId===key),image=part&&source(part)
      return `<button type="button" class="projectrow" data-select="${i}" aria-label="${esc(label)}">
        ${image?`<img alt="" src="${esc(image)}">`:icon('CircuitBoard',24)}
        <div><strong>${esc(label)}</strong><small>${esc(text)}</small></div>
        <span class="space"></span>${icon('ArrowRight')}</button>`
    }).join('')}</div>`
}

function materials({rows,summary:s},gaps){
  const visible=gaps?rows.filter(r=>r.shortage):rows
  return `<div class="cfg-key row wrap"><span>物料 ${esc(s.required)} 项　待核 ${esc(s.pending)} 项　待匹配 ${esc(s.unmatched)} 项　备用 ${esc(s.spare)} 项</span>
    <label class="check"><input type="checkbox" data-gaps ${gaps?'checked':''}> 只看缺口（含待核）</label></div>
    ${visible.length?`<table><thead><tr><th>订货号 / 完整型号</th><th>名称 / 位号</th><th>需求</th><th>已有</th>
    <th>抵扣</th><th>缺口</th><th>单位</th><th>状态</th></tr></thead>
    <tbody>${visible.map(r=>`<tr>
      <td><b>${esc(r.order||r.model||'待核')}</b><small>${esc([r.brand,r.order&&r.model!==r.order?r.model:!r.order&&r.size].filter(Boolean).join(' · '))}</small></td>
      <td>${esc(r.name)}<small>${esc(r.tags)}</small><small>${esc(r.note)}</small></td>
      <td>${esc(r.demand)}</td><td>${esc(r.stock)}</td><td>${esc(r.used)}</td>
      <td class="${r.shortage?'proc-gap':''}">${esc(r.shortage)}</td><td>${esc(r.unit)}</td>
      <td><span class="badge ${r.status.includes('待')?'amber':''}">${esc(r.status)}</span></td>
    </tr>`).join('')}</tbody></table>`:'<div class="empty">没有待补购的物料</div>'}`
}

function https(value){
  try{
    const url=new URL(value)
    if(url.protocol==='https:'&&!url.username&&!url.password)return url.href
  }catch{}
  return ''
}

function record(result){
  const {model,brand,title,status,source,evidence,fit,reason}=result
  const url=https(result.url),verified=status==='verified'&&result.verified===true&&!!url
  const facts={}
  for(const k of ['output_v','current_a','power_w','di','do','ai']){
    if(Number.isFinite(result.facts?.[k]))facts[k]=result.facts[k]
  }
  return {model,brand,title,status,source,evidence,fit,reason,url,verified,facts}
}

function manualLine(item,lookup,enabled,showBasis=false){
  const url=https(lookup?.url)||https(item.doc)
  const state=item.reused?'已复用原厂核对结果':item.localKey?'原厂档案已入库':lookup?.verified?'原厂列有此型号':lookup?.status==='unavailable'?'原厂暂不可用':
    lookup?'型号未核实':item.online&&enabled?'查询原厂中…':url?'本地资料':'待补资料'
  return `<div class="row wrap">
    <span class="badge ${lookup&&!lookup.verified?'amber':!lookup?'cfg-muted':''}">${state}</span>
    ${url?`<a href="${esc(url)}" target="_blank" rel="noopener noreferrer">${esc(lookup?.source||'查阅资料')}${icon('ArrowUpRight',13)}</a>`:''}
    ${item.doc&&lookup?.url&&https(item.doc)&&https(item.doc)!==https(lookup.url)?`<a href="${esc(https(item.doc))}" target="_blank" rel="noopener noreferrer">接线依据${icon('ArrowUpRight',13)}</a>`:''}
    ${enabled&&lookup?.status==='unavailable'?'<button type="button" class="link" data-retry>重试</button>':''}
    </div>${showBasis&&item.basis?`<small>${esc(item.basis)}</small>`:''}
    ${lookup?.evidence?`<small>${esc(lookup.evidence)}</small>`:''}
    ${lookup?.fit||lookup?.reason?`<div class="cfg-fit"><b>${esc(lookup.fit)}</b> ${esc(lookup.reason)}</div>`:''}`
}

function hardware({manuals=[],verdicts=[]},cache,enabled){
  const selected=new Set(verdicts.map(v=>v.code))
  const planned=manuals.filter(m=>!selected.has(m.code))
  function row(v){
    const m=manuals.find(m=>m.code===v.code)||v
    const tone=v.status==='选用'?'':v.status==='不适用'?'red':v.status==='待匹配'?'amber':'cfg-muted'
    return `<div class="cfg-item">
      <div>${m.localKey?`<button type="button" class="oem-thumb" data-oem="${esc(m.localKey)}" aria-label="查看 ${esc(v.code)} 原厂档案"><img src="${esc(source(brandParts.find(d=>d.catalogId===m.localKey)||{}))}" alt="">查看端子</button>`:''}<b>${esc(v.code)}</b>${v.qty!=null?' × '+esc(v.qty):''}<small>${esc([v.brand,v.name].filter(Boolean).join(' · '))}</small></div>
      <div>${v.status?`<span class="badge ${tone}">${esc(v.status)}</span>`:''}<small>${esc(v.reason||v.basis)}</small></div>
      <div data-code="${esc(v.code)}">${manualLine(m,cache.get(v.code),enabled,v!==m)}</div>
    </div>`
  }
  return `${verdicts.length?`<h4 class="cfg-key">已有硬件 · ${verdicts.length} 项</h4>${verdicts.map(row).join('')}`:''}
    ${planned.length?`<h4 class="cfg-key">方案预选 · ${planned.length} 项</h4>${planned.map(row).join('')}`:''}
    ${!planned.length&&!verdicts.length?'<div class="empty">没有可查的订货号。请补充完整型号。</div>':''}`
}

async function preview(canvas,{p,analysis}){
  const images=new Map(),view=analysis.overview
  await Promise.all(p.devices.filter(d=>view||d.face==='panel').map(async d=>{
    images.set(d.id,await surfaceImage(d))
    if(view&&d.face==='door'&&d.kind!=='duct')images.set(d.id+'-face',await surfaceImage(d,true))
  }))
  if(!canvas.isConnected)return
  const {w,h}=view||p.panel,scale=2250/Math.max(w,h)
  canvas.width=(w+12)*scale
  canvas.height=(h+12)*scale
  const ctx=canvas.getContext('2d')
  ctx.scale(scale,scale)
  ctx.translate(6,6)
  cabinet(ctx,p,images,view)
  paintWires(ctx,frontEntries(p,analysis).filter(t=>t.path),'',false)
}

// 铭牌图片和原文只用于本次核对。手工确认后才写入库存，触发配置和原厂查询。
function setupLabels(form,refresh){
  const {files,stock}=form.elements,zone=form.querySelector('.cfg-drop'),list=form.querySelector('.cfg-labels')
  const abort=new AbortController()
  async function read(file,card){
    const body=card.querySelector('[data-read]')
    try{
      if(!file.size||file.size>32*1024*1024)throw Error('照片为空或超过 32 MB')
      const res=await fetch('/api/read-label',{method:'POST',headers:{'X-Workbench':'local'},body:file,signal:abort.signal})
      const data=await res.json()
      if(!res.ok)throw Error(data.error||'读取照片失败')
      const choices=data.candidates?.length?data.candidates:[{code:'',name:'未匹配到型号，请按原文填写'}]
      body.innerHTML=`<label><small>${esc(data.engine)} · 识别原文</small>
        <textarea readonly rows="3" spellcheck="false">${esc(data.text)}</textarea></label>
        <small>校对型号和数量后加入库存</small>
        ${choices.map(c=>`<div class="cfg-candidate"><small>${esc([c.brand,c.name,c.exact?'目录匹配':''].filter(Boolean).join(' · '))}</small>
          <div class="row"><input aria-label="校正型号" placeholder="校正完整型号" maxlength="120" value="${esc(c.code)}" spellcheck="false">
          <input type="number" aria-label="数量" min="1" max="1000000" value="1">
          <button type="button" class="outline" data-add>确认加入</button></div></div>`).join('')}
        <small role="alert"></small>`
      body.onclick=e=>{
        const add=e.target.closest('[data-add]')
        if(!add)return
        const [model,count]=add.parentNode.querySelectorAll('input'),code=model.value.trim()
        const warn=body.querySelector('[role=alert]')
        if(!code||!count.value||!count.checkValidity()){
          warn.textContent='请核对完整型号和正整数数量'
          return
        }
        const next=[stock.value.trimEnd(),code+' '+count.valueAsNumber].filter(Boolean).join('\n')
        if(next.length>stock.maxLength){warn.textContent='库存已超过字数上限';return}
        stock.value=next
        stock.scrollTop=stock.scrollHeight
        warn.textContent=''
        add.textContent='已加入'
        model.disabled=count.disabled=add.disabled=true
        refresh()
      }
    }catch(err){
      if(!abort.signal.aborted)body.textContent=err.message
    }
  }
  let queue=Promise.resolve()
  function accept(batch){
    if(form.inert)return
    const first=list.childElementCount
    for(const file of batch){
      const card=document.createElement('div')
      card.innerHTML=`<div class="row"><b>${esc(file.name||'粘贴图片')}</b>
        <button type="button" aria-label="移除照片">${icon('X',14)}</button></div>
        <div data-read>正在本机识别…</div>`
      card.querySelector('button').onclick=()=>card.remove()
      list.append(card)
      queue=queue.then(()=>card.isConnected&&!abort.signal.aborted&&read(file,card))
    }
    list.children[first]?.scrollIntoView({block:'nearest'})
  }
  files.onchange=()=>{accept(files.files);files.value=''}
  zone.onclick=()=>files.click()
  form.ondragover=e=>{
    if(!e.dataTransfer.types.includes('Files'))return
    e.preventDefault()
    zone.classList.add('on')
  }
  form.ondragleave=e=>{if(!form.contains(e.relatedTarget))zone.classList.remove('on')}
  form.ondrop=e=>{
    zone.classList.remove('on')
    if(e.dataTransfer.files.length){e.preventDefault();accept(e.dataTransfer.files)}
  }
  form.onpaste=e=>{
    const photos=[...e.clipboardData.files].filter(f=>f.type.startsWith('image/'))
    if(photos.length){e.preventDefault();accept(photos)}
  }
  return ()=>abort.abort()
}

export function openConfigurator(current,dirty,create,example=false){
  const dialog=document.createElement('dialog')
  dialog.className='procurement configurator'
  dialog.setAttribute('aria-labelledby','configure-title')
  dialog.innerHTML=`<form novalidate>
    <div class="modalhead"><h2 id="configure-title">按需求配柜</h2>
      <a class="gear-entry" href="./switchgear.html" target="_blank" rel="noopener">${icon('Zap')} 高低压成套柜 ${icon('ArrowUpRight',13)}</a>
      <button type="button" name="dismiss" aria-label="关闭">${icon('X',19)}</button></div>
    <div class="cfg-work">
      <div class="cfg-input scroll">
        <select name="example" aria-label="填入需求示例">
          <option value="">填入示例</option>
          ${examples.map(([label],i)=>`<option value="${i}">${esc(label)}</option>`).join('')}
        </select>
        <label>控制需求<textarea name="requirement" rows="5" maxlength="16000" autofocus
          placeholder="写明进线电压、现场输入和输出点数、单路负载电流，以及柜门按钮和指示灯。"></textarea></label>
        <small>I/O 柜可选 1212C、1214C、Opta 或 Portenta。单轴伺服示例采用 1212C 与汇川 400 W 脉冲驱动器。</small>
        <label>已有硬件 <small>选填</small><textarea name="stock" rows="3" maxlength="16000" spellcheck="false"
          placeholder="每行填订货号或型号 + 空格 + 数量（默认 1）&#10;NDR-120-24 1&#10;3044076 12"></textarea></label>
        <input name="files" type="file" hidden multiple accept=".jpg,.jpeg,.png,.webp,.heic,.heif">
        <button type="button" class="cfg-drop">${icon('ScanLine',22)}<span>选择铭牌照片，或拖入、粘贴
          <small>本机识别 · 支持多张 · 每张最多 32 MB</small></span></button>
        <label class="check"><input type="checkbox" name="online" checked> 自动查原厂资料并入库</label>
        <small>照片只在本机识别，确认加入后才查询。只查询型号。尺寸、照片与端子齐全的器件保存在本机品牌库。</small>
        <div class="oem-result" aria-live="polite"></div>
        <div class="cfg-labels" aria-live="polite"></div>
      </div>
      <div class="cfg-output">
        <div class="cfg-info scroll" aria-live="polite"></div>
        <div class="tabs" hidden>
          <button type="button" data-tab="hardware">${icon('BookOpen')}原厂资料与适用性</button>
          <button type="button" data-tab="order">${icon('ClipboardList')}采购缺口 <span></span></button>
          <button type="button" data-tab="front">${icon('Cable')}实物接线预览</button>
        </div>
        <div class="proc-results scroll"></div>
      </div>
    </div>
    <div class="modalfoot">
      <label class="field"><input name="title" maxlength="100" aria-label="新工程名称" placeholder="新工程名称（可选）"></label>
      <span role="alert"></span><div class="space"></div>
      <small data-progress aria-live="polite"></small>
      <button type="button" data-cancel-wait class="link" hidden>取消等待</button>
      <button type="submit" class="primary" disabled>${dirty?'保存更改并新建草稿':'创建草稿并打开接线图'}${icon('ArrowRight')}</button>
    </div>
  </form>`
  const $=s=>dialog.querySelector(s),form=$('form'),fields=form.elements
  const panel=$('.proc-results'),info=$('.cfg-info'),tabs=$('.tabs')
  const error=$('.modalfoot [role=alert]'),submit=$('[type=submit]'),progress=$('[data-progress]')
  const caches=new Map(),running=new Set()
  let timer,seq=0,match,saving=false,tab='hardware',gaps=false,cache=new Map()
  const cancelWait=$('[data-cancel-wait]'),initialButton=submit.innerHTML
  let waiting=false
  function waitForData(active){
    waiting=active
    cancelWait.hidden=!active
    submit.innerHTML=active?'跳过剩余查询并保存':initialButton
  }
  cancelWait.onclick=()=>{waitForData(false);query()}
  const manuals=()=>match?.manuals?.filter(m=>m.online===true)||[]
  function query(){
    const items=manuals()
    const context=match?.criteria||{},results=cache
    const pending=items.filter(m=>!results.has(m.code))
    progress.textContent=fields.online.checked&&pending.length?`原厂查询 ${items.length-pending.length} / ${items.length}${waiting?' · 完成后自动保存':''}`:''
    if(!dialog.open||!fields.online.checked||saving)return
    if(waiting&&match?.p&&!pending.length){form.requestSubmit();return}
    for(const {code} of pending){
      if(running.size>=3)break
      const key=JSON.stringify([context,code])
      if(running.has(key))continue
      running.add(key)
      api('manual',{model:code,context}).then(result=>results.set(code,record(result)))
        .catch(err=>results.set(code,{model:code,status:'unavailable',verified:false,evidence:err.message}))
        .finally(()=>{
          running.delete(key)
          if(!dialog.open)return
          const item=manuals().find(m=>m.code===code)
          if(item&&fields.online.checked&&results===cache){
            for(const el of panel.querySelectorAll('[data-code]')){
              if(el.dataset.code===code)el.innerHTML=manualLine(item,cache.get(code),true,match.verdicts?.some(v=>v.code===code))
            }
          }
          query()
        })
    }
  }
  function render(){
    for(const button of tabs.querySelectorAll('button')){
      button.disabled=button.dataset.tab!=='hardware'&&!match.p
      button.classList.toggle('on',button.dataset.tab===tab)
      button.setAttribute('aria-pressed',button.dataset.tab===tab)
    }
    tabs.querySelector('span').textContent=match.p?match.procurement.summary.shortage:''
    panel.scrollTop=panel.scrollLeft=0
    if(tab==='hardware')panel.innerHTML=hardware(match,fields.online.checked?cache:new Map(),fields.online.checked)
    if(tab==='order')panel.innerHTML=materials(match.procurement,gaps)
    if(tab==='front'){
      panel.innerHTML=`<div class="cfg-visual scroll"><button type="button" aria-label="展开整柜接线图并逐线追踪" data-zoom>
        <span>${icon('Maximize2',15)} 展开查线</span>
        <canvas aria-label="布盘和实物接线"></canvas></button></div>`
      const canvas=panel.querySelector('canvas')
      preview(canvas,match).catch(err=>{if(canvas.isConnected)panel.textContent=err.message})
    }
  }
  function refresh(){
    waitForData(false)
    const id=++seq,requirement=fields.requirement.value,stock=fields.stock.value
    clearTimeout(timer)
    match=null
    submit.disabled=tabs.hidden=true
    error.textContent=progress.textContent=''
    fields.title.placeholder='新工程名称（可选）'
    panel.replaceChildren()
    const incoming=$('.oem-result')
    incoming.replaceChildren()
    info.hidden=!requirement.trim()&&!stock.trim()
    if(info.hidden){
      tab='hardware'
      panel.innerHTML=schemes()
      return
    }
    const gear=switchgearRequest(requirement)
    if(gear){
      info.textContent='已识别成套配电柜需求，请在新建方案中核对柜型、电压、母线方案和出线柜数量。'
      panel.innerHTML=`<a class="outline" href="${esc(gear)}" target="_blank" rel="noopener">${icon('Zap')} 打开高低压成套柜方案 ${icon('ArrowUpRight')}</a>`
      return
    }
    info.textContent='正在核对需求与库存…'
    timer=setTimeout(async()=>{
      let result,warning=''
      if(fields.online.checked){
        info.textContent='正在匹配本机品牌库，缺少的型号将联网核对资料和图片…'
        try{
          const records=await enrichModels({stock,requirement})
          if(id!==seq)return
          incoming.innerHTML=records.map(r=>r.status==='pending'||r.reason?
            `<small>${esc(r.code)} · ${esc(r.reason)} ${https(r.reference?.url)?`<a href="${esc(https(r.reference.url))}" target="_blank" rel="noopener noreferrer">原厂资料</a>`:''} ${r.reference?'':'<button type="button" class="link" data-enrich>重试</button>'}</small>`:
            `<button type="button" class="link" data-oem="${esc(r.key)}">${icon('BookOpen',13)}${esc(r.code)} · ${r.status==='added'?'已加入品牌库':r.checked?'已补核手册':'本机档案'}</button>`).join('')
        }catch(err){if(id!==seq)return;incoming.textContent=err.message}
      }
      if(requirement.trim()){
        try{result=await api('configure',{requirement,stock})}
        catch(err){warning=err.message}
        if(id!==seq)return
      }
      if(!result&&stock.trim()){
        try{result=await api('identify',{stock})}
        catch(err){warning=err.message}
        if(id!==seq)return
      }
      if(!result?.p){
        tab='hardware'
        info.innerHTML=warning?`<div class="notice">${esc(warning)}</div>`:'填写控制需求后可判断适用性，生成布盘和采购缺口。'
        if(!result){panel.innerHTML=schemes();return}
      }else{
        const {p,scope,checks}=result
        fields.title.placeholder=p.title
        info.innerHTML=`<div class="row wrap"><h3>${esc(p.title)}</h3>
          <small>安装板 ${esc(p.panel.w)} × ${esc(p.panel.h)} mm　柜深 ${esc(p.depth)} mm　${esc(p.wires.length)} 根线</small></div>
          <div>${esc(scope)}</div><small>${esc(checks)}</small>`
        submit.disabled=false
      }
      match=result
      const context=JSON.stringify(match.criteria||{})
      if(!caches.has(context))caches.set(context,new Map())
      cache=caches.get(context)
      tabs.hidden=false
      render()
      query()
    },300)
  }
  function choose(index){
    fields.requirement.value=examples[index][1]
    fields.requirement.focus()
    refresh()
  }
  fields.example.onchange=()=>{
    if(fields.example.value)choose(fields.example.value)
    fields.example.value=''
  }
  form.onclick=e=>{
    const button=e.target.closest('button')
    if(!button)return
    const {select,tab:next,zoom,retry,oem,enrich}=button.dataset
    if(oem)return openRecord(oem)
    if(enrich!=null)return refresh()
    if(select!=null)choose(select)
    if(next){tab=next;render()}
    if(zoom!=null&&match?.p){
      button.disabled=true
      openFront(match.p,match.analysis).catch(err=>{error.textContent=err.message}).finally(()=>{button.disabled=false})
    }
    if(retry!=null){
      cache.delete(button.closest('[data-code]').dataset.code)
      render()
      query()
    }
  }
  panel.onchange=e=>{
    if(e.target.matches('[data-gaps]')){gaps=e.target.checked;render();panel.querySelector('[data-gaps]').focus()}
  }
  fields.online.onchange=refresh
  fields.requirement.oninput=fields.stock.oninput=refresh
  fields.dismiss.onclick=()=>dialog.close()
  const stopLabels=setupLabels(form,refresh)
  form.onsubmit=async e=>{
    e.preventDefault()
    if(!match?.p||saving)return
    if(fields.online.checked&&!waiting&&manuals().some(m=>!cache.has(m.code))){
      waitForData(true)
      query()
      return
    }
    waitForData(false)
    saving=form.inert=true
    try{
      const manualResults=fields.online.checked?manuals().map(m=>cache.get(m.code)).filter(Boolean):[]
      const p={...match.p,title:fields.title.value.trim()||match.p.title,manualResults}
      await create({p,analysis:match.analysis})
      dialog.close()
    }catch(err){
      error.textContent=err.message
      saving=form.inert=false
      query()
    }
  }
  dialog.onkeydown=e=>{
    e.stopPropagation()
    if(!e.isComposing&&e.key==='Enter'&&e.target.closest('.cfg-candidate')&&e.target.matches('input')){
      e.preventDefault()
      e.target.closest('.cfg-candidate').querySelector('button').click()
    }
  }
  dialog.oncancel=e=>{if(saving)e.preventDefault()}
  dialog.onclose=()=>{++seq;clearTimeout(timer);stopLabels();dialog.remove()}
  document.body.append(dialog)
  if(example==='dual'){
    fields.requirement.value=examples.find(e=>e[2]==='oem-sv660ps1r6i')[1]
    fields.stock.value=''
    tab='front'
    $('#configure-title').textContent='按需求配柜 · 双轴伺服柜'
  }else if(example==='servo'){
    fields.requirement.value=examples.find(e=>e[2]==='oem-01050202')[1]
    fields.stock.value=''
    tab='front'
    $('#configure-title').textContent='按需求配柜 · 单轴伺服柜'
  }else if(example==='oem'){
    fields.requirement.value='单相 220 V，4 路输入，3 路输出，每路 80 mA，1 个黑色启动按钮，1 个停止按钮，1 盏蓝灯，1 盏橙灯'
    fields.stock.value='HDR-60-24 1\nXB5AA21 1\nXB5AVB6 1\nXB5AVB5 1\nUT 2,5 BU 5\n3045062 4\nHDR-15-5 1\nXB5AVG3 1'
    tab='front'
    $('#configure-title').textContent='按需求配柜 · 原厂入库试算'
  }else if(example){
    fields.requirement.value=examples[0][1]
    fields.stock.value='6ES7214-1AG40-0XB0 1\nNDR-120-24 1\n3044076 12\nDR-15-24 1'
    tab='front'
    $('#configure-title').textContent='按需求配柜 · 库存试算示例'
  }else if(current.stock||(current.requirement&&!['VCM-AXIS','OPTA-IO'].includes(current.number))){
    fields.stock.value=current.stock||''
    fields.requirement.value=current.requirement||''
  }
  dialog.showModal()
  refresh()
}
