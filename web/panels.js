import {esc,icon,button as b,field as f} from './ui.js'
import {faces,colors,pinMap} from './model.js'
import {thumbnail} from './drawing.js'
import {source,product,sharedParts,brandParts} from './appearance.js'
import {catalogPanel} from './catalog.js'
import {auditSummary,sitePanel,siteCard,deviceEvidence,wireEvidence} from './audit.js'
export const group=(title,body,side='')=>`<section class="group"><h4>${title}${side}</h4>${body}</section>`
export const grid=(html,n=2)=>`<div class="grid g${n}">${html}</div>`
const num=(o,k,l,extra={})=>f(o,k,l,'number',extra)
const txt=(o,k,l)=>f(o,k,l)
const many=(o,pairs,func=txt)=>pairs.map(([k,l])=>func(o,k,l)).join('')
const fact=(key,val)=>`<div class="fact"><span>${esc(key)}</span><b>${esc(val)}</b></div>`
const idName=(p,id)=>p.devices.find(d=>d.id===id)?.tag||p.wires.find(w=>w.id===id)?.no||p.cabinet
const badge=(s,cls='')=>`<span class="badge ${cls}">${esc(s)}</span>`
export function library(p,s){
  if(s.left==='catalog')return catalogPanel(p,s)
  let html=''
  const match=d=>[d.tag,d.kind,d.name,d.order,d.model,d.brand,d.supplier].join(' ').toLowerCase().includes(s.query.toLowerCase())
  if(s.left==='library'){
    const shared=sharedParts.map((d,i)=>{
      if(!match(d))return ''
      const n=p.library.length+brandParts.length+i
      return `<button class="part-row shared-item" draggable="true" data-part="${n}" data-act="add:${n}" title="${esc([d.name,d.model,d.order,d.specs].filter(Boolean).join(' · '))}"><div class="preview">${thumbnail(d)}</div><div><b>${esc(d.name)}</b><small>${esc(d.model||d.order)} · ${d.w} × ${d.h} × ${d.d} mm</small></div>${icon('GripVertical',15)}</button>`
    }).filter(Boolean)
    if(shared.length)html+=`<details open><summary>${icon('ChevronDown',14)}我的器件 · 跨工程<small>${shared.length}</small></summary>${shared.join('')}</details>`
    const groups={'电气元件':[],'安装与走线':[],'现场设备':[],'自建器件':[]}
    p.library.forEach((d,i)=>{
      if(!match(d))return
      const key=d.kind==='custom'||d.user?'自建器件':d.face==='field'?'现场设备':['rail','duct'].includes(d.kind)?'安装与走线':'电气元件'
      const name=d.kind==='duct'?(d.w>d.h?'水平线槽':'垂直线槽'):d.name
      groups[key].push(`<button class="part-row" draggable="true" data-part="${i}" data-act="add:${i}" title="点击添加或拖至安装面 · ${esc(d.model)}"><div class="preview">${thumbnail(d)}</div><div><b>${esc(name)}</b><small>${esc(d.w)} × ${esc(d.h)} × ${esc(d.d)} mm</small></div>${icon('GripVertical',15)}</button>`)
    })
    for(const [title,items] of Object.entries(groups))if(items.length)html+=`<details open><summary>${icon('ChevronDown',14)}${title}<small>${items.length}</small></summary>${items.join('')}</details>`
  }else{
    for(const [key,label] of Object.entries(faces)){
      const rows=p.devices.filter(d=>d.face===key&&match(d))
      if(rows.length)html+=`<details open><summary>${icon('ChevronDown',14)}${label}<small>${rows.length}</small></summary>${rows.map(d=>b('select:'+d.id,d.kind==='duct'?'Rows3':'Box',d.tag+'  '+d.name,'','tree '+(d.id===s.id?'on':''))).join('')}</details>`
    }
    const wires=p.wires.filter(w=>(w.no+w.signal).toLowerCase().includes(s.query.toLowerCase()))
    if(wires.length)html+=`<details open><summary>${icon('ChevronDown',14)}导线<small>${wires.length}</small></summary>${wires.map(w=>b('select:'+w.id,'Cable',w.no+'  '+w.signal,'','tree '+(w.id===s.id?'on':''))).join('')}</details>`
  }
  return html||'<div class="empty">没有匹配的对象</div>'
}
export function surfaceFields(p,fresh=false){
  const required={min:1,required:true}
  const mode=p.door.mode||'single'
  return group('安装板 · mm',grid(num(p,'panel.w','安装板宽',required)+num(p,'panel.h','安装板高',required)))+
    group('柜门与柜深 · mm',`<div class="door-settings">${
      grid(f({door:{mode}},'door.mode','开门方式',{single:'单开门',double:'双开门'})+
      num(p,'depth','柜深',required)+num(p,'door.w','柜门总宽',required)+num(p,'door.h','柜门高度',required))}
      <div class="door-pair" ${mode==='double'?'':'hidden'}>
        ${grid(num(p,'door.split','左门宽',{min:.01,hint:'留空均分'})+'<label class="field"><span>右门宽</span><output class="door-width"></output></label>')}
        <div class="door-preview"><span>左门</span><span>右门</span></div>
      </div><p class="note">门和安装板尺寸独立，关门时按中心对齐。双开门按闭合正视图定位，左上角为原点。</p></div>`)+
    (fresh?'':group('过门与进线 · mm',grid(many(p,[['hinge.length','跨接长度'],['hinge.y','过门点 Y']],num))+
      `<div class="door-right" ${mode==='double'?'':'hidden'}>${grid(num(p,'hinge.rightLength','右门跨接长度',{hint:'同左门'})+num(p,'hinge.rightY','右门过门点 Y',{hint:'同左门'}))}</div>`+
      grid(many(p,[['entry.x','进线口 X'],['entry.y','进线口 Y']],num))))
}
export function refreshDoorFields(host){
  const get=k=>host.querySelector('[data-key="door.'+k+'"]')
  if(!get('mode'))return
  const pair=get('mode').value==='double',w=get('w').valueAsNumber
  const split=get('split'),left=split.value===''?w/2:split.valueAsNumber
  host.querySelectorAll('.door-pair,.door-right').forEach(n=>n.hidden=!pair)
  const valid=w>left&&left>0
  split.setCustomValidity(pair&&!valid?'左门宽须小于柜门总宽且大于零':'')
  host.querySelector('.door-width').textContent=valid?String(+(w-left).toFixed(3)):'请检查总宽'
  split.placeholder=valid?'均分 '+ +(w/2).toFixed(3):'留空均分'
  host.querySelector('.door-preview').style.gridTemplateColumns=valid?left+'fr '+(w-left)+'fr':'1fr 1fr'
}
export function projectFields(p){
  return group('工程信息',f(p,'title','工程名称')+grid(f(p,'number','项目号')+f(p,'cabinet','柜号'))+grid(f(p,'date','编制日期','date')+f(p,'reviewer','电气负责人')))+
    surfaceFields(p)+
    group('回路规则',(p.rules.connections?'<small>按选型时记录的实际器件和端子对检查回路</small>':grid(f(p,'rules.models.0','端子排型号')+f(p,'rules.models.1','指示灯型号')))+f(p,'rules.numbering','线号规则',['独立编号','同电位共号']))
}
function issuePanel(p,a) {
  const sites=a.audit?.sites||[],siteKeys=new Set(sites.map(t=>t.key))
  const conflicts=a.issues.filter(i=>i.level==='冲突'),pending=a.issues.filter(i=>i.level!=='冲突'&&!siteKeys.has(i.site))
  const siteConflicts=conflicts.filter(i=>siteKeys.has(i.site))
  const groups=new Map()
  for(const i of pending){
    const key=i.reason.startsWith('未接待核')?'未接端子':i.reason
    if(!groups.has(key))groups.set(key,[])
    groups.get(key).push(i)
  }
  const item=i=>`<button class="issue" data-act="select:${esc(i.id)}"><div>${badge(i.level,i.level==='冲突'?'red':'amber')} <b>${esc(idName(p,i.id))}</b></div><span>${esc(i.reason)}</span><small>${esc(i.basis)}</small></button>`
  const status=!p.devices.length?'等待布置器件':conflicts.length?'发现 '+conflicts.length+' 项冲突':'结构校验通过'
  return `<div class="summary ${conflicts.length?'has-conflict':''}">${icon(conflicts.length?'TriangleAlert':'CircleCheck',20)}<div><strong>${status}</strong><small>${p.devices.length} 个对象 · ${p.wires.length} 根线 · ${conflicts.length} 项冲突 · ${a.issues.length-conflicts.length} 项待核实或建议</small></div></div>`+
    conflicts.filter(i=>!siteKeys.has(i.site)).map(item).join('')+
    auditSummary(a.audit)+
    (a.template?b('template','Workflow','回路模板 · 已匹配 '+a.template.filter(r=>r.status==='保留').length+' / '+a.template.length,'','outline wide'):'')+
    (pending.length?`<div class="review-note">待核实与建议 · ${pending.length} 项<small>展开后点击对象查看参数和依据。</small></div>`:'')+
    [...groups].map(([k,rows])=>`<details class="issue-group"><summary>${icon('ChevronDown',13)}${esc(k)}<small>${rows.length}</small></summary>${rows.map(item).join('')}</details>`).join('')+
    sitePanel(p,sites,siteConflicts)
}
function pinPanel(p,d,s) {
  const map=pinMap(p)
  const used=d.pins.filter(t=>p.wires.some(w=>[w.from,w.to].includes(t.id))).length
  return group('端子与接点',b('editpin:new','Plus','在器件图上添加端子','','primary wide')+
    b('pinrow','Plus','批量录入一排端子','','outline wide')+
    (d.pins.length?b('place-pins','Move','拖动端子位置','','outline wide')+b('connections','Cable','查看接线图 · 已接 '+used+' / '+d.pins.length,'','outline wide'):'')+d.pins.map((t,i)=>{
    const ws=p.wires.filter(w=>w.from===t.id||w.to===t.id)
    return `<div class="pinrow"><button class="pinbtn ${s.start===t.id?'on':''}" data-act="pin:${t.id}">${icon('CircleDot')}<b>${esc(t.no)}</b> ${esc(t.role||'未指定角色')}</button>${b('editpin:'+i,'Pencil','','编辑端子')}<small>${esc(t.layer)} 层 · ${esc(t.side)} · ${ws.length} / ${esc(t.capacity??'?')}</small>${ws.map(w=>b('select:'+w.id,'Cable',w.no+' → '+(map.get(w.from===t.id?w.to:w.from)?.label||'缺失'),'','link')).join('')}</div>`
  }).join(''))+
    '<p class="note">点击任意两个端子接线。跨面时可切换到柜门或现场，起点会保留。</p>'
}
export function deviceFields(d){
  return grid(f(d,'tag','位号')+f(d,'face','安装面',faces))+f(d,'name','器件名称')+grid(f(d,'model','型号')+f(d,'order','订货号')+f(d,'brand','品牌')+f(d,'supplier','供货方',['甲供','厂购','现场自备','待核实']))
}
function wirePanel(p,a,w){
  const r=a.routes[w.id],pin=pinMap(p),names=Object.fromEntries([...pin].map(([id,t])=>[id,t.detail+' · '+t.t.role]))
  const desc=id=>pin.get(id)?.label||'端子缺失'
  const end=(key,label)=>f(w,key,label,{'':'待处理 · 重新指定',...names},{disabled:w.locked})
  const ducts=p.devices.filter(d=>d.kind==='duct')
  const match=a.audit?.wires?.[w.id]
  const bundle=a.audit?.bundles?.[w.cable]
  const sites=a.audit?.sites?.filter(t=>t.id===w.id||t.wireIds?.includes(w.id))||[]
  return `<div class="identity"><div class="preview">${icon('Cable',24)}</div><div><h3>${esc(w.no)} ${badge(r?.type||'导线')}</h3><small>${esc(desc(w.from))} → ${esc(desc(w.to))}</small></div></div>`+
  (match?group('端接工艺',wireEvidence(a.audit,w,pin),badge('自动匹配')):'')+
  sites.map(site=>siteCard(p,site,a.issues.find(i=>i.site===site.key&&i.level==='冲突'))).join('')+
  group('连接端点',end('from','起点')+end('to','终点'),b('lock',w.locked?'Lock':'LockOpen',w.locked?'已锁定':'锁定路线','','link'))+
  group('线长 · mm',fact('路径长',r?.length??'待测')+(match?.factory?fact('下料','预制线整根选购'):bundle?fact('整缆下料',bundle.cut):fact('下料长',r?.cut??'待测'))+(r?.reason?`<div class="notice">${esc(r.reason)}</div>`:'')+
    grid(num(w,'extraA','起点余量')+num(w,'extraB','终点余量')+(r?.type==='现场线'&&!sites.some(t=>t.kind==='cable')?num(w,'fieldLength','现场段实测'):'')+(r?.type==='过门线'?num(w,'slack','活动余量'):''))+
    (r?.type==='过门线'?f(w,'included','路径已含活动环','check'):'')+
    fact('经由',r?.path.map(id=>idName(p,id)).join(' → ')||'无')+
    `<div class="waypoints">${ducts.map(d=>b('via:'+d.id,'',d.tag,'按点击顺序添加或移除必经线槽',w.via.includes(d.id)?'on':'',w.locked)).join('')}</div><small>依次选择必经线槽中点</small>`)+
  group('接线信息',grid(f(w,'no','线号')+f(w,'signal','信号名')+f(w,'color','颜色','text',{list:'colors'})+num(w,'area','截面 mm²')+f(w,'outerDiameter','绝缘外径 mm','number',{min:.01,hint:'留空自动估算'})+many(w,[['material','线材'],['bundle','线束'],['cable','电缆号'],['core','芯号']]))+f(w,'stage','工序')+f(w,'note','端接说明')+(match?'':f(w,'confirmed','线材、路径及余量已核对','check'))+b('delete','Trash2','移除导线','','danger wide'))
}
export function inspector(p,a,s){
  const d=p.devices.find(d=>d.id===s.id),w=p.wires.find(w=>w.id===s.id)
  if(s.right==='issues') return issuePanel(p,a)
  if(s.right==='pins'){
    if(d)return pinPanel(p,d,s)
    return group('选择器件',p.devices.filter(d=>d.pins.length).map(d=>b('pins:'+d.id,'PlugZap',d.tag+' · '+d.name,'','tree')).join('')||'<small>尚未添加带端子的器件</small>')
  }
  if(w)return wirePanel(p,a,w)
  if(!d)return projectFields(p)
  const sites=a.audit?.sites?.filter(t=>t.id===d.id||t.objectIds?.includes(d.id))||[]
  const flags=a.issues.filter(i=>i.level==='冲突'&&(i.id===d.id||i.related?.includes(d.id)))
  const wires=p.wires.filter(w=>d.pins.some(t=>w.from===t.id||w.to===t.id)||a.routes[w.id]?.path.includes(d.id))
  const match=a.audit?.devices?.[d.id],pattern=a.audit?.patterns?.[d.id],boundary=a.audit?.boundaries?.includes(d.id)
  const status=match?badge('自动匹配'):boundary?badge('现场接口'):badge(d.confirmed?'已核对':'待核实',d.confirmed?'':'amber')
  return `<div class="identity"><button class="preview" data-act="photo" title="查看或更换器件照片">${thumbnail(d)}</button><div><h3>${esc(d.tag)} · ${esc(d.name)}</h3><small>${esc(d.model||'型号待核实')}</small><small>${esc(d.brand||'')}　${status}</small></div></div>`+
    flags.filter(i=>!sites.some(t=>t.key===i.site)).map(i=>`<div class="notice red">${esc(i.reason)}</div>`).join('')+
    '<div class="device-facts">'+fact('订货号',d.order||'待核实')+fact('外形 mm',[d.w,d.h,d.d].join(' × '))+fact('安装方式',d.mount||'待核实')+
      (d.pins.length?b('pins:'+d.id,'PlugZap','端子定义　'+d.pins.length+' 个','','link'):'')+'</div>'+
    (match||pattern?'<details class="device-evidence"><summary>'+icon('ChevronDown',14)+'资料与工艺</summary>'+deviceEvidence(match,pattern)+'</details>':'')+
    sitePanel(p,sites,flags)+
    (d.kind==='duct'?group('线槽网络',b('break','Unplug',d.disabled?'恢复线槽':'断开线槽','','outline wide')):'')+
    group('位置与尺寸',grid(num(d,'x','X',{min:-100000})+num(d,'y','Y',{min:-100000})+num(d,'w','宽 W')+num(d,'h','高 H')+num(d,'d','深 D')+f(d,'rotation','旋转',{0:'0°',90:'90°',180:'180°',270:'270°'}))+
      `<div class="row align">${b('align:left','AlignStartVertical','左对齐')}${b('align:x','AlignCenterVertical','水平居中')}${b('align:y','AlignCenterHorizontal','垂直居中')}</div>`,'<small>mm</small>')+
    (d.pins.length?group('接点核对',b('connections','Cable','查看器件接线图','','outline wide'),'<small>已接 '+d.pins.filter(t=>wires.some(w=>[w.from,w.to].includes(t.id))).length+' / '+d.pins.length+'</small>'):d.catalogId?group('接点核对',b('pins:'+d.id,'Plus','按手册录入接点','','outline wide'),'<small>尚未建端子</small>'):'')+
    group('关联导线',wires.length?wires.map(w=>`<button class="connection" data-act="select:${w.id}"><i style="background:${colors[w.color]||'#567383'}"></i><b>${esc(w.no)}</b><span>${esc(w.signal)}</span>${icon('ChevronRight',14)}</button>`).join(''):'<small>暂无连接</small>',b('pins:'+d.id,'','端子 '+d.pins.length,'','link'))+
    group('器件信息',deviceFields(d)+grid(f(d,'mount','安装方式')+f(d,'circuit','所属回路'))+(d.specs!==undefined?f(d,'specs','技术参数'):'')+f(d,'source','资料来源')+(match||boundary?'':f(d,'confirmed','器件及端子资料已核对','check')),b('replace','Replace','替换','','link'))+
    group('安装与模型',b('photo','Eye','查看或更换器件照片','','outline wide')+fact(pattern?'完整长槽':'孔位',(pattern?.slots.length??d.holes.length)+' 个')+fact('三维',d.modelFile?.endsWith('.stl')?'STL':'包络占位')+b('geometry','Ruler','孔位、开孔与宏','','outline wide')+b('collect','Library','存入工程器件库','','wide')+b('delete','Trash2','移除器件','','danger wide'))
}
function table(cols,rows){
  return `<table><thead><tr>${cols.map(k=>'<th>'+k+'</th>').join('')}</tr></thead><tbody>${rows.map(([act,cells,sel])=>`<tr ${act?'data-act="'+act+'"':''} class="${sel?'selected':''}">${cells.map(v=>'<td>'+esc(v??'待测')+'</td>').join('')}</tr>`).join('')}</tbody></table>`
}
export function sheet(p,a,s){
  const map=pinMap(p)
  if(s.drawer==='wires')return table(['线号','起点','终点','信号名','颜色','mm²','路径 mm','下料 mm','工序','线束'],p.wires.map(w=>{
    const r=a.routes[w.id]
    return ['select:'+w.id,[w.no,map.get(w.from)?.label||'缺失',map.get(w.to)?.label||'缺失',w.signal,w.color,w.area??(a.audit?.wires?.[w.id]?.factory?'整插头':''),r?.length,a.audit?.wires?.[w.id]?.factory?'预制线':a.audit?.bundles?.[w.cable]?'整缆 '+a.audit.bundles[w.cable].cut:r?.cut,w.stage,w.bundle],s.id===w.id]
  }))
  if(s.drawer==='changes')return !p.parent?'<div class="empty">另存新版本后，这里会列出与来源版本的差异。</div>':table(['对象','变更项','旧值 · '+esc(p.parent),'新值 · '+esc(p.revision)],a.changes.map(i=>['select:'+i.id,[i.label,i.field,i.old,i.new],s.id===i.id]))
  if(s.drawer==='feedback')return b('feedback:new','Plus','记录实装反馈','','link')+table(['对象','反馈内容','回填状态'],p.feedback.map((f,i)=>['feedback:'+i,[f.object,f.text,f.state]]))
  return ''
}
