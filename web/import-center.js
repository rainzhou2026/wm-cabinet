import {api,esc,icon,options,toast} from './ui.js'
import {pinMapEditor} from './pin-map.js'

const modes=[
  ['model','Search','联网搜索','从型号或关键词查找器件','联网查询已接入的厂家和供应商目录，同时匹配本机档案。填写品牌可让相关结果优先显示。'],
  ['photo','ScanLine','铭牌照片','识别铭牌文字','拍清品牌、型号和订货号。文字识别在本机完成，可对照原图修改结果。','jpg,jpeg,png,webp'],
  ['pdf','FileText','PDF 说明书','提取规格与端子','读取前 32 页文字，对其中最多 4 个图片页尝试本机识别。优先使用单一型号的规格书。','pdf'],
  ['step','Box','STEP 模型','从三维模型测量尺寸','读取实体包络，生成可旋转的三维网格。请核对安装方向和宽、高、深的对应关系。','step,stp'],
  ['cad','Ruler','CAD 图纸','提取轮廓与安装孔','请选择单一正视图，保留外形和圆孔并去掉图框。自动识别宽、高和候选圆孔，深度需要另填。','dwg,dxf'],
  ['edz','FileBox','EPLAN 部件包','读取 EDZ 部件与宏','解析未加密压缩包中的部件 XML，关联明确引用的 EMA 文件。无需启动 EPLAN。','edz'],
  ['excel','FileSpreadsheet','Excel 批量导入','从表格批量建库','读取首张匹配的器件表，最多 500 行。型号、订货号建议使用文本格式，端子号用逗号分隔。','xlsx,xls'],
  ['mine','Database','我的器件','本机共享器件库','可在不同工程中使用。修改共享器件不会覆盖已放置的工程实例。']
]
const types={custom:'通用器件',board:'控制板',terminal:'端子排',lamp:'指示灯',power:'电源',drive:'驱动器',motor:'电机',rail:'导轨',duct:'配线槽'}
const assetTitles={modelFile:'三维网格',macro:'原理图宏',macro3d:'图形宏',photoFile:'照片'}
const button=(id,label,ic='',css='outline')=>`<button type="button" class="${css}" data-ic="${id}">${ic?icon(ic):''}${label}</button>`
const identity=d=>[d.brand,d.model,d.order].map(s=>(s||'').replace(/\s/g,'').toUpperCase()).join('|')
const good=d=>!!(d.model?.trim()||d.order?.trim())&&['w','h','d'].every(k=>Number(d[k])>=.01&&Number(d[k])<=1e6)
const modesById=Object.fromEntries(modes.map(m=>[m[0],m]))
const errText=e=>e.message||String(e)
async function request(path,body,headers={}){
  const result=await fetch('/api/parts-'+path,{method:'POST',body,headers:{'X-Workbench':'local',...headers}})
  if(!result.ok)throw Error((await result.json()).error||'读取失败')
  return result
}

async function modelPreview(node,data){
  const [T,{STLLoader},{OrbitControls}]=await Promise.all([import('./vendor/three.module.min.js'),import('./vendor/STLLoader.js'),import('./vendor/OrbitControls.js')])
  if(!node.isConnected)return
  const mesh=new STLLoader().parse(data)
  mesh.center().computeBoundingSphere()
  const radius=mesh.boundingSphere.radius
  const scene=new T.Scene(),camera=new T.PerspectiveCamera(32,1,radius*.01,radius*20)
  const renderer=new T.WebGLRenderer({antialias:true,alpha:true})
  renderer.setPixelRatio(Math.min(2,devicePixelRatio))
  node.replaceChildren(renderer.domElement)
  const material=new T.MeshStandardMaterial({color:0x5a8d9c,roughness:.62,metalness:.11,side:T.DoubleSide})
  const body=new T.Mesh(mesh,material)
  scene.add(body,new T.HemisphereLight(0xffffff,0x98b0bd,1.6))
  const key=new T.DirectionalLight(0xffffff,2.3)
  key.position.set(2,4,3)
  scene.add(key)
  camera.position.set(2.6,1.9,3).multiplyScalar(radius)
  const controls=new OrbitControls(camera,renderer.domElement)
  const render=()=>renderer.render(scene,camera)
  const resize=new ResizeObserver(()=>{
    if(!node.clientHeight)return
    camera.aspect=node.clientWidth/node.clientHeight
    camera.updateProjectionMatrix()
    renderer.setSize(node.clientWidth,node.clientHeight)
    render()
  })
  resize.observe(node)
  controls.addEventListener('change',render)
  controls.update()
  return ()=>{resize.disconnect();controls.dispose();mesh.dispose();material.dispose();renderer.dispose()}
}

