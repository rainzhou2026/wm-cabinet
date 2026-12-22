import {esc,icon,field as f} from './ui.js'

const link=(url,title='核对依据')=>/^https:\/\//i.test(url||'')?
  `<a href="${esc(url)}" target="_blank" rel="noopener noreferrer">${esc(title)}${icon('ArrowUpRight',13)}</a>`:''

function evidence(item){
  const docs=link(item.source)+(item.doc!==item.source?link(item.doc,'产品资料'):'')+link(item.drawing,'尺寸图')
  return `<div class="audit-detail">${esc(item.detail)}<p>${esc(item.method)}</p>${item.view?'<p>'+esc(item.view)+'</p>':''}${docs}</div>`
}

export function auditSummary(audit){
  if(!audit)return ''
  const {models=[],devices={},wires={}}=audit
  const n=Object.keys(devices).length,m=Object.keys(wires).length
  if(!n&&!m&&!models.length)return ''
  const rows=models.map(item=>`<details class="audit-model">
    <summary>${icon('ChevronDown',13)}${esc(item.model||item.order)}<small>× ${esc(item.count)}</small></summary>
    ${item.order&&item.order!==item.model?`<small>${esc(item.order)}</small>`:''}
    ${evidence(item)}</details>`).join('')
  return `<section class="audit-summary"><h4>${icon('CheckCheck')}自动匹配</h4>
    <div>器件 ${n} 件 · 导线 ${m} 根</div>
    ${rows?`<details><summary>${icon('ChevronDown',14)}按型号复用核对依据<small>${models.length} 种</small></summary>${rows}</details>`:''}</section>`
}

const measurement=record=>Number.isFinite(record?.value)?record.value+' mm · ':''
export function siteCard(p,site,conflict){
  const old=p.siteChecks?.[site.key]
  const text=site.done?measurement(site.value==null?old:site)+(site.note||old?.note||'已填写实测值'):measurement(site)+site.detail
  const label=p.status==='正式'?'查看':site.done?'修改记录':old?'重新核对':'记录'
  return `<button class="site-card${site.done?' done':''}" data-act="site:${esc(encodeURIComponent(site.key))}">
    <span>${conflict?'<span class="badge red">冲突</span>':icon(site.done?'CircleCheck':'CircleDot',15)}<b>${esc(conflict?.reason||site.title)}</b><span>${label}</span></span>
    <small>${esc(text)}</small></button>`
}
export function sitePanel(p,sites=[],conflicts=[]){
  if(!sites.length)return ''
  const n=sites.filter(t=>t.done).length
  const byKey=new Map(conflicts.filter(i=>i.site).map(i=>[i.site,i]))
  const sorted=[...sites].sort((a,b)=>byKey.has(b.key)-byKey.has(a.key))
  return `<section class="site-list"><h4>现场核对 · 剩余 ${sites.length-n} 项<small>已核对 ${n} / ${sites.length}</small></h4>
    ${sorted.map(site=>siteCard(p,site,byKey.get(site.key))).join('')}</section>`
}

export function deviceEvidence(item,pattern){
  let html=item?evidence(item):''
  if(pattern){
    const slots=pattern.slots||[]
    const rows=slots.map(t=>`<div>${esc(t.x)}，${esc(t.y)}　${esc(t.length)} × ${esc(t.width)}</div>`).join('')
    html+=`<div class="audit-detail"><div>成品长 ${esc(pattern.cut)} mm${link(pattern.drawing,'尺寸图')}</div>
      ${esc(pattern.detail)}${rows?`<details><summary>${icon('ChevronDown',14)}完整槽 ${slots.length} 个</summary>
      <small>安装面槽心 X，Y　长 × 宽 · mm</small>${rows}</details>`:''}</div>`
  }
  return html
}

export function wireEvidence(audit,w,pins){
  const item=audit.wires[w.id]
  return `<div class="audit-detail">${esc(item.detail)}</div>`+[w.from,w.to].map((id,i)=>{
    const end=pins.get(id)
    const label=end?.label||'端子缺失',text=item.ends[i],prefix=label+' · '
    return `<div class="audit-detail"><div>${esc(label)}${link(audit.devices?.[end?.d.id]?.source)}</div>${esc(text.startsWith(prefix)?text.slice(prefix.length):text)}</div>`
  }).join('')
}

export function editSite(p,site,{modal,dialog,begin,commit}){
  const {key,token,kind,title,detail,wireIds=[]}=site
  const old=p.siteChecks?.[key]
  const data=old?.token===token?old:{value:site.value}
  const label=kind==='cable'?'柜外段实测长度（含弯曲余量）mm':kind==='thickness'?'实测门厚 mm':''
  const wires=kind==='cable'?p.wires.filter(w=>wireIds.includes(w.id)):[]
  const info=`<p>${esc(detail)}</p>`+(wires.length?`<p>关联线号　${esc(wires.map(w=>w.no).join('、'))}</p>`:'')
  if(p.status==='正式')return modal(title,info+`<p>${esc(old?measurement(old)+old.note:'尚无记录')}</p><small>正式版只读</small>`)
  const body=info+(old&&old.token!==token?`<p class="notice">请重新核对。原记录　${esc(measurement(old)+old.note)}</p>`:'')+
    (label?f(data,'value',label,'number',{required:true,min:kind==='cable'?0.01:0.001}):'')+
    f(data,'note','现场核对记录','text',{required:true,hint:'填写实测结果或核对情况'})
  modal(title,body,async({note,value=null},action)=>{
    const clear=action==='clear'
    if(!clear&&!note)throw Error('请填写现场核对记录')
    if(!clear&&note.length>2048)throw Error('现场记录限 2048 字')
    if(!clear&&label&&!(value>0&&value<=1000000))throw Error('实测值须大于零且不超过 1,000,000 mm')
    const prev=begin()
    if(clear)delete p.siteChecks[key]
    else p.siteChecks={...p.siteChecks,[key]:{token,note,value}}
    for(const w of wires)if(!clear||w.fieldLength===old.value)w.fieldLength=clear?null:value
    await commit(prev,clear?'已清除本项记录':'已记录现场核对结果')
  },'保存记录',()=>{
    // 保留“保存记录”为回车键的默认提交操作。
    if(old)dialog.querySelector('.modalfoot').insertAdjacentHTML('beforeend',
      '<button type="submit" class="danger site-clear" value="clear" formnovalidate>清除本项</button>')
  })
}
