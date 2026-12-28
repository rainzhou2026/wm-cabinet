export const uid=()=>crypto.randomUUID()
export const faces={panel:'安装板',door:'柜门',field:'现场'}
export const doorSplit=door=>door.mode==='double'?(door.split??door.w/2):null
export const doorSide=(p,d)=>!doorSplit(p.door)||d.face!=='door'?'':d.x+size(d)[0]/2>=doorSplit(p.door)?'right':'left'
export const colors={'棕色':'#915232','黄绿双色':'#338440','青色':'#048c9b','红色':'#d45045','蓝色':'#2273d0','绿色':'#06976c','紫色':'#9263d9','橙色':'#ec8832','黑色':'#303b49','黄色':'#d9ae13','白色':'#f9fcff','灰色':'#778899','粉色':'#d95a9b'}
export const size=d=>d.rotation%180?[d.h,d.w]:[d.w,d.h]
export function world(d,p) {
  const [x,y]=[[p.x,p.y],[d.h-p.y,p.x],[d.w-p.x,d.h-p.y],[p.y,d.w-p.x]][d.rotation/90]
  return [d.x+x,d.y+y]
}
export function pinLocal(d,point){
  const a=point.x-d.x,b=point.y-d.y
  const [x,y]=[[a,b],[b,d.h-a],[d.w-a,d.h-b],[d.w-b,a]][d.rotation/90]
  const bound=(v,max)=>Math.min(max,Math.max(0,Math.round(v*100)/100))
  return {x:bound(x,d.w),y:bound(y,d.h)}
}
export function pinMap(p){
  return new Map(p.devices.flatMap(d=>d.pins.map(t=>[t.id,{d,t,label:d.tag+':'+t.no,detail:d.tag+':'+t.no+' · '+t.layer+'层'+t.side}])))
}
export function nextNo(objects,key,prefix,digits=1) {
  const used=new Set(objects.map(d=>d[key]))
  let n=1
  while(used.has(prefix+String(n).padStart(digits,'0')))n++
  return prefix+String(n).padStart(digits,'0')
}
export function clonePart(source) {
  const d=structuredClone(source)
  d.id=uid()
  d.pins.forEach(t=>t.id=uid())
  return d
}
export function replacePart(old,source) {
  const d=clonePart(source)
  for(const k of ['id','tag','x','y','rotation','face','circuit','supplier'])d[k]=old[k]
  const match=(a,b)=>a.no===b.no&&a.layer===b.layer&&a.side===b.side
  const unmatched=[]
  for(const t of old.pins){
    const found=d.pins.filter(pt=>match(t,pt))
    if(found.length===1&&old.pins.filter(pt=>match(t,pt)).length===1) found[0].id=t.id
    else unmatched.push(t)
  }
  return {d,unmatched}
}
export function wire(p,from,to) {
  const map=pinMap(p),a=map.get(from)?.d.face,b=map.get(to)?.d.face
  const stage=[a,b].includes('field')?'现场接线':a!==b?'过门装配':'柜内装配'
  return {id:uid(),no:nextNo(p.wires,'no','W',3),from,to,signal:'',color:'',area:null,material:'',bundle:'',cable:'',core:'',note:'',stage,
    extraA:null,extraB:null,slack:null,included:false,confirmed:false,locked:false,via:[],lockPath:[]}
}
export function template(p,idX,idH) {
  const x=p.devices.find(d=>d.id===idX),h=p.devices.find(d=>d.id===idH)
  const sim=x?.model==='DEMO-X'&&h?.model==='DEMO-H'&&x.brand==='演示'&&h.brand==='演示'
  if(!x||!h||x.face!=='panel'||h.face!=='door')return [{status:'冲突',text:'请选择安装板端子排和柜门指示灯'}]
  if((!sim&&(!x.confirmed||!h.confirmed))||x.model!==p.rules.models?.[0]||h.model!==p.rules.models?.[1]){
    return [{status:'冲突',text:'请核对型号与资料，模板适用 '+p.rules.models?.join(' / ')}]
  }
  const temp={...p,wires:[...p.wires]}
  return p.rules.roles.map(([a,b])=>{
    const left=x.pins.filter(t=>t.role===a),right=h.pins.filter(t=>t.role===b)
    if(left.length!==1||right.length!==1)return {status:'冲突',text:a+' → '+b+' · 角色缺失或不唯一'}
    const [l,r]=[left[0],right[0]]
    const text=x.tag+':'+l.no+' → '+h.tag+':'+r.no
    const uses=(w,t)=>[w.from,w.to].includes(t.id)
    const existing=temp.wires.find(w=>uses(w,l)&&uses(w,r))
    if(existing)return {status:'保留',text:text+' · '+existing.no+(existing.locked?'（已锁定）':'')}
    if([l,r].some(t=>t.capacity==null||temp.wires.filter(w=>uses(w,t)).length>=t.capacity))
      return {status:'冲突',text:text+' · 端子容量不足或未知'}
    const w=wire(temp,l.id,r.id)
    w.signal=a
    temp.wires.push(w)
    return {status:'新增',text:text+' · '+w.no,wire:w}
  })
}
