import {$,api,icon,esc,options,button as btn} from './ui.js'
import {drawing,volts,cabinetFamily,seriesLabel} from './switchgear-drawing.js'
import {editFeeds,newFeed,editExtra} from './switchgear-parts.js'

const call=(op,data)=>api('switchgear-'+op,data)
const tabs={primary:['GitBranch','一次系统图'],front:['PanelsTopLeft','柜列正视图'],model:['Box','三维布置'],
  secondary:['Workflow','二次功能图'],bill:['Table2','清单报价'],checks:['ListChecks','方案核对']}
const empty='待确认', dialog=$('#popup'), stage=$('#stage')
const num=n=>n==null?empty:Number(n).toLocaleString('zh-CN',{maximumFractionDigits:4})
const money=n=>n==null?'—':Number(n).toLocaleString('zh-CN',{minimumFractionDigits:2,maximumFractionDigits:2})
const freshId=()=>crypto.randomUUID().replaceAll('-','')
const lib=await call('library').catch(e=>{stage.textContent='无法加载成套柜模块，请重启工作台服务。'+e.message; throw e})
let p,a,stamp,dirty=false,ri=0,ci=0,mode='primary',editor='cab',zoom=1,dispose,renderId=0
let undo=[],redo=[],pending=0,queue=Promise.resolve()
let feedIndex=0
const row=()=>p.rows[ri], cab=()=>row().cabinets[ci]
const current=()=>({p,ri,ci})
// 编辑框失焦会触发异步更新，鼠标尚未释放时不要重建被按下的按钮。
let release
document.addEventListener('pointerdown',e=>{
  if(!e.target.closest('button,[data-pick]'))return
  const previous=release
  previous?.()
  const pressed=new Promise(resolve=>{release=resolve})
  queue=Promise.all([queue,pressed])
},true)
function released(){
  const resolve=release
  release=null
  if(resolve)setTimeout(resolve,0)
}
for(const event of ['pointerup','pointercancel','blur'])window.addEventListener(event,released)
const familyOptions=high=>Object.fromEntries(Object.entries(lib.families)
  .filter(([key])=>lib.high.includes(key)===high).map(([k,name])=>[k,k+' · '+name]))
const roleOptions=family=>Object.fromEntries(lib.allowed[family].map(k=>[k,lib.roles[k]]))
const voltageOptions=high=>high?{10000:'10 kV',6000:'6 kV'}:{400:'400 V',380:'380 V'}
const high=()=>lib.high.includes(row().family)
const pick=(id,vals,val)=>`<select name="${id}">${options(vals,val)}</select>`
const control=(name,label,html,full=false)=>`<label class="${full?'wide':''}"><span>${label}</span>${html}</label>`
const number=(v,step=1,max=10000,zero=false)=>`type="number" min="${zero?0:step}" step="${step}" max="${max}" value="${v??''}"`
const field=(path,label,value,attr='',full=false)=>control(path,label,
  `<input data-bind="${path}" ${attr||`value="${esc(value)}" maxlength="80"`} placeholder="待确认">`,full)
const select=(path,label,choices,value,full=false)=>control(path,label,
  `<select data-bind="${path}">${options(choices,value)}</select>`,full)
