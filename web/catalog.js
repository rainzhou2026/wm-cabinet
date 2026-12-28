import {esc,icon,options} from './ui.js'
import {source,product,brandParts,sharedParts,faceSource} from './appearance.js'
import {thumbnail} from './drawing.js'

function credit(item){
  const license=item.license
  const cc=license.match(/^CC (BY(?:-SA)?) (\d\.\d)$/)
  const licenseUrl=cc?'https://creativecommons.org/licenses/'+cc[1].toLowerCase()+'/'+cc[2]+'/':
    license==='GPL-3.0'?'./products/ESPHome-GPL-3.0.txt':license==='CC0'?'https://creativecommons.org/publicdomain/zero/1.0/':''
  const url=(href,title)=>'<a href="'+esc(href)+'" target="_blank" rel="noopener noreferrer">'+esc(title)+'</a>'
  return '<small class="credit">'+esc(item.view)+' · '+esc(item.author)+' · '+(licenseUrl?url(licenseUrl,license):esc(license))+
      (item.panes?' · 正面投影':item.crop?' · 局部取景':'')+'　'+url(item.url,'图片出处')+(item.doc?'　'+url(item.doc,'产品资料'):'')+'</small>'
}
export function partDetail(d){
  const item=product(d)
  if(!item)return ''
  if(item.localKey)return archive(d,item,false)
  const roles=d.pins.map(t=>'<span title="'+esc(t.role)+'">'+esc(t.no)+'</span>').join('')
  return '<div class="catalog-detail"><strong>'+esc(d.brand)+'　'+esc(d.model)+'</strong>'+
    (d.order?'　'+esc(d.order):'')+'<p>'+esc(d.name)+' · '+esc(d.mount)+' · '+item.dimensionSource+' '+[d.w,d.h,d.d].join(' × ')+' mm</p>'+
    (item.electrical?'<p>'+esc(item.electrical)+'</p>':'')+
    (d.passive?'<p>无电气接点</p>':d.pins.length?'<p>已定义 '+d.pins.length+' 个接点，位置为示意。重复标记用顺序后缀区分，端子容量待核。</p><div class="pin-tags">'+roles+'</div>':'<div class="notice">尚未建端子，放置后可按手册逐个或成排录入。</div>')+
    (item.common?'<p>六孔共电位。正视上排从左到右 1–3，下排 4–6，编号由工程指定。</p>':'')+credit(item)+'</div>'
}
export function catalogPanel(p,s){
  const groups=new Map(),brands=new Set(),categories=new Set()
  const norm=str=>str.toLowerCase().replace(/[\s\-_./]+/g,'')
  const terms=s.query.toLowerCase().trim().replace(/(西门子|siemens|simatic)/g,' $1 ').split(/\s+/).map(norm)
  let n=0
  const learned=brandParts.filter(d=>product(d)?.localKey).length+sharedParts.length
  if(s.onlyImported)sharedParts.forEach((d,index)=>{
    const group='我的器件 · 跨工程'
    if(d.brand)brands.add(d.brand)
    categories.add(group)
    if(s.brand&&d.brand!==s.brand||s.category&&s.category!==group)return
    const label=[d.name,d.brand,d.model,d.order].join(' ')
    if(!terms.every(t=>norm(label).includes(t)))return
    const id=p.library.length+brandParts.length+index
    if(!groups.has(group))groups.set(group,[])
    groups.get(group).push(`<button class="part-row shared-item" data-part="${id}" data-act="add:${id}" draggable="true" title="${esc(label)}">
      <div class="preview">${thumbnail(d)}</div><div><b>${esc(d.name)}</b><small>${esc(d.model||d.order)} · ${d.pins.length} 接点</small></div></button>`)
    n++
  })
  brandParts.forEach((d,index)=>{
    const item=product(d)
    brands.add(d.brand);categories.add(item.group)
    if(s.brand&&d.brand!==s.brand||s.category&&item.group!==s.category)return
    if(s.onlyImported&&!item.localKey)return
    const label=[d.brand,d.name,d.model,d.order,item.group,...(item.aliases||[])].join(' ')
    if(!terms.every(t=>norm(label).includes(t)))return
    const id=p.library.length+index
    const card='<div class="catalog-item"><button class="part-row" data-part="'+id+'" data-act="add:'+id+'" draggable="true" title="'+esc(label)+' · 点击添加或拖至安装面">'+
      '<div class="preview">'+thumbnail(d)+'</div><div><b>'+esc(d.name)+'</b><small>'+esc(d.brand.split(' ')[0])+' · '+(d.pins.length?d.pins.length+' 接点':'待建端子')+'</small><strong>'+esc(d.model)+'</strong></div></button>'+
      '<button class="inspect-photo" title="查看 '+esc(d.model)+' 大图与来源" aria-label="查看 '+esc(d.model)+' 大图与来源" data-act="product:'+id+'">'+icon('Eye',15)+'</button></div>'
    if(!groups.has(item.group))groups.set(item.group,[])
    groups.get(item.group).push(card)
    n++
  })
  const filters=(key,title,opts)=>'<select aria-label="'+title+'" data-filter="'+key+'">'+options(Object.fromEntries([['',title],...[...opts].map(v=>[v,v])]),s[key])+'</select>'
  let html='<div class="catalog-filter">'+filters('brand','全部品牌',brands)+filters('category','全部类别',categories)+'</div>'
  html+=`<div class="oem-actions"><button class="outline" data-act="oem">${icon('Search',13)}原厂查型</button>
    <button class="${s.onlyImported?'on':''}" data-act="only-imported" aria-pressed="${!!s.onlyImported}">已入库 ${learned}</button></div>
    <button class="outline wide" data-act="siemens-parts">${icon('Plus',14)}西门子 PLC 入库</button>
    <div class="catalog-count">${n} 款器件 · 拖入或点击添加</div>`
  for(const [key,rows] of groups)html+='<details open><summary>'+icon('ChevronDown',14)+esc(key)+'<small>'+rows.length+'</small></summary>'+rows.join('')+'</details>'
  return html+(n?'':'<div class="empty">没有匹配的品牌器件</div>')
}
export function productView(d){
  if(product(d)?.localKey)return archive(d,product(d),true)
  const src=source(d)
  return (src?'<img class="photo-view" src="'+esc(src)+'" alt="'+esc(d.model)+'">':'')+(product(d)?.connectorViews||[]).map(v=>'<p>'+esc(v.name)+'</p><img class="photo-view" src="./products/'+esc(v.image)+'" alt="'+esc(v.name)+'">').join('')+partDetail(d)
}

