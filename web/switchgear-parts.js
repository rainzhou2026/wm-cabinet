import {api,esc,options} from './ui.js'

export function newFeed(c,i){
  const removeBody=values=>Object.fromEntries(Object.entries(values).filter(([k])=>k!=='body'))
  return {name:(c.name||'出线').slice(0,36)+' '+String(i+1).padStart(2,'0'),current:c.current,
    specs:removeBody(c.specs),prices:removeBody(c.prices)}
}

const input=(name,label,value='',attrs='maxlength="80"')=>`<label><span>${esc(label)}</span>
  <input name="${name}" value="${esc(value)}" ${attrs}></label>`
const amount='type="number" min="0" max="999999999" step=".01" placeholder="待询价"'

export function editFeeds(c,items,modal,save){
  const parts=items.filter(it=>it.extra==null&&it.part!=='body'&&(!c.feeds||it.feed===0))
  const feeds=c.feeds??Array.from({length:c.qty},(_,i)=>newFeed(c,i))
  const cards=feeds.map((f,i)=>`<fieldset><legend>第 ${i+1} 路</legend><div class="fields">
    ${input('name'+i,'回路名称',f.name,'maxlength="40" required')}
    ${input('current'+i,'回路电流 / A',f.current,'type="number" min=".01" max="100000" step=".01" placeholder="待确认"')}
    ${parts.map(({part:k,name})=>input(k+i,name+'型号',f.specs[k])+input('price'+k+i,'单价 / 元',f.prices[k],amount)).join('')}
    </div></fieldset>`).join('')
  modal(c.tag+' · 逐路选型与报价',`<div class="feed-list">${cards}</div>
    <p>每路单独计价，柜体只计一面。未填的单价保留为待询价。修改前请核对回路数。</p>`,
    '保存各回路',values=>save(feeds.map((f,i)=>{
      const feed={name:values['name'+i].trim(),current:Number(values['current'+i])||null,specs:{},prices:{}}
      for(const {part:k} of parts){
        feed.specs[k]=values[k+i].trim()
        const price=values['price'+k+i]
        if(price!=='')feed.prices[k]=Number(price)
      }
      return feed
    })))
}

export async function editExtra(c,index,modal,save){
  const entry=c.extras?.[index]??{unit:'件',qty:1}
  const [mine,stock]=await Promise.all([api('parts-library'),api('catalog')])
  const describe=d=>[d.name,d.brand,d.model,d.order].filter(Boolean).join(' · ')
  const parts=[...mine.parts.filter(d=>!d.pendingSize),...stock.parts]
  const count=mine.parts.filter(d=>!d.pendingSize).length
  modal(c.tag+(index==null?' · 从器件库加料':' · 编辑补充器件'),`<div class="fields">
    <label class="wide"><span>搜索我的器件和品牌库</span><input type="search" id="part-query" placeholder="名称、品牌、型号或订货号"></label>
    <label class="wide"><select id="part-options" aria-label="选择器件"></select></label>
    ${input('name','器件名称',entry.name,'required maxlength="80"')}
    ${input('brand','品牌',entry.brand,'maxlength="165"')}
    ${input('model','型号',entry.model,'maxlength="165"')}
    ${input('order','订货号',entry.order,'maxlength="165"')}
    ${input('qty','本柜数量',entry.qty,'required type="number" min="1" max="100000" step="1"')}
    ${input('unit','单位',entry.unit,'required maxlength="8"')}
    ${input('price','单价 / 元',entry.price,amount)}
    </div><p>补充器件按本柜总数量计入报价，不随回路数倍增。请避免与主开关等已有项目重复计价。</p>`,'计入本柜清单',
    f=>save({name:f.name.trim(),model:f.model.trim(),brand:f.brand.trim(),order:f.order.trim(),qty:+f.qty,unit:f.unit.trim(),price:f.price===''?null:+f.price}))
  const query=document.querySelector('#part-query'),select=document.querySelector('#part-options')
  const norm=s=>s.toUpperCase().replace(/[\s-]+/g,'')
  function filter(){
    const matches=parts.flatMap((d,i)=>norm(describe(d)).includes(norm(query.value))?
      [['part'+i,(i<count?'我的器件':'品牌库')+' · '+describe(d)]]:[])
    select.innerHTML=options(Object.fromEntries([['',matches.length?'选择器件或手动填写':'未找到匹配项，可手动填写'],...matches]),'')
  }
  query.oninput=filter
  select.onchange=()=>{
    if(!select.value)return
    const part=parts[+select.value.slice(4)]
    for(const k of ['name','model','brand','order'])select.form.elements.namedItem(k).value=part[k]||''
    select.form.elements.namedItem('price').value=''
  }
  filter()
}
