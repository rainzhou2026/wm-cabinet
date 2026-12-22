import {api, esc} from './ui.js'

function table(rows) {
  if (!rows.length) return '<div class="empty">添加工程器件或录入已有硬件后，可在此查看采购缺口。</div>'
  return `<table><thead><tr>
    <th>订货号 / 完整型号</th><th>名称 / 位号</th><th>需求</th><th>已有</th>
    <th>抵扣</th><th>缺口</th><th>备用</th><th>单位</th><th>原供货归属</th><th>状态</th>
  </tr></thead><tbody>${rows.map(r=>{
    const supply=[['甲供',r.owner],['自备',r.site],['厂购',r.factory],['待核',r.unknown]]
      .filter(([,q])=>q).map(([name,q])=>name+' '+esc(q)).join('<br>')
    const details=[r.brand, r.model!==r.order && r.model, !r.order && r.size && r.size+' mm'].filter(Boolean)
    return `<tr>
      <td><b>${esc(r.order||'订货号待核')}</b><small>${esc(details.join(' · '))}</small></td>
      <td>${esc(r.name)}<small>${esc(r.tags)}</small>${r.note?'<small>'+esc(r.note)+'</small>':''}</td>
      <td>${esc(r.demand)}</td><td>${esc(r.stock)}</td><td>${esc(r.used)}</td>
      <td class="${r.shortage?'proc-gap':''}">${esc(r.shortage)}</td><td>${esc(r.spare)}</td>
      <td>${esc(r.unit)}</td><td>${supply}</td>
      <td><span class="badge ${r.status.includes('待')?'amber':''}">${esc(r.status)}</span></td>
    </tr>`
  }).join('')}</tbody></table>`
}

export async function openProcurement(p,save) {
  const dialog=document.createElement('dialog')
  dialog.className='procurement'
  dialog.setAttribute('aria-labelledby','proc-title')
  dialog.innerHTML=`<form>
    <div class="modalhead"><h2 id="proc-title">已有硬件与采购缺口</h2>
      <button type="button" aria-label="关闭">关闭</button></div>
    <div class="proc-input">
      <label>需求说明<textarea name="requirement" rows="4" placeholder="记录功能、数量和安装条件"></textarea></label>
      <label>已有硬件<textarea name="stock" rows="4" placeholder="每行输入订货号或完整型号和数量&#10;XB5AA31 2&#10;XB5AVB3 1" spellcheck="false"></textarea></label>
    </div>
    <small class="proc-help">数量可用空格、逗号或制表符分隔，省略时按 1 计。已有数量含甲供和现场自备，先预留再抵扣厂购。需求说明不改变器件和接线。</small>
    <div class="proc-summary" aria-live="polite"></div>
    <div class="proc-results scroll"></div>
    <div class="modalfoot"><span role="alert"></span><span class="space"></span>
      <button type="button" class="outline">取消</button>
      <button type="submit" class="primary">保存到工程</button></div>
  </form>`
  const form=dialog.querySelector('form'),fields=form.elements
  const panel=dialog.querySelector('.proc-results'),info=dialog.querySelector('.proc-summary')
  const error=dialog.querySelector('[role=alert]'),submit=form.querySelector('[type=submit]')
  fields.stock.value=p.stock||''
  fields.requirement.value=p.requirement||''
  const read=()=>({stock:fields.stock.value,requirement:fields.requirement.value})
  let timer,version=0,saving=false
  async function preview(id){
    try{
      const {rows,summary:s}=await api('procure',{p:{...p,...read()}})
      if(id!==version)return
      info.textContent=`需求 ${s.required} 项　缺口 ${s.shortage} 项　备用 ${s.spare} 项　待核 ${s.pending} 项　待匹配 ${s.unmatched} 项`
      panel.innerHTML=table(rows)
      submit.disabled=false
    }catch(err){
      if(id!==version)return
      error.textContent=err.message
      info.textContent='无法计算当前缺口'
      panel.replaceChildren()
    }
  }
  function refresh(initial){
    const id=++version
    clearTimeout(timer)
    submit.disabled=true
    error.textContent=''
    info.textContent='正在计算采购缺口…'
    if(initial)return preview(id)
    timer=setTimeout(()=>preview(id),220)
  }
  form.oninput=()=>refresh(false)
  form.onsubmit=async e=>{
    e.preventDefault()
    if(submit.disabled)return
    saving=true
    for(const el of fields)el.disabled=true
    try{await save(read()); dialog.close()}
    catch(err){error.textContent=err.message}
    finally{saving=false; for(const el of fields)el.disabled=false}
  }
  for(const btn of form.querySelectorAll('[type=button]'))btn.onclick=()=>dialog.close()
  dialog.onkeydown=e=>e.stopPropagation()
  dialog.oncancel=e=>{if(saving)e.preventDefault()}
  dialog.onclose=()=>{++version;clearTimeout(timer);dialog.remove()}
  document.body.append(dialog)
  dialog.showModal()
  await refresh(true)
}