const currentItems=()=>a.items.filter(it=>it.row===ri&&it.cabinet===ci)
const currentRole=()=>lib.roles[cab().role]
const group=(heading,html)=>`<section class="section"><h3>${heading}</h3><div class="fields">${html}</div></section>`
function notify(msg,error=false){
  const n=$('#notice')
  n.textContent=msg;n.className=error?'bad show':'show'
  clearTimeout(notify.timer);notify.timer=setTimeout(()=>n.className='',error?5300:2600)
}
function enqueue(job){
  pending++
  queue=queue.then(job).catch(e=>{
    if(dialog.open&&$('#error'))$('#error').textContent=e.message
    else notify(e.message,true)
    if(p)render()
  }).finally(()=>pending--)
}
function modal(title,body,submit='',fn){
  dialog.innerHTML=`<form><div class="dialoghead"><h2>${esc(title)}</h2>${btn('close','X','','关闭')}</div>
    <div class="dialogbody">${body}<div id="error" role="alert"></div></div>
    ${submit?`<div class="dialogfoot">${btn('close','','取消')}<button type="submit" class="primary">${submit}</button></div>`:''}</form>`
  if(!dialog.open)dialog.showModal()
  dialog.querySelector('form').onsubmit=e=>{
    e.preventDefault()
    if(!fn)return
    const form=e.target, submit=form.querySelector('[type=submit]')
    if(submit.disabled)return
    const fields=Object.fromEntries(new FormData(form))
    submit.disabled=true
    enqueue(async()=>{try{await fn(fields)}finally{submit.disabled=false}})
  }
}
function install(data,changed=false){
  p=data.p;a=data.analysis;stamp=data.stamp||null
  dirty=changed;ri=0;ci=0;feedIndex=0;mode='primary';editor='cab';zoom=1
  undo=[];redo=[];dialog.close();render()
}
function checkLeave(){
  return !dirty||confirm('当前方案有未保存的更改。确定放弃更改并切换方案吗？')
}
function newDialog(kind='low'){
  const name=dialog.open?dialog.querySelector('[name=title]')?.value||'':''
  const canAdd=kind==='box'||kind===(high()?'high':'low')
  modal('新建成套柜方案',`<div class="presets">
    ${[['low','低压配电柜'],['high','高压开关柜'],['box','箱式变电站']].map(([k,n])=>btn('preset:'+k,k==='box'?'Combine':'Zap',n,'',k===kind?'on':'')).join('')}</div>
    <div class="fields">
      ${control('title','工程名称','<input name="title" placeholder="按柜型自动命名" maxlength="60">',true)}
      ${kind!=='low'?control('highFamily','高压默认系列',pick('highFamily',familyOptions(true),'KYN28A-12'))+
        control('hv','高压侧系统电压',pick('hv',voltageOptions(true),10000)):''}
      ${kind!=='high'?control('lowFamily','低压默认系列',pick('lowFamily',familyOptions(false),'GGD'))+
        control('lv','低压侧系统电压',pick('lv',voltageOptions(false),400)):''}
      ${kind==='box'?'':control('layout','母线方案',pick('layout',{single:lib.layouts.single,split:lib.layouts.split},'single'))}
      ${control('feeders',kind==='box'?'低压出线柜数量':'出线柜数量','<input name="feeders" type="number" min="1" max="12" value="3" required>')}
    </div><p>「生成柜列」会新建整套方案。已有柜位的系列可在「单柜属性」中单独修改。</p>
    ${canAdd?btn('add-current','Plus',`仅向当前${a.summary[ri].label}添加一面柜（${volts(row().voltage)}）`,
      '沿用当前柜列电压，只带入所选系列','outline add-current'):''}`,'生成柜列',async f=>{
      if(!checkLeave())return
      const data=await call('new',{title:f.title.trim(),family:f.highFamily||f.lowFamily,lowFamily:f.lowFamily,
        layout:f.layout||'box',feeders:+f.feeders,hv:+f.hv||10000,lv:+f.lv||400})
      install(data,true)
    })
  dialog.querySelector('[name=title]').value=name
  const series=$('[name=highFamily]'),layout=$('[name=layout]')
  if(series&&layout)series.onchange=()=>{
    layout.options[1].disabled=series.value==='RMU'
    if(layout.options[1].disabled)layout.value='single'
  }
}
async function openDialog(){
  const records=await call('list')
  modal('本地成套柜工程',`<div class="projects">${records.map(r=>`<button type="button" data-act="load:${r.id}">${icon('FolderOpen')}<span>${esc(r.title)}<small>${esc(r.code)}</small></span><time>${r.date}</time></button>`).join('')||'<p>还没有保存的成套柜工程。点击「保存」即可在此打开。</p>'}</div>
    ${btn('import','FileUp','从 JSON 导入副本','','outline')}`)
}
function saveAs(){
  modal('另存工程副本',control('title','副本名称',`<input name="title" maxlength="60" required value="${esc(p.title.slice(0,55))} 副本">`),'另存副本',async f=>{
    const copy={...p,title:f.title.trim(),id:freshId()}
    const result=await call('save',{p:copy})
    install({...result,p:copy,analysis:a})
    notify('已另存到本地成套柜工程')
  })
}
function editProject(){
  modal('工程信息',`<div class="fields">
    ${control('title','名称',`<input name="title" maxlength="60" required value="${esc(p.title)}">`,true)}
    ${control('code','编号',`<input name="code" maxlength="30" required value="${esc(p.code)}">`,true)}</div>`,'应用',
    async f=>{await change(q=>{q.title=f.title.trim();q.code=f.code.trim()});dialog.close()})
}
function link(url,download){
  const anchor=document.createElement('a')
  anchor.href=url;anchor.download=download;anchor.click()
}
function download(data,ext,type){
  const url=URL.createObjectURL(new Blob([data],{type}))
  const series=mode==='secondary'?cabinetFamily(row(),cab()):seriesLabel(row())
  link(url,p.code+'_'+(ext==='svg'?tabs[mode][1]+'_'+series:'成套柜方案')+'.'+ext)
  setTimeout(()=>URL.revokeObjectURL(url),5000)
}
function exportsDialog(){
  modal('导出当前方案',`<div class="exports">
    ${btn('xlsx','FileSpreadsheet','Excel · 柜列、母排、报价与核对表')}
    ${btn('json','FileJson','JSON · 可重新导入的工程文件')}
    ${btn('svg','FileDown','SVG · 当前图纸','','',!['front','primary','secondary'].includes(mode))}
    ${btn('print','FileText','打印当前图纸 / 保存为 PDF','','',!['front','primary','secondary'].includes(mode))}
    </div><p>一次图与二次功能图用于方案评审。实际选型、接线和联锁需另行设计复核。</p>`)
}

