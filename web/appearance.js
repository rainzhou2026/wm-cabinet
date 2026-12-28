// 目录、缩略图和三维贴图共用外观。工程接点和开孔始终由工程定义。
import {api} from './ui.js'
import {projectFront} from './projection.js'
const pictures=new Map()
const sources=new Map()
const photos=new Map()
const missing=new Set()
export let brandParts=[]
export let sharedParts=[]
export function setSharedParts(parts){sharedParts=parts.filter(d=>!d.pendingSize)}
let products={}
export function product(d){
  const item=products[d?.catalogId]
  return item&&['brand','order','model'].every(k=>item[k]===d[k]||(k==='order'&&d.catalogId==='mean-dr'&&!d.order))?item:null
}
export function allParts(p){return p.library.concat(brandParts,sharedParts)}
async function load(src){
  const image=new Image()
  image.src=src
  await image.decode()
  return image
}
async function tileImage(key,img,crop,product=null){
  const [x,y,w,h]=crop||[0,0,img.width,img.height]
  const tile=document.createElement('canvas')
  const [fw,fh]=product?.size||[w,h]
  const k=Math.min(760,Math.max(w,h))/Math.max(fw,fh)
  tile.width=Math.round(fw*k);tile.height=Math.round(fh*k)
  const ctx=tile.getContext('2d')
  ctx.imageSmoothingQuality='high'
  if(product?.panes)projectFront(ctx,img,product.panes)
  else ctx.drawImage(img,x,y,w,h,0,0,tile.width,tile.height)
  pictures.set(key,tile)
  const blob=await new Promise(resolve=>tile.toBlob(resolve))
  if(blob)sources.set(key,URL.createObjectURL(blob))
}
async function loadDemo(){
  const [regions,atlas]=await Promise.all([fetch('./parts.json').then(r=>r.json()),load('./parts.png')])
  await Promise.all(Object.entries(regions).map(([key,crop])=>tileImage(key,atlas,crop)))
}
export const faceSource=d=>sources.get('face/'+d.catalogId)
function pathFor(item,name){
  return item.storedImages?.includes(name)?'/oem/'+item.localKey+'/'+name:'./products/'+name
}
async function register({products:entries,parts}){
  const originals=new Map()
  await Promise.all(Object.entries(entries).map(async([id,item])=>{
    if(products[id]&&pictures.has('product/'+id))return
    try{
      if(item.faceImage){
        const face=await load(pathFor(item,item.faceImage))
        await tileImage('face/'+id,face,item.faceCrop)
      }
      const path=pathFor(item,item.image)
      if(!originals.has(path))originals.set(path,load(path))
      await tileImage('product/'+id,await originals.get(path),item.crop,item)
    }catch{console.warn('缺少品牌图片',item.model)}
  }))
  Object.assign(products,entries)
  const loaded=new Set(brandParts.map(d=>d.catalogId))
  const extra=parts.filter(d=>!loaded.has(d.catalogId))
  brandParts.push(...extra)
  if(extra.length)document.dispatchEvent(new Event('library-updated'))
}
export async function enrichModels(fields){
  const data=await api('enrich',fields)
  if(data.parts.length)await register(data)
  return data.records
}
async function loadProducts(){await register(await api('catalog'))}
await Promise.all([loadDemo().catch(console.warn),loadProducts().catch(console.warn)])
export function appearanceKey(d){
  if(d.photoFile)return d.photoFile
  if(d.catalogId)return product(d)?'product/'+d.catalogId:''
  return d.kind
}
export function source(d){
  if(d.photoFile)return missing.has(d.photoFile)?'':'/'+d.photoFile
  return sources.get(appearanceKey(d))||''
}
export function onMissingPhoto(refresh){
  document.addEventListener('error',event=>{
    const path=event.target.getAttribute?.('src')||event.target.getAttribute?.('href')||''
    if(!path.startsWith('/assets/')||missing.has(path.slice(1)))return
    missing.add(path.slice(1))
    refresh()
  },true)
}
export async function surfaceImage(d,face=false){
  if(face&&!d.photoFile&&product(d)?.faceImage)return pictures.get('face/'+d.catalogId)
  if(!d.photoFile)return pictures.get(appearanceKey(d))||null
  if(missing.has(d.photoFile))return null
  if(!photos.has(d.photoFile))photos.set(d.photoFile,load(source(d)).catch(()=>null))
  return photos.get(d.photoFile)
}
