import {drawingTools,drawingLayers} from './draft-tools.js'
import {$,$$,esc,icon,button as b,field as f,options,read,readFields,setKey,toast,api,upload} from './ui.js'
import {source,onMissingPhoto,allParts,brandParts,product,enrichModels,setSharedParts} from './appearance.js'
import {productView,partDetail} from './catalog.js'
import {showConnections} from './connections.js'
import {openProcurement} from './procurement.js'
import {openConfigurator} from './configurator.js'
import {openFront} from './front.js'
import {openTraining} from './training.js'
import {draw,defs} from './drawing.js'
import {uid,faces,colors,size,pinMap,pinLocal,nextNo,clonePart,replacePart,wire,template} from './model.js'
import {pinMapEditor} from './pin-map.js'
import {library,inspector,projectFields,surfaceFields,refreshDoorFields,deviceFields,grid,sheet} from './panels.js'
import {editSite} from './audit.js'
import {openImportCenter} from './import-center.js'

const s={view:innerWidth>=1220?'both':'2d',left:brandParts.length?'catalog':'library',brand:'',category:'',right:'props',query:'',face:'panel',tool:'select',start:'',id:'',snap:true,layers:drawingLayers(),zoom:1,dx:0,dy:0,drawer:''}
let p,a,stamp,dirty,scene,drag,opening3d,busy=false,epoch=0,undo=[],redo=[]
const device=()=>p.devices.find(d=>d.id===s.id), wireAt=()=>p.wires.find(w=>w.id===s.id)
const current=()=>device()||wireAt()||p
const act=(name,group,value,ic,label,title)=>b(name+':'+value,ic,label,title,group===value?'on':'')
const sep='<i class="divider"></i>'
const dialog=$('#dialog')
const today=()=>new Date().toLocaleDateString('sv-SE')
const resetZoom=()=>Object.assign(s,{zoom:1,dx:0,dy:0})
// 从样柜专用入口打开时保留原工作区的暂存内容。
const args=new URLSearchParams(location.search)
const voiceDemo=args.get('sample')==='voice'
const wiredDemo=args.get('sample')==='wired', optaDemo=args.get('sample')==='opta'
const servoDemo=args.get('sample')==='servo'
const dualDemo=args.get('sample')==='dual'
const draftKey=dualDemo?'wm-cabinet:dual':servoDemo?'wm-cabinet:servo':voiceDemo?'wm-cabinet:voice':optaDemo?'wm-cabinet:opta':wiredDemo?'wm-cabinet:wired-demo':'wm-cabinet:recovery'
const warn=e=>toast(e.message||String(e),true)
document.body.insertAdjacentHTML('afterbegin',defs)
$('#colors').innerHTML=options(Object.keys(colors))
function recoverable(){
  try{localStorage.setItem(draftKey,JSON.stringify({p,stamp,dirty}))}
  catch{toast('浏览器暂存空间不足，请手动保存',true)}
}
function setProject(data){
  editorTools.reset();Object.assign(s.layers,drawingLayers())
  p=data.p; a=data.analysis; stamp=data.stamp; dirty=!!data.dirty
  undo=[];redo=[]; epoch++
  Object.assign(s,{id:p.devices.find(d=>d.catalogId==='opta-03'||d.kind===(p.number==='VCM-IO'?'board':'drive'))?.id||'',start:'',tool:'select',drawer:'',face:'panel',right:'props',query:''})
  resetZoom()
  render()
  recoverable()
  scene?.fit()
  if(data.eplan)showEplanResult(data.eplan)
}
async function switchProject(action) {
  const data=await action()
  if(dirty) return modal('切换工程','<p>当前更改只在浏览器中暂存。先保存再切换，或明确放弃本次编辑。</p>'+b('discard','', '放弃更改并切换','','danger'),async()=>{await save(); setProject(await action())},'保存并切换',()=>{
    $('[data-act="discard"]').onclick=()=>{dialog.close(); setProject(data)}
  })
  dialog.close()
  setProject(data)
}
function renderHead(){
  const mod=navigator.platform.includes('Mac')?'⌘':'Ctrl+'
  $('#head').innerHTML=`<div class="brand" title="无觅智柜 V0.5.1 智能器件版"><img src="mark.svg" alt="">无觅智柜</div>${sep}
    <button class="project" data-act="projects"><span>${esc(p.title)}</span><b>${esc(p.revision)}</b>${icon('ChevronDown',14)}</button><span class="status">${p.status}</span>
    <div class="space"></div><small class="save-state">${icon(dirty?'HardDrive':'CircleCheck',14)} ${dirty?'已暂存':stamp?'已保存':'本地工程'}</small>
    ${b('training','Cable','电气实训','','border')}
    ${b('switchgear','Zap','高低压成套柜','打开高低压成套配电柜工作台','border')}
    ${b('configure','Workflow','按需求配柜','','border')}
    <div class="split">${b('save','Save','保存','保存 '+mod+'S')}${b('revision','ChevronDown','','另存为新版本')}</div>
    ${b('eplan','FileBox','EPLAN 2.9','EPLAN 2.9 工程导入、导出与本机配置','border')}${b('export','Download','导出生产包','','primary')}`
  $('#toolbar').innerHTML=`<div class="row">${b('new','FilePlus2','新建')}${b('projects','FolderOpen','打开')}${b('settings','Settings2','工程设置')}${sep}
    ${b('undo','Undo2','','撤销 '+mod+'Z','',!undo.length)}${b('redo','Redo2','','重做 '+mod+'Shift+Z','',!redo.length)}${b('copy','Copy','','复制器件 '+mod+'D','',!device())}${b('delete','Trash2','','移除选中对象','',current()===p)}${sep}
    ${act('tool',editorTools.active?'':s.tool,'select','MousePointer2','选择')}${act('tool',s.tool,'wire','Cable','接线')}${b('template','Workflow','回路模板')}${b('issues','ShieldCheck','校验')}${sep}
    ${b('snap','Magnet','','网格吸附 · 5 mm',s.snap?'on':'')}${b('numbers',s.layers.numbers?'Eye':'EyeOff','','显示或隐藏线号',s.layers.numbers?'on':'')}
    </div><div class="space"></div><div class="toggle">${act('view',s.view,'2d','SquareDashed','二维')}${act('view',s.view,'3d','Box','三维')}${act('view',s.view,'both','Columns2','双视图')}</div>`
}
function renderLib(){
  $('#libtabs').innerHTML=act('left',s.left,'catalog','','品牌库')+act('left',s.left,'library','','器件库')+act('left',s.left,'tree','','工程树')
  $('#searchbar').innerHTML=`${icon('Search',16)}<input type="search" value="${esc(s.query)}" placeholder="${s.left==='tree'?'查找位号、线号':'搜索品牌、型号、名称'}" aria-label="搜索器件">`
  $('#lib').innerHTML=library(p,s)
  $('#libfoot').innerHTML=b('import-center','ScanLine','智能元器件导入中心','','primary')+b('custom','Plus','自定义器件','','outline')+b('part-import','Import','','导入器件 JSON','outline')
}
function renderRight(reset=false){
  const node=$('#inspector'),y=reset?0:node.scrollTop
  $('#rtabs').innerHTML=act('right',s.right,'props','SlidersHorizontal','属性')+act('right',s.right,'pins','CircleDot','端子')+act('right',s.right,'issues','','校验结果')+`<span class="count" title="校验项合计">${a.issues.length}</span>`
  node.innerHTML=inspector(p,a,s)
  node.scrollTop=y
}
function repaint(){
  if(!p||s.view==='3d')return
  const frame=$('#draft')
  frame.innerHTML=draw(p,a,s,frame.getBoundingClientRect())
  $('#zoom').innerHTML=b('minus','Minus','','缩小')+b('fit','',Math.round(s.zoom*100)+'%','复位视图')+b('plus','Plus','','放大')+sep+b('focus','Scan','','定位选中对象 F')
  $('#surfaces').innerHTML=Object.entries(faces).map(([key,label])=>act('face',s.face,key,'',label)).join('')
  editorTools.refresh()
  $('#hint').textContent=s.tool==='wire'?(s.start?(pinMap(p).get(s.start)?.label||'')+' → 请选择终点':'请选择起点端子')+' · Esc 退出':
    s.right==='pins'&&device()&&device().pins.length?'拖动端子调整位置 · 单击开始接线':''
}
function update3D(){
  if(s.view==='2d')return
  if(scene)scene.update(p,a,s.id,s)
  else if(!opening3d){
    opening3d=import('./scene.js').then(mod=>{
      scene=mod.createScene($('#scene'),id=>{if(pinMap(p).has(id))handle('pin:'+id).catch(warn);else select(id)})
      scene.update(p,a,s.id,s)
    }).catch(e=>{warn(e);console.error(e);opening3d=null})
  }
}
function renderSheet(){
  $('#bottomtabs').innerHTML=b('front','PanelTop','整柜接线图')+b('procure','Boxes','库存与采购')+b('connections','Cable','器件接线图')+act('drawer',s.drawer,'wires','Table2','接线表 '+p.wires.length)+act('drawer',s.drawer,'changes','GitCompareArrows','变更记录 '+a.changes.length)+act('drawer',s.drawer,'feedback','ClipboardList','实装反馈')+'<div class="space"></div>'+b('toggle',s.drawer?'ChevronDown':'ChevronUp','',s.drawer?'收起表格':'展开表格')
  $('#sheet').innerHTML=sheet(p,a,s)
  $('#sheet').hidden=!s.drawer
}
function render(reset=false){
  if(!p)return
  renderHead();renderLib();renderRight(reset);renderSheet()
  refreshDoorFields($('#inspector'))
  $('#views').className='mode-'+s.view
  repaint();update3D()
  $('#footer').innerHTML=`<span class="online"></span>本地工作区 ${sep} ${esc(p.number)} / ${esc(p.cabinet)} ${sep} ${p.devices.length} 个器件　${p.wires.length} 根导线<div class="space"></div><span id="coords"></span>${sep}${icon('Ruler',14)} mm ${sep}${s.snap?'吸附 5 mm':'自由移动'}${sep}<span>EPLAN 2.9 SP1 (x64)</span>`
}
function select(id,tab='props'){
  const prev=s.id
  s.id=id
  s.right=tab
  const d=device()
  if(d&&s.face!==d.face){s.face=d.face;resetZoom()}
  if(wireAt()&&!a.routes[id]?.points.some(pt=>pt.face===s.face)){
    s.face=pinMap(p).get(wireAt().from)?.d.face||'panel'; resetZoom()
  }
  render(prev!==id||tab==='pins')
}
function snapshot(){
  return {doc:structuredClone(p),id:s.id}
}
function begin(){
  if(p.status==='正式')throw Error('正式版已锁定，请另存新版本后编辑')
  return snapshot()
}
// 槽内平行线的显示间隔会随其他线变化，不影响原有路径和下料。
const routeKey=({front,...route}={})=>JSON.stringify(route)
async function commit(prev,msg='',reset=false){
  const seq=++epoch
  const before=a
  undo.push(prev)
  if(undo.length>70)undo.shift()
  redo=[]
  dirty=true
  try{
    let result=await api('analyze',{p})
    if(seq!==epoch)return
    let changed=false
    for(const w of p.wires){
      const r=before.routes[w.id]
      if(w.confirmed&&r&&routeKey(r)!==routeKey(result.routes[w.id])){
        w.confirmed=false;changed=true
      }
    }
    if(changed)result=await api('analyze',{p})
    if(seq!==epoch)return
    a=result;recoverable();render(reset)
    if(msg)toast(msg)
  }catch(e){
    if(seq===epoch){p=prev.doc;s.id=prev.id;undo.pop();render();warn(e)}
  }
}
async function history(from,to){
  if(!from.length)return
  const v=from.pop()
  to.push(snapshot());epoch++
  p=v.doc;s.id=v.id;s.start=''
  if(device())s.face=device().face
  dirty=true;a=await api('analyze',{p});recoverable();render()
}
async function save(){
  const seq=epoch
  const result=await api('save',{p,stamp})
  stamp=result.stamp
  if(seq!==epoch)throw Error('保存期间发生了编辑，请再次保存')
  dirty=false;recoverable();renderHead();toast('已保存 '+p.number+' / '+p.revision)
}
function modal(title,body,submit,ok='确定',init){
  dialog.innerHTML=`<form><div class="modalhead"><h2>${esc(title)}</h2>${b('close','X','','关闭')}</div><div class="modalbody">${body}</div><div class="modalfoot">${b('close','',submit?'取消':'关闭','','outline')}${submit?`<button class="primary" type="submit">${esc(ok)}</button>`:''}</div></form>`
  dialog.querySelector('form').onsubmit=async e=>{
    e.preventDefault()
    if(!submit||busy)return
    busy=true
    const form=e.currentTarget
    try{await submit(readFields(form),e.submitter?.value);if(form.isConnected)dialog.close()}catch(err){warn(err);$('#dialog .modalbody')?.querySelector('.err')?.remove();$('#dialog .modalbody')?.insertAdjacentHTML('afterbegin','<div class="notice err">'+esc(err.message)+'</div>')}
    finally{busy=false}
  }
  if(!dialog.open)dialog.showModal()
  refreshDoorFields(dialog)
  init?.()
}
function changeObject(obj,fields){
  for(const [key,val] of Object.entries(fields))setKey(obj,key,val)
}
function newProject(){
  const obj={title:'未命名工程',number:'NEW-001',cabinet:'C01',panel:{w:600,h:700},door:{w:640,h:740},depth:260}
  modal('新建空白工程',f(obj,'title','工程名称')+grid(f(obj,'number','项目号')+f(obj,'cabinet','柜号'))+
    '<p>以下为示例尺寸，可按实际柜体分别修改。</p>'+surfaceFields(obj,true),async fields=>{
    const data=await api('new')
    changeObject(data.p,fields)
    data.p.entry={x:Math.min(data.p.panel.w,Math.round(data.p.panel.w*.7)),y:Math.max(0,data.p.panel.h-20)}
    data.p.hinge={y:Math.round(Math.min(data.p.panel.h,data.p.door.h)*.78),length:data.p.depth}
    data.analysis=await api('analyze',{p:data.p})
    await switchProject(()=>data)
  },'创建工程')
}
async function projects(){
  const docs=await api('index')
  const rows=docs.map(d=>`<button class="projectrow" data-act="load:${d.id}:${d.revision}">${icon('FolderOpen',20)}<div><strong>${esc(d.title)}</strong><small>${esc(d.number)} · ${esc(d.cabinet)} · ${esc(d.date)}</small></div><div class="space"></div>${esc(d.revision)} ${esc(d.status)}</button>`).join('')
  modal('本地工程',`<div class="row wrap">${b('configure','Workflow','按需求配柜','','primary')}${b('switchgear','Zap','高低压成套柜','','outline')}${b('new','FilePlus2','空白工程','','outline')}${b('voice','Boxes','音圈电机控制柜','','outline')}${b('opta','PanelTop','Opta 回读柜','','outline')}${b('wired','Cable','多端子样柜','','outline')}${b('sample','Boxes','基础样柜','','outline')}${b('import','Import','导入工程','','outline')}</div><h4>已保存的版本</h4>${rows||'<p>尚未保存工程</p>'}<h4>当前工程</h4><div class="row wrap">${b('revision','SaveAll','另存新版本','','outline')}${b('duplicate','Copy','复制为新工程','','outline')}${b('json','FileJson','导出 JSON','','outline')}</div>`)
}
async function fork(copy){
  const next=structuredClone(p)
  next.revision=copy?'R01':p.revision.replace(/(\d+)$/,n=>String(BigInt(n)+1n).padStart(n.length,'0'))
  if(next.revision===p.revision&&!copy)next.revision+='-02'
  if(!copy){
    const taken=(await api('index')).filter(d=>d.id===p.id).map(d=>d.revision)
    while(taken.includes(next.revision))next.revision=next.revision.replace(/(\d+)$/,n=>String(BigInt(n)+1n).padStart(n.length,'0'))
  }
  if(copy){next.title+=' · 改型';next.number+='-B'}
  modal(copy?'复制为新工程':'另存新版本',(copy?f(next,'title','工程名称')+f(next,'number','项目号'):'<p>已保存的来源版本将保留并锁定，当前编辑内容写入新版本。</p>')+f(next,'revision','修订号','text',{required:true}),async fields=>{
    if(!copy&&fields.revision===p.revision)throw Error('请输入新的修订号')
    if(!copy&&!stamp)await save()
    Object.assign(next,fields,{date:today(),parent:copy?'':p.revision,status:'草稿',reviewer:''})
    if(copy)next.id=uid()
    await api('save',{p:next})
    const data=await api('load',next)
    setProject(data);toast('已创建 '+p.revision)
  },'另存并打开')
}
function download(obj,name){
  const link=document.createElement('a')
  link.href=URL.createObjectURL(new Blob([JSON.stringify(obj,null,2)],{type:'application/json'}))
  link.download=name+'.json';link.click();setTimeout(()=>URL.revokeObjectURL(link.href),5000)
}
// 点击品牌库中的导轨件时优先找空位。拖放仍以用户的落点为准。
function railSlot(dev,face,step){
  const items=p.devices.filter(d=>d.face===dev.face), [w,h]=size(dev)
  for(const rail of items.filter(d=>d.kind==='rail')){
    const [rw,rh]=size(rail),y=step(rail.y+(rh-h)/2)
    if(rw<=rh||y+h>face.h||h>rh+2*rail.y)continue
    for(let x=step(rail.x+3);x+w<=Math.min(rail.x+rw,face.w);x+=5){
      const taken=items.some(d=>{
        if(d.kind==='rail')return false
        const [dw,dh]=size(d)
        return x<d.x+dw+2&&x+w+2>d.x&&y<d.y+dh&&y+h>d.y
      })
      if(!taken)return {x,y}
    }
  }
}
function choosePart(i,x,y,copy=false) {
  const dev=clonePart(copy?device():allParts(p)[i])
  const prev=begin()
  if(dev.face!=='field'&&s.face!=='field'&&!copy)dev.face=s.face
  if(s.face!==dev.face){s.face=dev.face;resetZoom()}
  const face=p[dev.face]||{w:600,h:500}
  const [w,h]=size(dev)
  dev.tag=nextNo(p.devices,'tag',dev.tag.replace(/\d+$/,'')||'K')
  const step=n=>Math.max(0,Math.round(n/(s.snap?5:1))*(s.snap?5:1))
  dev.x=step(x==null?(copy?dev.x+20:Math.min(dev.x,face.w-w)):x-w/2)
  dev.y=step(y==null?(copy?dev.y+20:Math.min(dev.y,face.h-h)):y-h/2)
  if(!copy&&x==null&&dev.catalogId&&dev.mount==='导轨')Object.assign(dev,railSlot(dev,face,step))
  if(s.view==='3d')s.view='both'
  p.devices.push(dev);s.id=dev.id;s.right='props'
  return commit(prev,'已添加 '+dev.tag,true)
}
function pickPin(id){
  if(!s.start){
    s.start=id;s.tool='wire';s.id=pinMap(p).get(id).d.id;s.right='pins';render(true);return
  }
  if(id===s.start){s.start='';repaint();renderRight();update3D();return}
  const prev=begin()
  const w=wire(p,s.start,id)
  p.wires.push(w)
  Object.assign(s,{id:w.id,right:'props',tool:'select',start:''})
  return commit(prev,'已连接 '+w.no+'，请填写接线信息',true)
}
function addPinRow(){
  const d=device()
  const values={labels:'',edge:'上',layer:'1',side:'内侧',space:5,offset:0,source:''}
  modal('批量录入端子 · '+d.tag,
    f(values,'labels','按位置依次输入端子号，用空格或逗号分隔','text',{required:true,hint:'如 01 02 03 04'})+
    grid(f(values,'edge','器件边缘',['上','下','左','右'])+f(values,'side','侧别',['内侧','外侧'])+
      f(values,'layer','层号','text',{required:true})+f(values,'space','两头留边 mm','number',{required:true})+
      f(values,'offset','距边缘 mm','number',{required:true}))+f(values,'source','端子图或手册页')+
    '<p>沿上、下边从左到右排列，沿左、右边从上到下排列。接点等距分布，端子角色和容量需逐点核对。</p>',
    async fields=>{
      const labels=fields.labels.split(/[，,、\s]+/).filter(Boolean)
      const horizontal=['上','下'].includes(fields.edge)
      const length=horizontal?d.w:d.h, depth=horizontal?d.h:d.w
      if(!labels.length||new Set(labels).size!==labels.length||d.pins.some(t=>labels.includes(t.no)&&t.side===fields.side&&t.layer===fields.layer))
        throw Error('请检查端子号，同一层同一侧不能重复')
      if(fields.space*2>=length||fields.offset>depth)throw Error('留边或偏移超出器件尺寸')
      const prev=begin()
      const cross=['上','左'].includes(fields.edge)?fields.offset:depth-fields.offset
      labels.forEach((no,i)=>{
        const pos=labels.length===1?length/2:+(fields.space+(length-fields.space*2)*i/(labels.length-1)).toFixed(3)
        d.pins.push({id:uid(),no,role:'',layer:fields.layer,side:fields.side,x:horizontal?pos:cross,y:horizontal?cross:pos,direction:fields.edge,capacity:null,source:fields.source})
      })
      d.confirmed=false
      await commit(prev,'已添加 '+labels.length+' 个接点')
    },'添加整排')
}
function editPin(i){
  const d=device(),fresh=i==='new'
  const pin=fresh?{id:uid(),no:nextNo(d.pins,'no','',2),layer:'1',side:'内侧',role:'',x:d.w/2,y:d.h,direction:'下',source:'',capacity:null}:structuredClone(d.pins[i])
  const items=d.pins.map(t=>t.id===pin.id?pin:t)
  if(fresh)items.push(pin)
  modal('端子定义 · '+d.tag,'<div class="pin-editor"><div><div id="pinMap"></div><small>按器件未旋转时的正面定位。方向键微调 0.1 mm，按住 Shift 每次移动 1 mm。</small></div><div>'+
    grid(f(pin,'no','端子号','text',{required:true})+f(pin,'layer','层号')+f(pin,'side','侧别',{'':'未指定','内侧':'内侧','外侧':'外侧'})+f(pin,'role','角色')+
    f(pin,'capacity','允许接线数','number')+f(pin,'direction','出线方向',['上','下','左','右','双向']))+
    f(pin,'source','资料来源')+'<details><summary>精确坐标（可选）</summary>'+grid(f(pin,'x','局部 X','number',{required:true})+f(pin,'y','局部 Y','number',{required:true}))+'</details>'+
    (fresh?'':b('remove-pin:'+i,'Trash2','移除端子，保留导线待处理','','danger'))+'</div></div>',async fields=>{
    if(fields.x>d.w||fields.y>d.h)throw Error('端子位置超出器件范围')
    if(!fields.no||d.pins.some(t=>t.id!==pin.id&&t.no===fields.no&&t.layer===fields.layer&&t.side===fields.side))throw Error('请检查端子号、层号和侧别，避免重复')
    const prev=begin()
    Object.assign(pin,fields)
    if(fresh)d.pins.push(pin);else d.pins[i]=pin
    d.confirmed=false
    await commit(prev)
  },'保存端子',()=>{
    const form=dialog.querySelector('form').elements
    const paint=pinMapEditor($('#pinMap'),d,items,items.indexOf(pin),pt=>{
      form.x.value=pt.x;form.y.value=pt.y
    },source(d),true)
    for(const k of ['x','y','no'])form[k].oninput=()=>{pin[k]=read(form[k]);paint()}
  })
}
function geometry(){
  const d=device()
  const data={...d,holes:d.holes.map(h=>[h.x,h.y,h.d].join(',')).join(' / '),cut:d.cutout?[d.cutout.x,d.cutout.y,d.cutout.w,d.cutout.h].join(','):''}
  modal('安装与模型 · '+d.tag,f(data,'holes','孔中心 X,Y,直径 · 多孔用 / 分隔')+f(data,'cut','矩形开孔 · 左上 X,Y,宽,高')+f(d,'version','定义版本')+
    ['modelFile','macro','macro3d'].map((k,i)=>`<label class="field"><span>${['三维几何 STL / STEP','原理图宏 EMA','三维窗口宏 EMA'][i]}</span><input type="file" id="${k}" accept="${['.stl,.stp,.step','.ema','.ema'][i]}"><small>${esc(d[k]||'未关联')}</small></label>`).join('')+
    '<p>STL 按包络缩放预览。STEP 只关联原文件，几何不推断接点。</p>',async fields=>{
    const parse=(value,keys)=>{
      const arr=value.split(/[,，]/)
      if(arr.length!==keys.length||arr.some(n=>n.trim()===''||!Number.isFinite(+n)))throw Error('请检查孔位及开孔格式')
      return Object.fromEntries(keys.map((k,i)=>[k,+arr[i]]))
    }
    const holes=fields.holes?fields.holes.split('/').map(v=>parse(v,['x','y','d'])):[]
    const cutout=fields.cut?parse(fields.cut,['x','y','w','h']):null
    const prev=begin(),assets={}
    for(const k of ['modelFile','macro','macro3d']){
      const file=$('#'+k).files[0]
      if(file)assets[k]=await upload(file)
    }
    Object.assign(d,{holes,cutout,version:fields.version,confirmed:false},assets)
    await commit(prev)
  },'应用')
}
function custom(){
  const d={...clonePart(p.library[0]||{pins:[],version:"1.0",supplier:"厂购"}),kind:'custom',photoFile:'',tag:'K1',name:'自定义器件',brand:'',order:'',model:'',x:40,y:80,w:100,h:100,d:60,rotation:0,pins:[],source:'',holes:[],face:s.face,macro:'',macro3d:'',modelFile:'',cutout:null,confirmed:false,circuit:'',mount:'螺钉',user:true}
  modal('自定义器件',f(d,'kind','类型',{custom:'通用器件',board:'控制板',terminal:'端子排',lamp:'指示灯',power:'电源',drive:'驱动器',motor:'电机',rail:'导轨',duct:'配线槽'})+deviceFields(d)+grid(['w','h','d'].map((k,i)=>f(d,k,['宽 mm','高 mm','深 mm'][i],'number',{required:true,min:.01})).join(''),3)+f(d,'mount','安装方式')+f(d,'source','来源')+'<p>添加后通过「端子」定义引脚，通过「孔位、开孔与宏」关联资料。</p>',async fields=>{
    const prev=begin()
    Object.assign(d,fields)
    p.library.push(d)
    const inst=clonePart(d)
    p.devices.push(inst)
    s.id=inst.id;s.face=d.face;s.right='props'
    await commit(prev,'器件已加入工程库',true)
  },'建库并放置')
}
function replacement(){
  const old=device()
  const parts=allParts(p)
  const choices=parts.map((d,i)=>[i,d.brand+' '+d.name+' · '+d.model+' · '+d.pins.length+' 端子'])
  const sel=f({part:0},'part','新器件',Object.fromEntries(choices))
  function preview(){
    const {unmatched}=replacePart(old,parts[$('#dialog select').value])
    $('#matches').innerHTML='<p>按端子号、层和内外侧匹配。匹配 '+(old.pins.length-unmatched.length)+' 个，未匹配 '+unmatched.length+' 个。</p>'+
      unmatched.map(t=>'<div class="notice">'+esc(t.no+' · '+t.side)+' 将保留原导线，等待重新指定。</div>').join('')
  }
  modal('替换器件 · '+old.tag,sel+'<div id="matches"></div>',async fields=>{
    const prev=begin()
    const {d,unmatched}=replacePart(old,parts[fields.part])
    if(unmatched.some(t=>t.id===s.start))s.start=''
    p.devices[p.devices.indexOf(old)]=d
    await commit(prev,'器件已替换，未匹配端子请查看问题列表')
  },'应用替换',()=>{$('#dialog select').onchange=preview;preview()})
}
function assemblyTemplate(){
  const labels={bridge:'桥接片',power:'供电与 FE',ac:'交流进线',dc:'24 V 配电',door:'柜门',io:'控制信号',field:'现场',axis:'驱动',enc:'编码器',emr:'机械触点',ssr:'固态触点'}
  const groups=Object.fromEntries([...new Set(a.template.map(r=>r.group))].map(key=>[key,labels[key]||key]))
  const filter=f({loop:''},'loop','检查范围',{'':'整柜回路',...groups})
  const selected=()=>a.template.filter(r=>!$('#dialog select').value||r.group===$('#dialog select').value)
  const preview=()=>{
    const rows=selected(),count=k=>rows.filter(r=>r.status===k).length
    const done=rows.length&&count('保留')===rows.length
    $('#preview').innerHTML=rows.length?
      '<div class="template-count"><b>'+(done?'回路完整':'核对接线')+'</b> · 保留 '+count('保留')+'　可补 '+count('新增')+'　冲突 '+count('冲突')+'</div>'+
      [...rows].sort((a,b)=>(a.status==='保留')-(b.status==='保留')).map(r=>
        `<div class="rule"><span class="badge ${r.status==='冲突'?'red':r.status==='新增'?'amber':''}">${esc(r.status)}</span><div><b>${esc(r.no)}</b>　${esc(r.text)}<small>${esc(r.signal)} ${esc(r.reason)}</small></div></div>`).join(''):
      '<div class="notice">旧工程缺少原始回路，请从按需求配柜重新选型。</div>'
    const apply=$('#dialog [type=submit]')
    apply.disabled=!count('新增')||!!count('冲突')||p.status==='正式'
    apply.textContent=done?'无需补线':count('冲突')?'请先解决冲突':'补齐 '+count('新增')+' 根线'
  }
  modal('回路模板 · '+p.title,filter+'<p>按选型时的位号、型号、端号、层和侧别核对。只补缺线，保留现有线号和手工锁定路径。</p><div id="preview"></div>',async()=>{
    const rows=selected()
    if(!rows.some(r=>r.wire)||rows.some(r=>r.status==='冲突'))return
    const prev=begin()
    for(const r of rows.filter(r=>r.wire)){
      const w={...r.wire,id:uid()}
      if(p.wires.some(q=>q.no.trim().toUpperCase()===w.no.trim().toUpperCase()))w.no=nextNo(p.wires,'no','W',3)
      p.wires.push(w)
    }
    s.id=p.wires.at(-1).id;s.right='props'
    await commit(prev,'已补齐回路，可整批撤销',true)
  },'补齐接线',()=>{$('#dialog select').onchange=preview;preview()})
}
function rule(){
  if(a.template)return assemblyTemplate()
  const pick=kind=>Object.fromEntries(p.devices.filter(d=>d.kind===kind).map(d=>[d.id,d.tag+' · '+d.name]))
  const hinge=p.door.mode==='double'?'按指示灯所在门扇选择左、右过门点':'经过左侧过门点 Y = '+p.hinge.y+' mm'
  const body=grid(f({},'x','柜内端子排',pick('terminal'))+f({},'h','柜门指示灯',pick('lamp')))+'<p>按端点角色匹配，'+hinge+'。新增线号取首个可用编号。演示型号只生成草稿。</p><div id="preview"></div>'
  const calc=()=>template(p,$('#dialog [name=x]').value,$('#dialog [name=h]').value)
  function preview(){
    const rows=calc()
    $('#preview').innerHTML=rows.map(r=>`<div class="rule"><span class="badge ${r.status==='冲突'?'red':''}">${r.status}</span>${esc(r.text)}</div>`).join('')
    $('#dialog [type=submit]').disabled=!rows.some(r=>r.wire)||rows.some(r=>r.status==='冲突')
  }
  modal('柜门指示回路 · '+p.rules.version,body,async()=>{
    const prev=begin()
    const rows=calc().filter(r=>r.wire)
    p.wires.push(...rows.map(r=>r.wire))
    s.id=rows[0].wire.id;s.right='props'
    await commit(prev,'已应用 '+rows.length+' 根导线',true)
  },'应用新增接线',()=>{$$('#dialog select').forEach(el=>el.onchange=preview);preview()})
}
async function produce(mode,savedOnly=false,extra={}){
  if(!savedOnly)await save()
  const out=await api(mode,{id:p.id,revision:p.revision,stamp,...extra})
  const missing=out.missing||[]
  modal(out.status,`<p class="path">${esc(out.directory)}</p>`+
    out.files.map(file=>`<a class="projectrow" href="/exports/${encodeURIComponent(out.folder)}/${file.split('/').map(encodeURIComponent).join('/')}" download="${esc(file.split('/').pop())}">${icon('FileDown')}${esc(file)}</a>`).join('')+
    (missing.length?'<h4>缺项与待验证内容</h4>'+missing.map(it=>'<p>'+esc(it)+'</p>').join(''):''))
}
const eplanPaths={}
async function eplanDialog(mode='home'){
  const env=await api('eplan-status')
  const values={...env,templateZw9:env.defaultTemplate,...eplanPaths}
  const ready=env.adapterReady
  const product=f(values,'variantBin','Electric P8 产品目录（含 W3u.exe）','text',{hint:'D:\\EPLAN\\Electric P8\\2.9.4\\Bin'})
  const back=b('eplan','ChevronLeft','返回 EPLAN 2.9','','link')
  if(mode==='home'){
    const setup=`<p>原生操作需要本机安装对应版本的 EPLAN 并具备 API 许可。首次使用请编译适配器。</p>
      ${f(values,'platformBin','Platform 目录（含 EPLAN API DLL）','text',{hint:'D:\\EPLAN\\Platform\\2.9.4\\Bin'})}
      <button class="outline wide" type="submit" value="build">${icon('Settings2')}${ready?'重新编译适配器':'编译适配器'}</button>`
    modal('EPLAN 工程互联',`<b>${esc(env.supportedVersion)}</b>
      <p class="notice">${env.variantBin?'已检测到产品目录':'未自动找到产品目录，可在导入或导出时填写'} · ${ready?'适配器已编译':'适配器未编译'}</p>
      <div class="row wrap">${b('eplan-import','Import','导入工程','','primary')}
      ${b('eplan-export','FileBox','原生导出','','outline')}</div>
      ${env.platform==='win32'?setup:'<p>原生导入和导出需要 Windows x64。</p>'}
      <h4>没有安装 EPLAN？</h4><p>保存当前工程并生成 job.json、分页和缺项清单，可交给装有 EPLAN 的电脑继续处理。</p>`,
      async(fields,action)=>{
        if(action!=='build')return produce('eplan')
        const form=dialog.querySelector('form')
        const label=form.querySelector('.notice')
        label.textContent='正在使用本机 EPLAN API 编译适配器…'
        eplanPaths.platformBin=fields.platformBin
        try{
          await api('eplan-build',{platformBin:fields.platformBin})
          if(form.isConnected&&dialog.open)await eplanDialog()
        }catch(err){label.textContent='编译未完成，请核对目录及错误提示。';throw err}
      },'保存并生成交接任务')
    return
  }
  const tip=ready?'':'<p>首次使用请返回上一级，先编译适配器。</p>'
  if(mode==='export'){
    const choices=env.templates.map(t=>`<option value="${esc(t)}"></option>`).join('')
    const template=f(values,'templateZw9','基础项目模板（.zw9）','text',{required:true,list:'eplan-tpls',hint:'填写本机模板的完整路径'})
    const macros=f(values,'macroRoot','窗口宏根目录（.ema）','text',{hint:'留空使用当前工作区'})
    modal('原生导出 EPLAN 工程',back+tip+product+template+`<datalist id="eplan-tpls">${choices}</datalist>`+macros+
      '<p>使用空白基础项目及匹配的宏生成 .elk 工程和 .zw1 备份。若原生导出未完成，仍会保留交接任务。</p>',async fields=>{
        Object.assign(eplanPaths,fields)
        await produce('eplan',false,{native:true,...fields})
      },'保存并原生导出')
    return
  }
  const source=f({},'path','工程或备份文件（.elk / .zw1）','text',{required:true,hint:'粘贴本机文件的完整路径'})
  modal('导入 EPLAN 工程',back+tip+source+product+
    '<p>读取多线原理图中的器件、端子和连接，生成可编辑的草稿。自动布局为示意，请先用工程副本测试。</p>',async fields=>{
      eplanPaths.variantBin=fields.variantBin
      const form=dialog.querySelector('form')
      const res=await api('eplan-import',fields)
      if(form.isConnected&&dialog.open)await switchProject(()=>({p:res.p,analysis:res.analysis,stamp:null,dirty:true,eplan:res}))
    },'导入为草稿')
}
function showEplanResult({p,report,rawFile}){
  const unmatched=p.wires.filter(w=>!w.from||!w.to).length
  modal('已导入 EPLAN 草稿',`<p>${esc(p.title)} · ${report.devices.length} 个器件 · ${p.wires.length} 条接线</p>
    <div class="notice">端点待匹配 ${unmatched} 条 · 未提取的连接 ${report.skippedConnections||0} 条</div>
    <p>请在「校验」中核对连接、器件参数和导线规格。布局和尺寸为示意，原始数据已保存到本机。</p><p class="path">${esc(rawFile)}</p>`)
}
function exportDialog(){
  const modified=dirty&&stamp
  modal('导出生产包',`<p>${esc(p.number)} / ${esc(p.cabinet)} / ${esc(p.revision)} · ${p.status}</p>
    <p>文件输出到独立本地目录。未确认的长度不进入裁线表。电气与端子图为工作台连接图，原生图待 EPLAN 验证。</p>
    <div class="notice">当前问题 ${a.issues.length} 项 · ${p.status==='正式'?'已核对':'文件标注为草稿'}</div>
    ${modified?b('export-saved','Download','导出已保存的 '+p.revision+' 六件套，保留暂存更改','','outline wide'):''}
    ${b('tables','FileSpreadsheet',modified?'保存更改并导出 3 份 Excel':'仅导出 3 份 Excel','','outline wide')}${b('approve','ShieldCheck','填写负责人并核对正式版','','wide',p.status==='正式')}`,()=>produce('export'),(modified?'保存更改并':'')+'导出 3 份 PDF 和 3 份 Excel')
}
function openFile(kind){
  const node=$('#file')
  node.value=''
  node.onchange=async()=>{
    try{
      if(!node.files[0])return
      const doc=JSON.parse(await node.files[0].text())
      if(kind==='import'){
        doc.id=uid();doc.parent='';doc.status='草稿';doc.reviewer=''
        const analysis=await api('analyze',{p:doc})
        await switchProject(()=>({p:doc,analysis,stamp:null,dirty:true}))
      }else{
        const items=(Array.isArray(doc)?doc:[doc]).map(d=>({...clonePart(d),confirmed:false,user:true}))
        const prev=begin()
        dialog.close()
        p.library.push(...items)
        s.left='library';s.query=''
        await commit(prev,'已导入 '+items.length+' 种器件')
      }
    }catch(e){warn(e)}
  }
  node.click()
}
function focus(){
  const d=device()
  if(d){
    const [w,h]=size(d)
    s.zoom=Math.max(1.2,Math.min(4,Math.min(p[s.face]?.w/w||2,p[s.face]?.h/h||2)*.5))
    s.dx=s.dy=0;repaint()
    const svg=$('#paper')
    if(svg){
      const pt=new DOMPoint(d.x+w/2,d.y+h/2).matrixTransform(svg.getScreenCTM())
      const rect=svg.getBoundingClientRect()
      s.dx=rect.left+rect.width/2-pt.x;s.dy=rect.top+rect.height/2-pt.y
    }
  }else resetZoom()
  repaint();scene?.fit(s.id)
}
async function handle(action){
  const [key,val,rev]=action.split(':'),d=device(),w=wireAt()
  if(['face','view','tool','fit','focus','front','connections','procure','issues'].includes(key)){
    editorTools.reset()
    $('#toolbar [data-act="tool:select"]')?.classList.toggle('on',s.tool==='select')
  }
  switch(key){
    case 'close':dialog.close();return
    case 'siemens-parts':case 'import-center':return openImportCenter(dialog,(parts,show)=>{
      setSharedParts(parts)
      if(show){s.left='library';s.query=''}
      renderLib()
    },key==='siemens-parts'?(val||'西门子 PLC'):'')
    case 'new':return newProject()
    case 'training':return openTraining(p,a)
    case 'switchgear':window.open('./switchgear.html','_blank','noopener');return
    case 'connections':{
      if(d&&!d.pins.length){
        if(['rail','duct'].includes(d.kind))return toast(d.tag+' 是安装件，请选择需要接线的器件')
        select(d.id,'pins')
        return toast(d.tag+' 尚未建端子，请按手册录入接点')
      }
      const end=w?pinMap(p).get(w.from)||pinMap(p).get(w.to):null
      if(w&&!end)return toast(w.no+' 两端的接点均缺失，请先关联端子')
      return showConnections(p,d||end?.d,id=>select(id))
    }
    case 'wired':return switchProject(()=>api('new',{sample:'wired'}))
    case 'voice':return switchProject(()=>api('new',{sample:'voice'}))
    case 'example-dual':
    case 'example-servo':
    case 'example-oem':
    case 'example-io':
    case 'configure':
      dialog.close()
      return openConfigurator(p,dirty,async data=>{
        if(dirty)await save()
        const {stamp}=await api('save',{p:data.p})
        setProject({...data,stamp})
        await handle('front')
      },key==='example-dual'?'dual':key==='example-servo'?'servo':key==='example-oem'?'oem':key==='example-io')
    case 'procure':return openProcurement(p,async fields=>{
      const prev=begin()
      Object.assign(p,fields)
      await commit(prev)
      if(p.stock!==fields.stock||p.requirement!==fields.requirement)throw Error('写入失败，请检查输入')
      await save()
    })
    case 'opta':return switchProject(()=>api('new',{sample:'opta'}))
    case 'front':return openFront(p,a,id=>select(id),()=>handle('procure').catch(warn),()=>handle('issues').catch(warn))
    case 'only-imported':
      s.onlyImported=!s.onlyImported;s.query=s.brand=s.category='';renderLib();return
    case 'oem':{
      return modal('原厂查型与入库',f({model:s.query},'model','完整订货号或型号','text',{required:true,hint:'6ES7212-1AE40-0XB0、SV660PS2R8I、A9F74210、2966171'})+
        '<p>自动获取厂家技术资料和接线面照片。型号、尺寸、端子及接线位置匹配后加入本机品牌库。</p><div class="oem-step" role="status"></div>',
        async({model})=>{
          if(/^(?:(?:西门子|siemens|simatic)\s*)?(?:PLC$|6ES7|S7[- ]?\d|(?:CPU\s*)?1[25]\d\d|LOGO)/i.test(model)){
            return handle('siemens-parts:'+model)
          }
          const form=dialog.querySelector('form'),status=form.querySelector('.oem-step')
          status.textContent='正在查询原厂规格、安装尺寸和产品图…'
          const [r]=await enrichModels({model})
          if(!form.isConnected||!dialog.open)return
          if(!r?.key||r.reason){
            const ref=r?.reference||await api('manual',{model:r?.code||model})
            if(!form.isConnected)return
            status.innerHTML=esc(ref.evidence)+(ref.url?` <a href="${esc(ref.url)}" target="_blank" rel="noopener noreferrer">查阅原厂资料</a>`:'')
            throw Error(r?.reason||'请核对完整型号')
          }
          const i=brandParts.findIndex(d=>d.catalogId===r.key)
          if(i<0)throw Error('这是安装辅材，可直接按订货号录入库存。')
          s.query=brandParts[i].order;s.brand=s.category='';s.onlyImported=false
          renderLib()
          return handle('product:'+(p.library.length+i))
        },'查询并入库')
    }
    case 'product':{
      const part=allParts(p)[val]
      return modal('品牌库 · '+part.name,productView(part),async()=>choosePart(val),'添加到当前安装面')
    }
    case 'sample':return switchProject(()=>api('new',{sample:true}))
    case 'projects':return projects()
    case 'load':return switchProject(()=>api('load',{id:val,revision:rev}))
    case 'json':return download(p,p.number+'-'+p.cabinet+'-'+p.revision)
    case 'part-import':return modal('导入器件库',`<p>导入一个器件定义或由多个定义组成的 JSON 数组。保留订货号、版本、包络、孔位、端子和相对资源路径，导入后需重新核实资料。</p>
      ${b('part-file','Import','选择器件 JSON','','primary wide')}
      <h4>离线示例</h4><p>示例只含演示尺寸和接点，不含真实厂家资料或宏。</p>
      ${b('part-example','FileDown','下载示例 · 标准端子排与自研控制板','','outline wide')}
      ${b('part-list','FileJson','导出当前工程器件库','','outline wide')}`)
    case 'part-list':return download(p.library,p.number+'-器件库')
    case 'part-example':{
      const demo=await api('new')
      return download(demo.p.library.filter(d=>['terminal','board'].includes(d.kind)),'导入示例-端子排与控制板')
    }
    case 'import':case 'part-file':return openFile(key)
    case 'duplicate':case 'revision':return fork(key==='duplicate')
    case 'save':return save()
    case 'settings':return modal('工程设置',projectFields(p),async fields=>{
      const prev=begin()
      changeObject(p,fields);resetZoom();await commit(prev)
    },'应用设置')
    case 'view':s.view=val;resetZoom();break
    case 'face':s.face=val;resetZoom();if(d&&d.face!==val)s.id='';if(!w)s.right='props';break
    case 'tool':s.tool=val;s.start='';if(val==='wire'){s.right='pins';s.layers.devices=true;s.layers.wires=true}break
    case 'left':s.left=val;s.query='';break
    case 'right':s.right=val;repaint();renderRight(true);return refreshDoorFields($('#inspector'))
    case 'drawer':s.drawer=s.drawer===val?'':val;return renderSheet()
    case 'toggle':s.drawer=s.drawer?'':'wires';return renderSheet()
    case 'feedback':{
      const item=val==='new'?{object:d?.tag||w?.no||p.cabinet,text:'',state:'待处理'}:p.feedback[val]
      return modal('实装反馈',f(item,'object','涉及位号或线号')+f(item,'text','厂方反馈','text',{required:true})+f(item,'state','回填状态',['待处理','已回填','已复核']),async fields=>{
        const prev=begin()
        if(val==='new')p.feedback.push(fields);else p.feedback[val]=fields
        await commit(prev)
      })
    }
    case 'site':{
      const site=a.audit?.sites?.find(t=>t.key===decodeURIComponent(val))
      if(site)return editSite(p,site,{modal,dialog,begin,commit})
      return toast('核对项目已变化，请重新校验',true)
    }
    case 'issues':{
      const before=epoch,check=await api('analyze',{p})
      if(before!==epoch)return
      a=check;s.right='issues'
      renderRight(true)
      const conflicts=a.issues.filter(i=>i.level==='冲突').length
      const sites=a.audit?.sites?.filter(t=>!t.done).length
      if(!conflicts&&sites&&sites===a.issues.length)return toast('结构校验通过 · 现场待核对 '+sites+' 项')
      return toast(!p.devices.length?'请先布置器件':conflicts?'发现 '+conflicts+' 项冲突':'结构校验通过 · '+(a.issues.length-conflicts)+' 项待核实或建议',!!conflicts)
    }
    case 'select':return select(val)
    case 'pins':return select(val,'pins')
    case 'pin':return pickPin(val)
    case 'editpin':return editPin(val)
    case 'place-pins':{
      const pins=structuredClone(d.pins)
      return modal('拖动端子位置 · '+d.tag,'<div id="pinMap"></div><p>选择一个端子拖到目标位置。保存时保留端子编号和接线，重新计算路径。</p>',
        async()=>{
          const prev=begin()
          d.pins=pins;d.confirmed=false
          await commit(prev,'端子位置已更新，已按原接线重新计算路径')
        },'保存位置',()=>pinMapEditor($('#pinMap'),d,pins,0,()=>{},source(d)))
    }
    case 'remove-pin':{
      const prev=begin()
      d.pins.splice(+val,1);d.confirmed=false;s.start='';dialog.close()
      return commit(prev)
    }
    case 'pinrow':return addPinRow()
    case 'photo':{
      const src=source(d),item=product(d)
      return modal(d.tag+' · '+d.name,(src?`<img class="photo-view" src="${esc(src)}" alt="器件正面">`:'')+
        (item&&!d.photoFile?partDetail(d):'')+`<p>${d.photoFile?(src?'已关联本地器件照片。':'照片未找到，请重新关联。'):item?'':d.catalogId?'当前型号与图库不一致，已隐藏原品牌图。':src?'内置拟真图展示同类器件外观，未对应实物型号。':''}请使用裁至外框的正面 PNG 或 JPEG。更换照片不改变端子、孔位和尺寸。</p>
         <label class="field"><span>更换器件正面照片</span><input id="photoFile" type="file" accept=".png,.jpg,.jpeg"></label>`+
         (d.photoFile?f({},'reset','恢复内置外观','check'):''),async fields=>{
        const file=$('#photoFile').files[0]
        if(!file&&!fields.reset)return
        if(file&&!/\.(png|jpe?g)$/i.test(file.name))throw Error('请选择 PNG 或 JPEG 照片')
        const prev=begin()
        d.photoFile=file?await upload(file):''
        await commit(prev,'器件外观已更新')
      },'应用')
    }
    case 'geometry':return geometry()
    case 'collect':{
      const prev=begin()
      const part={...clonePart(d),user:true}
      p.library.push(part);s.left='library'
      return commit(prev,'已存入当前工程器件库')
    }
    case 'replace':return replacement()
    case 'custom':return custom()
    case 'copy':if(d)return choosePart(null,null,null,true);return
    case 'add':return choosePart(val)
    case 'template':return rule()
    case 'delete':{
      if(!d&&!w)return
      return modal('移除 '+(d?.tag||w.no),'<p>'+(d?'关联导线将保留并标记缺失端子。':'将移除这一根导线。')+'可通过撤销恢复。</p>',async()=>{
        const prev=begin()
        if(d)p.devices.splice(p.devices.indexOf(d),1)
        else p.wires.splice(p.wires.indexOf(w),1)
        s.id=s.start='';await commit(prev)
      },'移除')
    }
    case 'undo':return history(undo,redo)
    case 'redo':return history(redo,undo)
    case 'align':{
      const prev=begin(),face=p[d.face]||{w:600,h:500},[width,height]=size(d)
      if(val==='y')d.y=(face.h-height)/2;else d.x=val==='left'?0:(face.w-width)/2
      return commit(prev)
    }
    case 'snap':s.snap=!s.snap;break
    case 'numbers':s.layers.numbers=!s.layers.numbers;if(s.layers.numbers)s.layers.wires=true;break
    case 'fit':resetZoom();return repaint()
    case 'focus':return focus()
    case 'plus':case 'minus':s.zoom=Math.min(14,Math.max(.25,s.zoom*(key==='plus'?1.2:1/1.2)));return repaint()
    case 'break':{
      const prev=begin();d.disabled=!d.disabled
      return commit(prev,d.disabled?'已断开 '+d.tag+'，校验可定位受影响的导线':'已恢复 '+d.tag)
    }
    case 'lock':{
      const prev=begin()
      if(!w.locked&&(!a.routes[w.id].path.length||a.issues.some(i=>i.id===w.id&&i.level==='冲突')))throw Error('请先恢复有效路径')
      w.locked=!w.locked;w.lockPath=w.locked?[...a.routes[w.id].path]:[]
      return commit(prev)
    }
    case 'via':{
      const prev=begin()
      if(w.via.includes(val))w.via=w.via.filter(k=>k!==val);else w.via.push(val)
      return commit(prev)
    }
    case 'eplan':return eplanDialog()
    case 'eplan-import':return eplanDialog('import')
    case 'eplan-export':return eplanDialog('export')
    case 'export':return exportDialog()
    case 'export-saved':return produce('export',true)
    case 'tables':return produce('tables')
    case 'approve':return modal('正式版核对',f(p,'reviewer','电气负责人','text',{required:true})+'<p>核对完成后锁定本版。冲突和待核实项目须先处理。</p>',async fields=>{
      if(a.issues.length)throw Error('仍有 '+a.issues.length+' 项问题，请先校验')
      const formal={...p,...fields,status:'正式'}
      const saved=await api('save',{p:formal,stamp})
      setProject({p:formal,stamp:saved.stamp,analysis:await api('analyze',{p:formal})})
    },'核对并锁定')
    default:return
  }
  render()
}
document.addEventListener('click',e=>{
  const el=e.target.closest('[data-act]')
  if(el&&!el.disabled)handle(el.dataset.act).catch(warn)
})
$('#lib').onchange=e=>{
  const key=e.target.dataset.filter
  if(key!=='category'&&key!=='brand')return
  s[key]=e.target.value
  $('#lib').innerHTML=library(p,s)
  $('#lib').scrollTop=0
}
document.addEventListener('library-updated',()=>{
  if(p&&s.left==='catalog')$('#lib').innerHTML=library(p,s)
})
$('#searchbar').oninput=e=>{s.query=e.target.value;$('#lib').innerHTML=library(p,s)}
document.addEventListener('input',e=>{
  if(e.target.dataset.key?.startsWith('door.'))refreshDoorFields(e.target.closest('form,#inspector'))
})
$('#inspector').onchange=async e=>{
  const input=e.target,key=input.dataset.key
  if(!key)return
  try{
    const prev=begin(),obj=current()
    if(!input.checkValidity())throw Error(input.validationMessage||'参数范围无效')
    setKey(obj,key,read(input))
    if(obj!==p&&key!=='confirmed'&&!['tag','no','x','y','rotation','circuit'].includes(key))obj.confirmed=false
    if(key==='face'){s.face=obj.face;resetZoom()}
    await commit(prev)
  }catch(error){renderRight();warn(error)}
}
function local(e) {
  return new DOMPoint(e.clientX,e.clientY).matrixTransform($('#paper').getScreenCTM().inverse())
}
const canvas=$('#draft')
const editorTools=drawingTools({
  host:$('#two'),bar:$('#view-actions'),surface:canvas,layers:s.layers,
  activate(){s.tool='select';s.start='';renderHead();repaint()},
  redraw(){renderHead();repaint()},
  toPlan:pt=>{
    const box=canvas.getBoundingClientRect()
    return local({clientX:box.left+pt.x,clientY:box.top+pt.y})
  },
  toScreen:pt=>{
    const box=canvas.getBoundingClientRect()
    const q=new DOMPoint(pt.x,pt.y).matrixTransform($('#paper').getScreenCTM())
    return {x:q.x-box.left,y:q.y-box.top}
  },
  plane:pt=>{
    const d=p[s.face]
    return s.face!=='field'&&d&&pt.x>=0&&pt.y>=0&&pt.x<=d.w&&pt.y<=d.h?s.face:null
  },
  frame:(u,v)=>{
    const w=canvas.clientWidth,h=canvas.clientHeight
    const factor=Math.min((w-30)/Math.abs(u.x-v.x),(h-30)/Math.abs(u.y-v.y),14/s.zoom)
    s.dx=(w/2+12+s.dx-(u.x+v.x)/2)*factor-12
    s.dy=(h/2+10+s.dy-(u.y+v.y)/2)*factor-10
    s.zoom*=factor;repaint();renderHead()
  }
})
canvas.onpointerdown=e=>{
  if(e.button>1)return
  const pin=e.target.closest('[data-pin]')?.dataset.pin
  if(pin&&e.button===0&&s.right==='pins'&&s.tool==='select'&&p.status!=='正式'){
    const t=device()?.pins.find(t=>t.id===pin)
    if(t){
      drag={terminal:t,doc:begin(),x:e.clientX,y:e.clientY}
      canvas.setPointerCapture(e.pointerId)
      return
    }
  }
  if(pin){try{Promise.resolve(pickPin(pin)).catch(warn)}catch(err){warn(err)}return}
  const id=e.target.closest('[data-id]')?.dataset.id
  const pos=local(e)
  if(id&&e.button===0){
    select(id,s.tool==='wire'?'pins':'props')
    if(!device()||s.tool==='wire'||p.status==='正式')return
    drag={pos,doc:snapshot(),x:device().x,y:device().y}
  }else drag={pan:true,x:e.clientX,y:e.clientY,dx:s.dx,dy:s.dy}
  canvas.setPointerCapture(e.pointerId)
}
canvas.onpointermove=e=>{
  if(!$('#paper'))return
  const pos=local(e)
  $('#coords').textContent='X  '+Math.round(pos.x)+'    Y  '+Math.round(pos.y)
  if(!drag)return
  if(drag.terminal){
    if(!drag.moved&&Math.hypot(e.clientX-drag.x,e.clientY-drag.y)<4)return
    drag.moved=true
    Object.assign(drag.terminal,pinLocal(device(),pos))
    $('#coords').textContent=drag.terminal.no+'　X '+drag.terminal.x+'　Y '+drag.terminal.y
  }else if(drag.pan){
    s.dx=drag.dx+e.clientX-drag.x;s.dy=drag.dy+e.clientY-drag.y
  }else{
    const step=n=>Math.round(n/(s.snap?5:1))*(s.snap?5:1)
    const d=device()
    d.x=step(drag.x+pos.x-drag.pos.x);d.y=step(drag.y+pos.y-drag.pos.y)
    for(const key of ['x','y']){const el=$('#inspector [name='+key+']');if(el)el.value=d[key]}
    scene?.update(p,a,s.id,s)
  }
  repaint()
}
canvas.onpointerup=canvas.onpointercancel=e=>{
  const prev=drag;drag=null
  if(!prev)return
  if(prev.terminal){
    if(e.type==='pointercancel'){p=prev.doc.doc;render();return}
    if(!prev.moved){Promise.resolve(pickPin(prev.terminal.id)).catch(warn);return}
    device().confirmed=false
    return commit(prev.doc,'已移动端子 '+prev.terminal.no)
  }
  if(prev.pan){
    if(Math.abs(prev.dx-s.dx)+Math.abs(prev.dy-s.dy)<2)select('')
  }else if(device().x!==prev.x||device().y!==prev.y)commit(prev.doc)
}
canvas.onwheel=e=>{
  e.preventDefault()
  const before=s.zoom,rect=canvas.getBoundingClientRect()
  s.zoom=Math.max(.25,Math.min(14,s.zoom*Math.exp(-e.deltaY*.0015)))
  s.dx+=(e.clientX-rect.left-rect.width/2-s.dx-12)*(1-s.zoom/before)
  s.dy+=(e.clientY-rect.top-rect.height/2-s.dy-10)*(1-s.zoom/before)
  repaint()
}
$('#lib').ondragstart=e=>{
  const i=e.target.closest('[data-part]')?.dataset.part
  if(i!=null)e.dataTransfer.setData('application/x-wm-part',i)
}
canvas.ondragover=e=>e.preventDefault()
canvas.ondrop=e=>{
  e.preventDefault()
  const i=e.dataTransfer.getData('application/x-wm-part')
  if(i==='')return
  const pos=local(e)
  try{choosePart(i,pos.x,pos.y)}catch(err){warn(err)}
}
document.addEventListener('keydown',e=>{
  if(dialog.open||!p)return
  if(e.key==='Escape'&&editorTools.escape()){e.preventDefault();renderHead();return}
  const key=e.key.toLowerCase(),mod=e.ctrlKey||e.metaKey
  if(mod&&key==='s'){
    e.preventDefault();document.activeElement.blur();setTimeout(()=>save().catch(warn),50);return
  }
  if(e.target.closest('input,select,textarea'))return
  const action=mod?({z:e.shiftKey?'redo':'undo',y:'redo',d:'copy'})[key]:({delete:'delete',backspace:'delete',escape:'tool:select',f:'focus'})[key]
  if(action){e.preventDefault();handle(action).catch(warn)}
})
new ResizeObserver(repaint).observe(canvas)
async function start(){
  try{setSharedParts((await api('parts-library')).parts)}catch(err){warn(err)}
  const raw=localStorage.getItem(draftKey)
  if(raw)try{
    const data=JSON.parse(raw)
    if(data.dirty||!data.stamp){
      data.analysis=await api('analyze',{p:data.p});setProject(data)
      if(data.dirty)toast('已恢复浏览器暂存的工程')
    }else setProject(await api('load',data.p))
    return
  }catch(err){warn(err)}
  const docs=await api('index')
  const first=dualDemo?docs.find(d=>d.number==='SERVO-DUO'&&d.revision==='R01'):servoDemo?docs.find(d=>d.number==='SERVO-400'&&d.revision==='R01'):wiredDemo||optaDemo||voiceDemo?docs.find(d=>d.number===(voiceDemo?'VCM-AXIS':optaDemo?'OPTA-IO':'VCM-IO')&&d.revision==='R01'):docs[0]
  setProject(first?await api('load',first):await api('new',{sample:dualDemo?'dual':servoDemo?'servo':voiceDemo?'voice':optaDemo?'opta':'wired'}))
}
onMissingPhoto(()=>{
  repaint()
  if(p){$('#lib').innerHTML=library(p,s);renderRight()}
  toast('缺少器件照片，已显示占位外框。可在属性里重新关联。',true)
})
start().then(()=>{
  if(args.get('view')==='training')return handle('training')
  if(args.get('view')==='imported')return handle('only-imported')
  if(args.get('view')==='configure')return handle(({io:'example-io',oem:'example-oem',servo:'example-servo',dual:'example-dual'})[args.get('example')]||'configure')
  if(args.get('view')==='3d')return handle('view:3d')
  if(args.get('view')==='procure')return handle('procure')
  if(['template','issues'].includes(args.get('view')))return handle(args.get('view'))
  if(args.get('view')==='front')return handle('front')
  if(wiredDemo&&p.number==='VCM-IO'&&new URLSearchParams(location.search).get('view')==='connections')
    return handle('connections')
}).catch(warn)
