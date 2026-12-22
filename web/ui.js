import icons from './vendor/icons.js'
export const $=s=>document.querySelector(s)
export const $$=s=>Array.from(document.querySelectorAll(s))
export const esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]))
export const icon=(name,n=16)=>`<svg class="ico" width="${n}" height="${n}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-linecap="round" stroke-linejoin="round" stroke-width="1.8" aria-hidden="true">${icons[name]||''}</svg>`
export const button=(act,ic,txt='',title='',css='',disabled=false)=>`<button type="button" data-act="${esc(act)}" class="${css}" title="${esc(title||txt)}" aria-label="${esc(title||txt)}" ${disabled?'disabled':''}>${ic?icon(ic):''}${txt?`<span>${esc(txt)}</span>`:''}</button>`
export const options=(vals,v)=>Object.entries(Array.isArray(vals)?Object.fromEntries(vals.map(k=>[k,k])):vals).map(([k,label])=>`<option value="${esc(k)}" ${String(v)===k?'selected':''}>${esc(label)}</option>`).join('')
export function field(o,k,label,type='text',opts={}){
  const v=k.split('.').reduce((a,key)=>a?.[key],o)
  const attr=`name="${k}" data-key="${k}" ${opts.disabled?'disabled':''} ${opts.required?'required':''}`
  if(type==='check')return `<label class="check ${opts.cls||''}"><input type="checkbox" ${attr} ${v?'checked':''}> ${esc(label)}</label>`
  const tag=typeof type==='object'?`<select ${attr}>${options(type,v)}</select>`:`<input ${attr} type="${type}" value="${esc(v)}" placeholder="${esc(opts.hint??'待核实')}" ${type==='number'?'step="any" min="'+(opts.min??0)+'"':''} ${opts.list?'list="'+opts.list+'"':''}>`
  return `<label class="field ${opts.cls||''}"><span>${esc(label)}</span>${tag}</label>`
}
export function read(input){
  if(input.type==='number')return input.value===''?null:input.valueAsNumber
  return input.type==='checkbox'?input.checked:input.value.trim()
}
export function setKey(o,k,v){
  const path=k.split('.'),last=path.pop()
  const dest=path.reduce((a,b)=>a[b],o)
  dest[last]=last==='rotation'?Number(v):v
}
export const readFields=element=>Object.fromEntries(Array.from(element.querySelectorAll('[data-key]')).map(el=>[el.dataset.key,read(el)]))
export function toast(msg,bad=false){
  const node=$('#toast')
  node.textContent=msg
  node.className=bad?'show bad':'show'
  clearTimeout(toast.timer)
  toast.timer=setTimeout(()=>node.className='',bad?5500:3000)
}
export async function api(key,data={}){
  const res=await fetch('/api/'+key,{method:'POST',headers:{'Content-Type':'application/json','X-Workbench':'local'},body:JSON.stringify(data)})
  const out=await res.json()
  if(!res.ok)throw Error(out.error||'操作失败')
  return out
}
export async function upload(file){
  const ext=file.name.split('.').pop().toLowerCase()
  const res=await fetch('/asset/'+ext,{method:'POST',headers:{'X-Workbench':'local'},body:file})
  const body=await res.json()
  if(!res.ok)throw Error(body.error||'模型导入失败')
  return body.file
}