function renderTree(){
  const y=$('#tree').scrollTop
  $('#project').innerHTML=`<button data-act="project" title="编辑工程名称和编号"><span>${esc(p.title)}</span>${icon('PenLine',14)}</button><small>${esc(p.code)}　/　方案草稿</small>`
  $('#tree').innerHTML=p.rows.map((r,i)=>`<div class="rowname" title="${seriesLabel(r)}">${a.summary[i].label} · ${a.summary[i].families.length>1?'混合柜列':seriesLabel(r)}<span>${volts(r.voltage)}</span></div>`+
    r.cabinets.map((c,j)=>`<button class="unit ${i===ri&&j===ci?'selected':''}" data-pick="${i}:${j}">
      <strong>${esc(c.tag)}</strong><span>${lib.roles[c.role]}<small>${cabinetFamily(r,c)} · ${esc(c.name||'未命名回路')}</small></span>
      ${c.qty>1?`<small>×${c.qty}</small>`:icon('ChevronRight',13)}</button>`).join('')+
    (p.transformer&&i===0?`<button class="transformer" data-act="edit:row">${icon('Combine')} T1 · 变压器 ${p.transformer.kva?p.transformer.kva+' kVA':''}</button>`:'')).join('')
  $('#tree').scrollTop=y
  $('#actions').innerHTML=btn('add','Plus','添加柜位','','outline')+btn('copy','Copy','','复制选中柜')+
    btn('up','ChevronUp','','柜位左移','',!ci)+btn('down','ChevronDown','','柜位右移','',ci===row().cabinets.length-1)+
    btn('delete','Trash2','','移除选中柜','',row().cabinets.length===1)
}
function dimensions(){
  const c=cab()
  return group('外形尺寸 · mm',['width','height','depth'].map((k,i)=>
    field('cab.'+k,['宽','高','深'][i],c[k],number(c[k],.1))).join('')+
    btn('sizing','Columns2','应用到整列','用本柜的宽、高、深替换本列所有柜体尺寸','wide outline'))
}
function editCab(){
  const c=cab(), family=cabinetFamily(row(),c)
  const specs=currentItems().filter(it=>it.feed==null&&it.extra==null).map(it=>field('cab.specs.'+it.part,it.name+'型号',it.spec,'',true)).join('')
  const extras=(c.extras||[]).map((part,i)=>`<div class="extra-row wide"><button data-act="extra:${i}">
    <span>${esc(part.name)} × ${part.qty}<small>${esc(part.order||part.model||empty)}</small></span></button>
    ${btn('remove-extra:'+i,'Trash2','','移除该项')}</div>`).join('')
  return group('柜位属性',field('cab.tag','柜号',c.tag,`value="${esc(c.tag)}" maxlength="16" required`)+
    select('cab.role','柜位功能',roleOptions(family),c.role)+
    select('cab.family','本柜系列（仅当前柜）',familyOptions(high()),family,true)+
    field('cab.name','回路名称',c.name,`value="${esc(c.name)}" maxlength="40"`,true)+
    (c.role==='spare'||c.feeds?'':field('cab.current','回路电流 / A',c.current,number(c.current,.01,100000)))+
    (c.role==='out'?field('cab.qty','出线回路数',c.qty,number(c.qty,1,32)+' required',!!c.feeds)+
      btn('feeds','SlidersHorizontal',c.feeds?'编辑 '+c.qty+' 路选型与报价':'逐路选型与报价','','wide outline')+
      (c.feeds?btn('group-feeds','Undo2','恢复同型统计','','wide'):''):''))
    +group('补充器件 · 本柜用量',btn('extra','Plus','从器件库加料','','wide outline')+extras)
    +dimensions()+group('设备选型',specs+field('cab.note','核对备注',c.note,`value="${esc(c.note)}" maxlength="200"`,true))
}
function editRow(){
  const r=row(),t=p.transformer,s=a.summary[ri]
  return group(s.label+'柜列',select('row.family','新增柜位默认系列',familyOptions(high()),r.family,true)+
    btn('apply-series','Columns2','整列改为 '+r.family,'将默认系列应用到本列所有柜位','wide outline',r.cabinets.every(c=>cabinetFamily(r,c)===r.family))+
    select('row.voltage','系统电压',voltageOptions(high()),r.voltage)+
    control('','柜列净宽 / mm',`<output>${num(s.width)}</output>`))+
    group('水平母排',select('row.material','材质',['铜','铝'],r.material)+field('row.count','贯通总根数',r.count,number(r.count,1,100))+
      field('row.barWidth','排宽 / mm',r.barWidth,number(r.barWidth,.01,1000))+
      field('row.thickness','排厚 / mm',r.thickness,number(r.thickness,.01,100))+
      `<div class="wide report">单根截面 <b>${num(s.area)} mm²</b><br>通长合计 <b>${num(s.length)} m</b></div>
      <p class="wide">按柜列净宽乘总根数估算，未计分段、搭接、弯折和损耗。不作载流量判定。</p>`)+
    (t?group('T1 · 变压器',field('t.specs.transformer','型号',t.specs.transformer,'',true)+
      field('t.kva','容量 / kVA',t.kva,number(t.kva,.01,100000),true)):'')
}
function renderEditor(){
  const node=$('#editor'),y=node.scrollTop
  $('#editTabs').innerHTML=btn('edit:cab','SlidersHorizontal','单柜属性','',editor==='cab'?'on':'')+
    btn('edit:row','Columns2','柜列与母排','',editor==='row'?'on':'')
  node.innerHTML=editor==='cab'?editCab():editRow()
  node.scrollTop=y
}
function renderBars(){
  const s=a.summary[ri]
  $('#status').textContent=dirty?'未保存':stamp?'已保存':'示例方案'
  $('#commands').innerHTML=btn('new','FilePlus2','新建方案')+btn('open','FolderOpen','打开')+
    btn('save','Save','保存','保存到本机 · Ctrl+S')+btn('saveas','SaveAll','','另存副本')+btn('export','Download','导出','','primary')
  $('#tabs').innerHTML=Object.entries(tabs).map(([k,[ic,label]])=>
    btn('view:'+k,ic,label+(k==='checks'?' '+a.issues.length:''),'',k===mode?'on':'')).join('')+
    '<span class="spacer"></span>'+btn('undo','Undo2','','撤销','',!undo.length)+btn('redo','Redo2','','重做','',!redo.length)
  $('#summary').innerHTML=`<span>${esc(p.code)}　/　${s.label}　${row().cabinets.length} 面柜　·　${s.feeders} 路出线</span>
    <span>柜列净宽　${s.width?num(s.width)+' mm':empty}</span>
    <span class="spacer"></span>${a.conflicts?`<button class="warning" data-act="view:checks">${icon('TriangleAlert')} ${a.conflicts} 项冲突</button>`:''}
    <span>方案草稿 · 非施工图</span>`
}
function bill(){
  return `<div class="bill"><h2>设备清单与报价</h2><div class="totals">
    <span>清单 ${a.items.length} 项</span><span>待补数量或单价 <b>${a.missing}</b> 项</span>
    <span>${a.missing?'已报价小计':'清单合计'}　<b>${a.missing===a.items.length?empty:'¥ '+money(a.subtotal)}</b></span></div>
    <table><thead><tr>${['柜号 / 位置','项目','型号或规格','数量','单位','单价 / 元','金额 / 元'].map(s=>'<th>'+s+'</th>').join('')}</tr></thead>
    <tbody>${a.items.map((it,i)=>`<tr><td>${it.row==null?'T1':`<button data-act="locate:${i}">${esc(it.location)}</button>`}</td>
      <td>${esc(it.name)}</td><td>${esc(it.spec||it.detail||empty)}${it.spec&&it.detail?`<small>${esc(it.detail)}</small>`:''}</td>
      <td>${num(it.qty)}</td><td>${esc(it.unit)}</td><td><input data-price="${i}" aria-label="${esc(it.location+' '+it.name)}单价" ${number(it.price,.01,999999999,true)} placeholder="待询价"></td>
      <td>${money(it.amount)}</td></tr>`).join('')}</tbody></table></div>`
}
function checks(){
  return `<div class="checks"><h2>方案核对</h2><p>${a.conflicts} 项结构冲突　·　${a.issues.length-a.conflicts} 项待确认</p>`+
    a.issues.map((it,i)=>{
      const label=it.row==null?'整站':it.cabinet==null?a.summary[it.row].label:p.rows[it.row].cabinets[it.cabinet].tag
      return `<button data-act="issue:${i}">${icon(it.conflict?'TriangleAlert':'CircleHelp')}<b>${esc(label)}</b>
        <span>${esc(it.text)}</span>${icon('ChevronRight')}</button>`
    }).join('')+'</div>'
}
function renderStage(){
  dispose?.();dispose=null
  const id=++renderId
  const graphic=['primary','front','secondary'].includes(mode)
  const sized=row().cabinets.every(c=>c.width&&c.height&&c.depth)
  const family=cabinetFamily(row(),cab()), choices=familyOptions(high())
  if(!cab().feeds?.[feedIndex])feedIndex=0
  const feedPick=mode==='secondary'&&cab().feeds?`<select id="feed-pick" aria-label="出线回路">${options(Object.fromEntries(cab().feeds.map((f,i)=>[i,(i+1)+' · '+f.name])),feedIndex)}</select>`:''
  choices[family]=family+' · '+volts(row().voltage)
  $('#tools').innerHTML=`<select class="type" data-series aria-label="选中柜系列" title="只修改 ${esc(cab().tag)} 的柜体系列">${options(choices,family)}</select>
    <strong>${esc(cab().tag)}　${currentRole()}</strong>${feedPick}<span class="spacer"></span>`+
    (graphic?btn('minus','Minus','','缩小')+btn('fit','',zoom===1?'适应窗口':zoom===0?'恢复比例':Math.round(zoom*100)+'%')+
      btn('plus','Plus','','放大')+btn('svg','FileDown','','下载 SVG'):
      mode==='model'?btn('fit','Scan','复位'):mode==='bill'?btn('xlsx','FileSpreadsheet','导出 Excel'):'')
  if(feedPick){
    $('#feed-pick').onchange=e=>{feedIndex=e.target.selectedIndex;renderStage()}
  }
  $('#caption').textContent={
    primary:'选中柜位后可单独改系列。点击左下角「添加柜位」追加新柜。一次图符号仅表示功能。',
    secondary:'二次功能关系示意，不包含端子接线与保护整定。',front:'柜列顺序与一次系统图一致，柜内分区仅供示意。',
    model:(sized?'按外形尺寸显示':'尺寸未填齐，按等宽柜体示意')+'　·　拖动旋转，滚轮缩放，点击选柜',
    bill:'单价按元录入。缺数量或单价时仅汇总已报价行，未计安装、税费与配套费用。',
    checks:'点击核对项定位。方案仍需专业设计复核和现场验证。'
  }[mode]
  stage.className=mode
  if(graphic){
    stage.innerHTML=drawing(mode,p,a,lib,ri,ci,feedIndex)
    const svg=stage.firstElementChild,w=+svg.getAttribute('width'),h=+svg.getAttribute('height')
    const fit=Math.min((stage.clientWidth-32)/w,(stage.clientHeight-32)/h)
    svg.style.width=Math.round(w*(zoom===0?fit:Math.max(.72,fit)*zoom))+'px'
  }else if(mode==='model'){
    stage.innerHTML=''
    import('./switchgear-scene.js').then(m=>{
      if(renderId===id)dispose=m.scene(stage,row(),ci,j=>enqueue(()=>selectCab(ri,j)))
    }).catch(e=>{if(renderId===id)stage.innerHTML=`<p>三维视图需要 WebGL 2。${btn('view:front','PanelTop','查看正视图')}</p>`})
  }else stage.innerHTML=mode==='bill'?bill():checks()
}
function render(){
  const focus=document.activeElement, key=focus?.dataset.bind, price=focus?.dataset.price
  const x=stage.scrollLeft,y=stage.scrollTop
  renderBars();renderTree();renderEditor();renderStage()
  stage.scrollLeft=x;stage.scrollTop=y
  if(key||price){
    const next=$(key?`[data-bind="${key}"]`:`[data-price="${price}"]`)
    if(next&&focus.matches('input')&&focus.value!==focus.defaultValue)next.value=focus.value
    next?.focus({preventScroll:true})
  }
}
function selectCab(r,c,tab='cab'){
  ri=r;ci=c;feedIndex=0;editor=tab
  $('#editor').scrollTop=0
  render()
  revealCab()
}
function revealCab(){
  $('#tree .selected')?.scrollIntoView({block:'nearest'})
  stage.querySelector(`[data-pick="${ri}:${ci}"]`)?.scrollIntoView({block:'nearest',inline:'nearest'})
}
async function change(edit,target=ci){
  const q=structuredClone(p)
  edit(q,q.rows[ri],q.rows[ri].cabinets[ci])
  if(!q.transformer&&q.title===p.title){
    const layout=[lib.layouts.single,lib.layouts.split].find(s=>p.title===seriesLabel(row())+' · '+s)
    if(layout)q.title=seriesLabel(q.rows[ri])+' · '+layout
  }
  const result=await call('analyze',{p:q})
  undo.push(current());if(undo.length>50)undo.shift()
  redo=[];dirty=true;p=q;a=result;ci=target
  render()
}
async function restore(src,dst){
  if(!src.length)return
  const prev=src.at(-1),result=await call('analyze',{p:prev.p})
  dst.push(current());src.pop()
  ;({p,ri,ci}=prev)
  a=result;dirty=true;render()
}
function addCab(copy,initial=row().family){
  if(row().cabinets.length>=lib.limit)throw Error(`每列最多添加 ${lib.limit} 面柜`)
  const tags=new Set(p.rows.flatMap(r=>r.cabinets.map(c=>c.tag.trim().toUpperCase())))
  let n=1,tag
  do{tag=(high()?'AH':'AA')+String(n++).padStart(2,'0')}while(tags.has(tag))
  async function insert(unit,index){
    await change((q,r)=>r.cabinets.splice(index,0,{...structuredClone(unit),tag}),index)
    if(dialog.open)dialog.close()
    if(editor!=='cab'){editor='cab';renderEditor()}
    $('#editor').scrollTop=0
    revealCab()
    notify(`已添加 ${tag} · ${cabinetFamily(row(),cab())} ${currentRole()}`)
  }
  if(copy)return insert(cab(),ci+1)
  const positions={end:'追加到柜列末尾'}
  if(ci<row().cabinets.length-1)positions.after='插在 '+cab().tag+' 右侧'
  modal('添加柜位 · '+tag+' · '+volts(row().voltage),`<div class="fields">${
    control('family','新柜系列',pick('family',familyOptions(high()),initial),true)+
    control('role','柜位功能',pick('role',roleOptions(initial),'out'))+
    control('qty','出线回路数','<input name="qty" type="number" min="1" max="32" value="1" required>')+
    control('position','添加位置',pick('position',positions,'end'),true)
  }</div><p>仅添加这面柜，已有柜位的系列、选型和报价保持不变。${high()?'':'选择 GCK、GCS 或 MNS 出线柜可显示抽屉分区。'}</p>`,
    '添加柜位',f=>insert({...lib.blank,family:f.family,role:f.role,qty:f.role==='out'?+f.qty:1},
      f.position==='end'?row().cabinets.length:ci+1))
  const {family,role,qty}=dialog.querySelector('form').elements
  role.onchange=()=>{qty.disabled=role.value!=='out';qty.closest('label').hidden=qty.disabled}
  family.onchange=()=>{
    const choices=roleOptions(family.value)
    role.innerHTML=options(choices,Object.hasOwn(choices,role.value)?role.value:'out')
    role.onchange()
  }
}