const at=(x,y)=>`left:${x}px;top:${y}px`
function marker(t,x,y,label,cls=''){
  const title=esc(t.no+' · '+t.role)
  return `<button type="button" class="oem-pin ${cls}" style="${at(x,y)}" data-oem-pin="${esc(t.no)}" title="${title}" aria-label="${title}"><span>${esc(label)}</span></button>`
}

function plcView(d,src){
  const k=414/d.h,groups=new Map()
  for(const t of d.pins){
    const [group]=t.no.split('.')
    if(!groups.has(group))groups.set(group,[])
    groups.get(group).push(t)
  }
  // 端盖闭合的原图上叠加开盖后的端子中心，分组显示接插件名和孔号。
  const rows=Array.from(groups,([name,pins])=>{
    const xs=pins.map(t=>t.x*k),x=Math.min(...xs),y=pins[0].y*k
    return `<strong style="${at(x-8,y+(y<207?-30:12))};width:${Math.max(...xs)-x+16}px">${esc(name)}</strong>`+
      pins.map(t=>marker(t,t.x*k,t.y*k,t.no.split('.')[1])).join('')
  }).join('')
  return `<figure><div class="oem-map oem-plc" style="width:${d.w*k}px;height:${d.h*k}px">
    ${src?`<img src="${esc(src)}" alt="PLC 闭盖正视图">`:''}${rows}
    </div><figcaption>开盖端子位置 · 叠加在闭盖照片上</figcaption></figure>`
}

function servoView(d,src,cn1){
  // 放大同一张正视图的局部，三个交错列均使用库内坐标，不按针号重排。
  const xs=cn1.map(t=>t.x),ys=cn1.map(t=>t.y)
  const x=Math.min(...xs)-2.2,y=Math.min(...ys)-2.2
  const w=Math.max(...xs)-x+2.2,h=Math.max(...ys)-y+2.2
  const k=414/d.h,z=414/h
  const rest=d.pins.filter(t=>!cn1.includes(t))
  const image=(scale,x=0,y=0)=>src?`<img src="${esc(src)}" alt="" style="width:${d.w*scale}px;height:${d.h*scale}px;${at(-x*scale,-y*scale)}">`:''
  return `<figure><div class="oem-map oem-drive" style="width:${d.w*k}px;height:${d.h*k}px">
    ${image(k)}
    <strong style="${at(x*k,y*k)};width:${w*k}px;height:${h*k}px"><span>CN1</span></strong>
    ${rest.map((t,i)=>marker(t,t.x*k,t.y*k,t.no,i%2?'right':'left')).join('')}
    </div><figcaption>驱动器正面</figcaption></figure>
    <figure><div class="oem-map oem-cn1" style="width:${w*z}px;height:${h*z}px">
    ${image(z,x,y)}${cn1.map(t=>marker(t,(t.x-x)*z,(t.y-y)*z,t.no.slice(4))).join('')}
    </div><figcaption>CN1 母座正面 · ${cn1.length} 针</figcaption></figure>`
}

function pinTable(pins,linked){
  return `<table><thead><tr><th>接点</th><th>功能</th><th>X / mm</th><th>Y / mm</th></tr></thead><tbody>
    ${pins.map(t=>`<tr${linked?` data-oem-pin="${esc(t.no)}"`:''}><td>${linked?`<button type="button">${esc(t.no)}</button>`:esc(t.no)}</td><td>${esc(t.role)}</td><td>${t.x}</td><td>${t.y}</td></tr>`).join('')}
    </tbody></table>`
}