export async function openImportCenter(dialog,onLibrary,initialQuery=''){
  let mode='model',rows=[],token='',active=0,library=[],busy=false,dispose,version=0
  const q=sel=>dialog.querySelector(sel)
  const root=document.createElement('div')
  root.className='ic-wrap'
  root.innerHTML=`<div class="ic-title"><span>${icon('ScanLine',21)}</span><div><h2>智能元器件导入中心</h2><small>本机共享器件库</small></div>${button('close','','X','ic-close')}</div>
    <div class="ic-main"><nav class="ic-nav" aria-label="导入方式"></nav><div class="ic-stage"><div class="ic-scroll"></div>
    <div class="ic-error" role="alert" hidden></div><div class="ic-actions"></div></div></div>`
  dialog.replaceChildren(root)
  dialog.setAttribute('aria-label','智能元器件导入中心')
  q('.ic-close').setAttribute('aria-label','关闭')
  if(!dialog.open)dialog.showModal()
  const stage=q('.ic-scroll'),actions=q('.ic-actions'),error=q('.ic-error')
  const warn=message=>{error.textContent=message;error.hidden=!message}
  function dropPreview(){
    version++
    dispose?.()
    dispose=null
  }
  function reset(){
    dropPreview()
    if(token)api('parts-cancel',{token}).catch(()=>{})
    rows=[];token='';active=0
  }
  function alive(){return root.isConnected&&dialog.open}
  function setBusy(on,message){
    busy=on
    root.classList.toggle('ic-busy',on)
    root.setAttribute('aria-busy',String(on))
    if(on){
      warn('')
      root.querySelector('.ic-stage').insertAdjacentHTML('beforeend',`<div class="ic-loading" role="status"><i></i>${esc(message)}</div>`)
    }else root.querySelector('.ic-loading')?.remove()
  }
  async function run(message,fn){
    if(busy)return
    setBusy(true,message)
    try{await fn()}catch(e){warn(errText(e))}finally{setBusy(false)}
  }
  function nav(){
    q('.ic-nav').innerHTML='<strong>导入方式</strong>'+modes.map(([id,ic,label])=>
      `<button type="button" data-mode="${id}" class="${id===mode?'selected':''}" ${rows.length?'disabled':''}>${icon(ic,18)}<span>${label}</span>${id==='mine'?`<b>${library.length}</b>`:''}</button>`).join('')
  }
  function mine(query=''){
    const items=library.filter(d=>[d.name,d.model,d.order,d.brand].join(' ').toLowerCase().includes(query.trim().toLowerCase()))
    q('.ic-mine').innerHTML=items.map(d=>`<div><div><b>${esc(d.name)}</b><small>${esc([d.brand,d.model,d.order].filter(Boolean).join(' · '))}</small></div>
      <span>${d.pendingSize?'待补尺寸':[d.w,d.h,d.d].join(' × ')+' mm'}</span>${button('edit-'+d.id,d.pendingSize?'补齐资料':'编辑','PenLine')}</div>`).join('')||
      `<p>${library.length?'没有找到匹配的器件。':'尚无共享器件。选择左侧一种方式开始导入。'}</p>`
  }
  function home(id){
    reset();mode=id;warn('');nav()
    const [,ic,,title,description,ext]=modesById[id]
    stage.innerHTML=`<section class="ic-home"><div class="ic-step">${id==='mine'?'器件管理':'01　选择资料　 /　 02　核对并入库'}</div>
      <h3>${title}</h3><p>${description}</p>
      ${id==='mine'?`<input type="search" placeholder="搜索名称、品牌、型号、订货号" aria-label="搜索共享器件"><div class="ic-mine"></div>`:id==='model'?`
      <form class="ic-model"><label>品牌（选填）<input name="brand" placeholder="例如 明纬" maxlength="80"></label>
      <label>型号、订货号或关键词<input name="model" required maxlength="80" placeholder="例如 6ES7212 或 PLC"></label>
      <button class="primary" type="submit">${icon('Search',17)}联网搜索</button></form>
      <div class="ic-examples">${button('demo-西门子 PLC','西门子 PLC','Plus','outline')}<small>试用型号</small>${['LC1D09M7','3044076','6ES7212'].map(m=>button('demo-'+m,m,'','link')).join('')}</div>
      <div class="ic-results"></div>${button('exact','用完整型号匹配厂家资料或手动补录','FileText','link')}`:`
      <input type="file" hidden accept="${ext.split(',').map(x=>'.'+x).join(',')}">
      <button class="ic-drop" data-ic="browse">${icon(ic,36)}<b>拖放文件到这里，或点击选择文件</b>
      <small>${ext.toUpperCase().replaceAll(',',' / ')}　·　单个文件不超过 32 MB</small></button>
      ${id==='excel'?button('template','下载 Excel 导入模板','FileDown','link'):''}`}
      ${id==='mine'?'':`<div class="ic-tips">${icon('ShieldCheck',18)}<div><b>核对后再入库</b><p>${id==='model'?'联网检索仅使用搜索词或选中的型号，覆盖范围取决于已接入的资料源。':'文件在本机处理，不会上传至外部网站。'}确认入库后，可以在任意工程的「器件库」中拖放使用。</p></div></div>`}
      </section>`
    actions.innerHTML=`<span>已入库 ${library.length} 种</span>${button('close','关闭')}`
    stage.scrollTop=0
    if(id==='mine'){
      mine()
      q('input[type=search]').oninput=e=>mine(e.target.value)
    }else if(id==='model'){
      q('.ic-model').onsubmit=e=>{
        e.preventDefault()
        const fields=Object.fromEntries(new FormData(e.currentTarget))
        run('正在联网搜索产品资料…',async()=>{
          reset()
          const data=await api('parts-search',fields)
          if(!alive()){api('parts-cancel',{token:data.token}).catch(()=>{});return}
          token=data.token
          const results=q('.ic-results')
          results.innerHTML=`<p>${esc(data.message)}${data.rows.length?' 找到 '+data.rows.length+' 个候选，选择后将尝试补全尺寸，请核对后入库。':''}</p>`+
            data.rows.map((d,i)=>`<div><div><b>${esc(d.model||d.name)}　${esc(d.brand)}</b>
              <small>${esc(d.order||d.name)}　${good(d)?[d.w,d.h,d.d].join(' × ')+' mm':'请核对参数'}　${d.pinCount?d.pinCount+' 个端子':'端子待补'}</small>
              ${d.source?.startsWith('https://')?`<a href="${esc(d.source)}" target="_blank" rel="noreferrer">${esc(d.provider)} ↗</a>`:`<small>${esc(d.provider)}</small>`}</div>
              <button class="outline" data-result="${i}">查看</button>
              ${good(d)&&d.provider?.includes('本机档案')?library.some(t=>identity(t)===identity(d))?`<button class="outline" data-existing="${i}">查看已入库</button>`:`<button class="primary" data-quick="${i}">直接入库</button>`:''}</div>`).join('')
          results.querySelectorAll('[data-existing]').forEach(btn=>btn.onclick=()=>{
            const d=data.rows[+btn.dataset.existing]
            home('mine')
            const search=q('input[type=search]')
            search.value=d.order||d.model
            mine(search.value)
          })
          results.querySelectorAll('[data-quick]').forEach(btn=>btn.onclick=()=>saveRows([data.rows[+btn.dataset.quick]]))
          results.querySelectorAll('[data-result]').forEach(btn=>btn.onclick=()=>{
            const candidate=data.rows[+btn.dataset.result]
            const useResult=()=>review({...data,rows:[candidate]})
            if(good(candidate)||!candidate.model)return useResult()
            run('正在查找该型号的尺寸与端子资料…',async()=>{
              let more
              try{more=await api('parts-lookup',{brand:candidate.brand,model:candidate.model})}
              catch{if(alive())useResult();return}
              if(alive()&&good(more.rows[0])){
                reset()
                review(more)
              }else{
                api('parts-cancel',{token:more.token}).catch(()=>{})
                if(alive())useResult()
              }
            })
          })
        })
      }
      q('[name=model]').focus()
    }else{
      const box=q('.ic-drop')
      q('[type=file]').onchange=e=>{const files=[...e.target.files];e.target.value='';read(files)}
      box.ondragover=e=>{e.preventDefault();box.classList.add('over')}
      box.ondragleave=()=>box.classList.remove('over')
      box.ondrop=e=>{e.preventDefault();box.classList.remove('over');read([...e.dataTransfer.files])}
    }
  }
  function read(files){
    if(!files.length)return
    const file=files[0],ext=file.name.split('.').pop().toLowerCase()
    if(files.length!==1)return warn('每次请选择一个文件。批量建库可使用 Excel 或 EDZ。')
    if(!modesById[mode][5].split(',').includes(ext))return warn('文件格式与当前入口不符，请切换导入方式。')
    if(file.size>32*1024*1024||!file.size)return warn('请提供非空且不超过 32 MB 的文件。')
    run('正在读取 '+file.name+'…',async()=>{
      const res=await request('read/'+ext,file,{'X-Filename':encodeURIComponent(file.name)})
      review(await res.json())
    })
  }
  function review(data){
    if(!alive()){api('parts-cancel',{token:data.token}).catch(()=>{});return}
    token=data.token
    const seen=new Set(library.map(identity))
    rows=data.rows.map(d=>{
      const repeated=!d.editing&&seen.has(identity(d))
      if(d.model||d.order)seen.add(identity(d))
      const checked=d.editing||(!repeated&&(good(d)||data.rows.length===1))
      return {...d,checked,repeated,pinSize:[+d.w,+d.h],holeIds:d.editing?(d.holes||[]).map((_,i)=>i):[]}
    })
    active=0;nav()
    stage.innerHTML=`<div class="ic-review ${rows.length>1?'multi':''}">
      ${rows.length>1?`<div class="ic-batch"><div>${button('all','全选','','link')}${button('ready','仅完整项','','link')}${button('none','清空','','link')}</div><div class="ic-lines"></div></div>`:''}
      <article class="ic-detail"></article></div>`
    actions.innerHTML=button('back',mode==='mine'?'返回列表':'重新选择','ArrowLeftRight','link')+'<span class="ic-count"></span>'+
      (rows.length===1&&!rows[0].pinCount&&!rows[0].assets.length&&(!rows[0].editing||rows[0].pendingSize)?button('pending','暂存待补','Save','outline'):'')+
      button('save',mode==='mine'?'保存修改':'确认入库','Check','primary')
    detail()
  }
  function summary(){
    const selected=rows.filter(d=>d.checked)
    const invalid=selected.filter(d=>!good(d))
    const count=q('.ic-count')
    count.textContent=rows.length===1?(invalid.length?'请补齐型号或订货号、宽高深':selected.length?'将保存到本机共享库':'已有相同器件，请修改或前往「我的器件」'):
       `已选 ${selected.length} / ${rows.length} 项${invalid.length?' · '+invalid.length+' 项待补齐':''}`
    count.classList.toggle('pending',!!invalid.length)
    q('[data-ic=save]').disabled=!selected.length||!!invalid.length
    const pending=q('[data-ic=pending]')
    if(pending)pending.hidden=!invalid.length||!(invalid[0].model||invalid[0].order)
    const lines=q('.ic-lines')
    if(lines){
      lines.innerHTML=rows.map((d,i)=>`<div class="${i===active?'current':''}"><input type="checkbox" aria-label="选择第 ${i+1} 项" data-select="${i}" ${d.checked?'checked':''}><button data-ic="row-${i}"><b>${i+1}. ${esc(d.model||d.order||d.name||'未命名')}</b><small>${d.repeated?'重复型号':good(d)?'字段完整':'待补齐'}</small></button></div>`).join('')
    }
  }
  async function visual(d,holder,serial){
    const key=d.assets.includes('modelFile')?'modelFile':d.assets.includes('photoFile')?'photoFile':''
    if(!key)return
    try{
      const res=await request('asset',JSON.stringify({key,idx:d.idx,token}))
      const buf=await res.arrayBuffer()
      if(serial!==version)return
      if(key==='modelFile'){
        const release=await modelPreview(holder,buf)
        if(serial!==version)release?.();else dispose=release
      }else{
        const url=URL.createObjectURL(new Blob([buf],{type:'image/jpeg'}))
        holder.innerHTML=`<img src="${url}" alt="导入的铭牌">`
        dispose=()=>URL.revokeObjectURL(url)
      }
    }catch(e){if(serial===version)holder.textContent='预览不可用 · '+errText(e)}
  }
  function detail(){
    dropPreview();warn('')
    const d=rows[active],node=q('.ic-detail')
    const field=(key,label,type='text',ph='待核对')=>`<label>${label}${typeof type==='object'?`<select data-field="${key}">${options(type,d[key]||Object.keys(type)[0])}</select>`:
      `<input data-field="${key}" type="${type}" ${type==='number'?'min=".01" step="any"':''} placeholder="${ph}" value="${esc(d[key])}">`}</label>`
    const draw=d.outline?.length
    const hasMedia=d.assets.some(k=>k==='photoFile'||k==='modelFile')
    node.innerHTML=`<div class="ic-step">${d.editing?'编辑共享器件':'02　核对并入库'}　/　${modesById[mode][2]}</div>
      <h3>${esc(d.name||d.model||'核对器件资料')}</h3>
      ${d.note?`<p class="ic-note">${esc(d.note)}</p>`:''}
      ${d.repeated?'<p class="ic-note">该型号与共享库或本批次其他记录重复，默认不入库。</p>':''}
      ${hasMedia?'<div class="ic-visual">正在生成预览…</div>':''}
      ${draw?`<div class="ic-visual"><svg role="img" aria-label="CAD 轮廓" viewBox="${-d.w*.04} ${-d.h*.04} ${d.w*1.08} ${d.h*1.08}">${d.outline.map(pts=>`<polyline points="${pts.map(pt=>pt.join(',')).join(' ')}"/>`).join('')}</svg></div>`:''}
      ${d.assets.length?`<p class="ic-assets">${d.assets.map(k=>icon('Link2',14)+assetTitles[k]).join('　')}</p>`:''}
      ${d.evidence?`<details class="ic-read" ${mode==='photo'?'open':''}><summary>查看识别原文与依据</summary><pre>${esc(d.evidence)}</pre></details>`:''}
      ${d.choices?.length?`<div class="ic-examples">候选型号 ${d.choices.map((c,i)=>button('pick-'+i,esc(c),'','link')).join('')}</div>`:''}
      <div class="ic-fields">${field('name','器件名称','text','默认使用型号')}${field('kind','器件类型',types)}
      ${field('model','型号 *') }${field('order','订货号 *')}
      ${field('brand','品牌')}${field('supplier','供货方',{'待核实':'待核实','甲供':'甲供','厂购':'厂购','现场自备':'现场自备'})}</div>
      <div class="ic-fields sizes">${field('w','宽 mm *','number')}${field('h','高 mm *','number')}${field('d','深 mm *','number')}</div>
      <div class="ic-fields">${field('mount','安装方式')}${field('tag','起始位号','text','按类型自动编号')}</div>
      ${field('terminals','端子号（逗号分隔）')}<div class="ic-pins"></div>${field('specs','技术参数')}${field('source','资料来源')}
      ${d.holes?.length?`<div class="ic-holes"><b>安装孔候选 · 左上角为原点，单位 mm</b>
      ${d.holes.map((hole,i)=>`<label><input data-hole="${i}" type="checkbox" ${d.holeIds.includes(i)?'checked':''}> X ${hole.x}　Y ${hole.y}　Ø ${hole.d}</label>`).join('')}</div>`:''}
      <p class="ic-note">型号和订货号至少填写一项。请按厂家资料确认尺寸和端子，入库后仍可在工程中核对。</p>`
    if(hasMedia)visual(d,q('.ic-visual'),version)
    function pins(){
      const host=q('.ic-pins'),w=+d.w,h=+d.h
      const names=(d.terminals||'').split(/[,，;；、\n]+/).map(s=>s.trim()).filter(Boolean)
      host.replaceChildren()
      if(!names.length)delete d.pinLocations
      if(!names.length||names.length>180||!(w>0&&h>0))return
      const [oldW,oldH]=d.pinSize,previous=d.pinLocations||d.initialPins||[]
      const coords=names.map((no,i)=>{
        const pt=previous[i]?.no===no?previous[i]:previous.find(t=>t.no===no)
        if(pt&&oldW>0&&oldH>0){
          const scale=(a,b,c)=>Math.min(c,Math.round(a*c/b*1000)/1000)
          return {no,x:scale(pt.x,oldW,w),y:scale(pt.y,oldH,h)}
        }
        return {no,x:w*(i+.5)/names.length,y:h}
      })
      d.pinSize=[w,h]
      d.pinLocations=coords
      pinMapEditor(host,{w,h},coords,0,()=>{})
    }
    for(const k of ['terminals','w','h'])q('[data-field="'+k+'"]').onchange=pins
    pins()
    node.scrollTop=0;stage.scrollTop=0
    summary()
  }
  function updateRepeat(){
    const d=rows[active]
    d.repeated=!d.editing&&(library.some(x=>identity(d)===identity(x))||rows.slice(0,active).some(x=>identity(d)===identity(x)))
    if(rows.length===1)d.checked=!d.repeated
  }
  root.addEventListener('input',e=>{
    const el=e.target,d=rows[active]
    if(el.dataset.field){d[el.dataset.field]=el.value;updateRepeat();summary()}
    if(el.hasAttribute('data-select')){rows[+el.dataset.select].checked=el.checked;summary()}
    if(el.hasAttribute('data-hole'))d.holeIds=[...root.querySelectorAll('[data-hole]:checked')].map(x=>+x.dataset.hole)
  })
  function saveRows(chosen,pendingSize=false){
    return run('正在写入共享器件库…',async()=>{
      const selected=chosen.map(({idx,brand,model,name,kind,order,w,h,d,mount,tag,source,supplier,terminals,specs,holeIds,pinLocations})=>
        ({idx,brand,model,name,kind,order,w,h,d,mount,tag,source,supplier,terminals,specs,holeIds,pinLocations,pendingSize}))
      const result=await api('parts-confirm',{token,rows:selected})
      token=''
      onLibrary(result.parts,!pendingSize)
      if(pendingSize){library=result.parts;home('mine');return}
      dialog.close()
      toast(`已保存 ${result.saved} 种器件，可从「器件库 → 我的器件」拖入安装板`)
    })
  }
  root.addEventListener('click',e=>{
    const btn=e.target.closest('button')
    if(!btn||busy)return
    if(btn.dataset.mode)return home(btn.dataset.mode)
    const id=btn.dataset.ic||''
    if(id==='close')dialog.close()
    if(id==='exact'){
      const form=q('.ic-model')
      if(form.reportValidity())run('正在匹配厂家资料…',async()=>{
        reset()
        review(await api('parts-lookup',Object.fromEntries(new FormData(form))))
      })
    }
    if(id==='back')home(mode)
    if(id==='browse')q('[type=file]').click()
    if(id.startsWith('demo-')){q('[name=model]').value=id.slice(5);q('.ic-model').requestSubmit()}
    if(id.startsWith('pick-')){const target=q('[data-field=model]');target.value=rows[active].choices[+id.slice(5)];target.dispatchEvent(new Event('input',{bubbles:true}))}
    if(id.startsWith('row-')){active=+id.slice(4);detail()}
    if(id.startsWith('edit-'))run('打开器件…',async()=>review(await api('parts-edit',{id:id.slice(5)})))
    if(['all','ready','none'].includes(id)){
      rows.forEach(r=>r.checked=id==='all'||(id==='ready'&&!r.repeated&&good(r)))
      summary()
    }
    if(id==='template')run('准备模板…',async()=>{
      const res=await request('template','{}')
      const a=document.createElement('a')
      a.href=URL.createObjectURL(await res.blob())
      a.download='无觅智柜-器件导入模板.xlsx'
      a.click()
      setTimeout(()=>URL.revokeObjectURL(a.href),10000)
    })
    if(id==='save'||id==='pending')saveRows(rows.filter(r=>r.checked),id==='pending')
  })
  const cancel=e=>{if(busy&&rows.length)e.preventDefault()}
  dialog.addEventListener('cancel',cancel)
  dialog.addEventListener('close',()=>{
    dialog.removeEventListener('cancel',cancel)
    dialog.removeAttribute('aria-label')
    reset();root.remove()
  },{once:true})
  home('model')
  await run('正在读取本机器件库…',async()=>{
    library=(await api('parts-library')).parts
    if(alive()){onLibrary(library,false);home('model')}
  })
  if(initialQuery&&alive()){q('[name=model]').value=initialQuery;q('.ic-model').requestSubmit()}
}