function setSeries(units,family){
  for(const unit of units){
    if(!lib.allowed[family].includes(unit.role))
      throw Error(`${family} 不支持 ${unit.tag} 的柜位功能，请先修改柜位功能`)
    if(family==='RMU'){
      if([unit,...(unit.feeds||[])].some(t=>t.specs.relay?.trim()||t.prices.relay!=null))
        throw Error(`${unit.tag} 已填写保护装置型号或单价，请先核对并清空相关项，再切换环网柜`)
      for(const t of [unit,...(unit.feeds||[])]){delete t.specs.relay;delete t.prices.relay}
    }
    unit.family=family
  }
}

async function action(key,value){
  const n=Number(value)
  switch(key){
    case 'close':dialog.close();return
    case 'new':return newDialog(p.transformer?'box':high()?'high':'low')
    case 'preset':return newDialog(value)
    case 'project':return editProject()
    case 'open':return openDialog()
    case 'load':if(checkLeave())install(await call('load',{id:value}));return
    case 'save':
      stamp=(await call('save',{p,stamp})).stamp;dirty=false;renderBars();notify('已保存到本地成套柜工程');return
    case 'saveas':return saveAs()
    case 'export':return exportsDialog()
    case 'import':$('#import').click();return
    case 'json':download(JSON.stringify(p,null,2),'json','application/json');dialog.close();return
    case 'svg':download(drawing(mode,p,a,lib,ri,ci,feedIndex),'svg','image/svg+xml');dialog.close();return
    case 'xlsx':{
      const result=await call('xlsx',{p})
      link(result.url,p.code+'_成套柜方案及报价.xlsx')
      dialog.close();notify('Excel 已导出至本机 workspace/exports');return
    }
    case 'print':dialog.close();window.print();return
    case 'view':mode=value;zoom=1;stage.scrollTo(0,0);render();return
    case 'edit':editor=value;$('#editor').scrollTop=0;renderEditor();return
    case 'issue':case 'locate':{
      const item=(key==='issue'?a.issues:a.items)[n]
      mode='primary';zoom=1
      return selectCab(item.row??0,item.cabinet??0,item.cabinet==null?'row':'cab')
    }
    case 'copy':return addCab(true)
    case 'feeds':return editFeeds(cab(),currentItems(),modal,async feeds=>{
      await change((q,r,c)=>{c.feeds=feeds})
      dialog.close();notify('各回路已分别计入报价')
    })
    case 'group-feeds':
      if(confirm('取消逐路选型并恢复原同型型号与报价？可撤销。'))await change((q,r,c)=>{delete c.feeds})
      return
    case 'extra':return editExtra(cab(),value==null?null:n,modal,async part=>{
      await change((q,r,c)=>{
        c.extras??=[]
        if(value==null)c.extras.push(part)
        else c.extras[n]=part
      })
      dialog.close();notify('已更新本柜清单')
    })
    case 'remove-extra':
      if(confirm('移除该补充器件？可撤销。'))await change((q,r,c)=>c.extras.splice(n,1))
      return
    case 'add':return addCab(false)
    case 'add-current':return addCab(false,dialog.querySelector(high()?'[name=highFamily]':'[name=lowFamily]').value)
    case 'apply-series':
      if(confirm(`将本列全部 ${row().cabinets.length} 面柜统一改为 ${row().family}？保留已有型号和单价，请重新核对。`))
        await change((q,r)=>setSeries(r.cabinets,r.family))
      return
    case 'delete':
      if(confirm('移除 '+cab().tag+' 及其清单项？可撤销。'))
        await change((q,r)=>r.cabinets.splice(ci,1),Math.max(0,ci-1))
      return
    case 'up':case 'down':{
      const k=ci+(key==='up'?-1:1)
      if(!row().cabinets[k])return
      return change((q,r)=>{const cs=r.cabinets;[cs[k],cs[ci]]=[cs[ci],cs[k]]},k)
    }
    case 'sizing':{
      const {width,height,depth}=cab()
      if(!width||!height||!depth)throw Error('请先填写柜宽、柜高和柜深')
      if(confirm('将本列所有柜体尺寸改为 '+[width,height,depth].join(' × ')+' mm？'))
        await change((q,r)=>r.cabinets.forEach(c=>Object.assign(c,{width,height,depth})))
      return
    }
    case 'undo':return restore(undo,redo)
    case 'redo':return restore(redo,undo)
    case 'plus':case 'minus':case 'fit':
      zoom=key==='fit'?(zoom===1?0:1):Math.max(.25,Math.min(3,(zoom||1)+(key==='plus' ? .25 : -.25)))
      renderStage();return
  }
}