document.addEventListener('click',e=>{
  const target=e.target.closest('[data-oem-pin]')
  if(!target)return
  const layout=target.closest('.oem-pinout')
  for(const el of layout.querySelectorAll('[data-oem-pin]')){
    const active=el.dataset.oemPin===target.dataset.oemPin
    el.classList.toggle('selected',active)
    if(active&&el!==target)el.scrollIntoView({block:'nearest',inline:'nearest'})
  }
})

function archive(d,item,visual){
  const face=faceSource(d),src=source(d)
  const power=item.profile==='dc-supply'
  const plc=item.interface==='s7-1200-dc-dc-dc',motor=item.profile==='motor'
  const cn1=item.profile==='servo'?d.pins.filter(t=>/^CN1:\d+$/.test(t.no)):[]
  const map=visual&&(plc?plcView(d,src):cn1.length?servoView(d,src,cn1):'')
  const pins=cn1.length?[...cn1.sort((a,b)=>Number(a.no.slice(4))-Number(b.no.slice(4))),...d.pins.filter(t=>!cn1.includes(t))]:d.pins
  // 电机斜视图只能识别插头分区，针脚定义保留在接点表中。
  const marks=motor?d.pins.filter(t=>t.no==='ENC'||t.no==='U').map(t=>t.no==='U'?{...t,no:'动力插头'}:t):d.pins
  const zoom=power?Math.min(224/d.w,320/d.h):Math.min(165/d.w,194/d.h)
  const view=visual&&!map?`<div class="oem-views">
    ${face?`<figure><img class="oem-front" src="${esc(face)}" alt="门外操作面"><figcaption>门外操作面</figcaption></figure>`:''}
    <figure><div class="oem-plane${power?' oem-supply':''}" style="width:${d.w*zoom}px;height:${d.h*zoom}px">
      ${src?`<img src="${esc(src)}" alt="接线正视图">`:'照片不可用'}
      ${marks.map(t=>`<i class="${t.y<d.h/2?'upper':'lower'}" style="left:${t.x/d.w*100}%;top:${t.y/d.h*100}%"><b>${esc(t.no)}</b></i>`).join('')}
    </div><figcaption>${face?'门内接线面':motor?'线束接口位置 · 斜视图':'接线正视图'}</figcaption></figure></div>`:''
  const links=plc?[['技术数据',item.url],['接线图',item.doc],['开盖正视图',item.dimensionUrl],['原厂照片',item.imageUrl]]:
    cn1.length?[['硬件手册',item.doc],[item.imageArchive?'原厂 EPLAN 包':'原厂样本',item.imageUrl]]:motor?[['原厂样本',item.doc],['电机外形图',item.dimensionUrl]]:
    [['原厂规格',item.doc],[item.profile==='feed-through'?'原厂数据表':'安装手册',item.manual],['尺寸图',item.dimensionUrl],['接线原图',item.imageUrl||item.url],['门外原图',item.faceUrl]]
  return `<div class="oem-record">${view}
    <div class="row wrap"><b>${esc(item.order)}</b>${item.model!==item.order?esc(item.model):''}<span class="badge">原厂入库 · ${esc(item.collected)}</span></div>
    <p>${esc(item.brand)} · ${esc(d.name)}</p>
    ${map?`<div class="oem-pinout"><div class="oem-views">${map}</div><div class="oem-list">${pinTable(pins,true)}</div></div>
      <small>点击图中针号或表格行可相互定位。坐标从接线面左上角向右、向下量取。</small>`:''}
    <p><strong>${d.w} × ${d.h} × ${d.d} mm</strong>　${esc(d.mount)}<br>${esc(item.dimensionSource)}</p>
    ${visual&&!map?`${pinTable(pins,false)}<small>以接线面左上为原点，向右、向下为正。坐标用于图上落线。</small>`:''}
    <p>${esc(item.electrical)}</p>
    <div class="row wrap">${links.filter(([,u])=>u&&/^https:\/\//.test(u)).map(([label,url])=>`<a href="${esc(url)}" target="_blank" rel="noopener noreferrer">${label}${icon('ArrowUpRight',12)}</a>`).join('')}</div>
    <small>${esc(item.author)} · ${esc(item.view)}</small></div>`
}

export function openRecord(key){
  const d=brandParts.find(v=>v.catalogId===key)
  if(!d)return
  const dialog=document.createElement('dialog')
  dialog.setAttribute('aria-label','原厂器件档案')
  dialog.innerHTML=`<div class="modalhead"><h2>原厂器件档案</h2><button aria-label="关闭">${icon('X')}</button></div>
    <div class="modalbody">${productView(d)}</div>`
  dialog.querySelector('button').onclick=()=>dialog.close()
  dialog.onkeydown=e=>e.stopPropagation()
  dialog.onclose=()=>dialog.remove()
  document.body.append(dialog)
  dialog.showModal()
}