document.addEventListener('click',e=>{
  const el=e.target.closest('[data-act],[data-pick]')
  if(!el||el.disabled)return
  if(el.dataset.pick){
    const [r,c]=el.dataset.pick.split(':').map(Number)
    enqueue(()=>selectCab(r,c))
  }else enqueue(()=>action(...el.dataset.act.split(':')))
})
document.addEventListener('change',e=>{
  const el=e.target,{price}=el.dataset,bind=el.hasAttribute('data-series')?'cab.family':el.dataset.bind
  if(!bind&&price==null)return
  if(!el.checkValidity()){el.reportValidity();notify(el.validationMessage,true);render();return}
  const numeric=el.type==='number'||bind==='row.voltage'
  const value=numeric?(el.value===''?null:Number(el.value)):el.value.trim()
  enqueue(()=>change((q,r,c)=>{
    if(price!=null){
      const it=a.items[Number(price)]
      const owner=it.row==null?q.transformer:it.cabinet==null?q.rows[it.row]:q.rows[it.row].cabinets[it.cabinet]
      if(it.extra!=null)owner.extras[it.extra].price=value
      else if(it.feed!=null)owner.feeds[it.feed].prices[it.part]=value
      else owner.prices[it.part]=value
      return
    }
    const [target,k,part]=bind.split('.'), obj={cab:c,row:r,t:q.transformer}[target]
    if(k==='role'&&value!==c.role){
      if((c.feeds||c.current||Object.keys(c.prices).length||Object.keys(c.specs).length)&&
          !confirm('更改柜型将清空本柜的设备型号、电流与报价。继续吗？'))throw Error('保留原柜型')
      c.qty=1;c.specs={};c.prices={};c.current=null;delete c.feeds
    }
    if(k==='qty'&&c.feeds){
      if(value<c.qty&&!confirm('减少回路会删除末尾回路的明细和单价。继续吗？'))throw Error('已保留原回路')
      c.feeds=Array.from({length:value},(_,i)=>c.feeds[i]||newFeed(c,i))
    }
    if(k==='family'&&target==='cab'){
      setSeries([c],value)
      if(Object.keys(c.prices).length||Object.keys(c.specs).length)notify('已保留本柜的型号与单价，请按新系列核对')
      return
    }
    if(k==='family'&&target==='row'){
      // 旧工程中未指定系列的柜位先记住原系列，避免随新增默认值改变。
      for(const unit of r.cabinets)unit.family??=r.family
    }
    if(part)obj[k][part]=value
    else obj[k]=value
  }))
})
$('#import').onchange=e=>{
  const file=e.target.files[0];e.target.value=''
  if(!file)return
  enqueue(async()=>{
    if(file.size>2*1024*1024)throw Error('工程文件请控制在 2 MB 以内')
    const q=JSON.parse(await file.text())
    q.id=freshId()
    const result=await call('analyze',{p:q})
    if(checkLeave())install({p:q,analysis:result},true)
  })
}
document.addEventListener('keydown',e=>{
  if(dialog.open)return
  if(e.target.dataset.price!=null&&['Tab','Enter'].includes(e.key)){
    const next=$(`[data-price="${Number(e.target.dataset.price)+(e.shiftKey?-1:1)}"]`)
    if(next){e.preventDefault();next.focus();next.select()}
    else if(e.key==='Enter')e.target.blur()
    return
  }
  if(e.key==='Enter'&&e.target.dataset.pick)e.target.dispatchEvent(new MouseEvent('click',{bubbles:true}))
  if(!e.ctrlKey&&!e.metaKey)return
  const key=e.key.toLowerCase()
  if(key==='s'){e.preventDefault();document.activeElement.blur();enqueue(()=>action('save'))}
  if(key==='z'&&!e.target.matches('input,select')){e.preventDefault();enqueue(()=>action(e.shiftKey?'redo':'undo'))}
})
window.addEventListener('beforeunload',e=>{if(dirty||pending){e.preventDefault();e.returnValue=true}})
let resizeTimer
window.addEventListener('resize',()=>{
  clearTimeout(resizeTimer);resizeTimer=setTimeout(()=>{if(p&&['primary','front','secondary'].includes(mode))renderStage()},100)
})
const param=new URLSearchParams(location.search), family=param.get('family')
enqueue(async()=>{
  const box=param.get('layout')==='box'
  const chosen=Object.hasOwn(lib.families,family)?family:box?'KYN28A-12':'GGD'
  install(await call('new',{family:chosen,layout:box?'box':'single'}))
  const kind=param.get('preset')
  if(['low','high','box'].includes(kind)){
    newDialog(kind)
    const fields=dialog.querySelector('form').elements
    for(const key of ['highFamily','lowFamily','hv','lv','layout']){
      const field=fields.namedItem(key)
      if(field&&Array.from(field.options).some(o=>!o.disabled&&o.value===param.get(key))){
        field.value=param.get(key)
        field.onchange?.()
      }
    }
    if(/^(?:[1-9]|1[0-2])$/.test(param.get('feeders')))fields.feeders.value=param.get('feeders')
    $('#error').textContent='模板中未识别的字段采用示例值，请逐项核对后再生成。'
  }
})
