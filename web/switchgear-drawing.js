// 方案图共用柜列顺序与位号。一次图按功能表达，不生成施工接线。
import {esc} from './ui.js'

const ink='#213c52', muted='#587083', active='#1166a8', copper='#b36d2e'
const line=(x,y,a,b,color=ink,w=1.6,dash='')=>`<path d="M${x} ${y}L${a} ${b}" fill="none" stroke="${color}" stroke-width="${w}" stroke-dasharray="${dash||'none'}"/>`
const rect=(x,y,w,h,fill='white',stroke='none',r=0)=>`<rect x="${x}" y="${y}" width="${w}" height="${h}" fill="${fill}" stroke="${stroke}" rx="${r}"/>`
const circle=(x,y,r,fill=ink,stroke='none')=>`<circle cx="${x}" cy="${y}" r="${r}" fill="${fill}" stroke="${stroke}" stroke-width="1.6"/>`
const text=(x,y,v,size=13,color=ink,bold=false,anchor='middle')=>`<text x="${x}" y="${y}" font-size="${size}" text-anchor="${anchor}" fill="${color}" font-weight="${bold?600:400}">${esc(v)}</text>`
const short=(s,n=11)=>s?.length>n?s.slice(0,n-1)+'…':s
const group=(x,y,svg)=>`<g transform="translate(${x} ${y})">${svg}</g>`
const repeat=(n,fn)=>Array.from({length:n},(_,i)=>fn(i)).join('')
export const volts=n=>n>=1000?n/1000+' kV':n+' V'
export const cabinetFamily=(row,c)=>c.family??row.family
export const seriesLabel=row=>[...new Set(row.cabinets.map(c=>cabinetFamily(row,c)))].join(' + ')
export const isDrawer=(c,family)=>c.role==='out'&&['GCK','GCS','MNS'].includes(family)

function face(c,family,w,h,on){
  const dark='#3c5667', light='#e5ebf0', edge=on?active:'#8295a5'
  const drawers=isDrawer(c,family)
  const high=['KYN28A-12','RMU'].includes(family)
  let s=rect(0,0,100,236,light,edge)+rect(0,225,100,11,dark)
  s+=rect(3,3,94,16,on?active:dark)+rect(6,24,88,46,'#d1dbe3',edge)
  s+=rect(14,30,33,22,dark,ink,1)+rect(18,33,25,12,'#9dd5df')
  s+=repeat(3,i=>circle(57+i*12,37,3.5,['#177b73','#bf463e','#dca037'][i],dark))
  s+=repeat(3,i=>rect(55+i*12,49,6,7,edge))
  if(drawers){
    const n=Math.max(1,Math.min(8,c.qty)),d=150/n
    s+=repeat(n,i=>rect(5,73+i*d,90,d-2,light,edge)+rect(10,77+i*d,5,d-10,dark)+
      rect(23,73+d*(i+.5)-5,23,8,'white',edge)+circle(76,72+d*(i+.5),5,dark))
  }else{
    s+=rect(6,74,88,high?81:146,'#dce4eb',edge)+rect(84,96,4,27,dark)
    if(high)s+=rect(6,158,88,62,'#dde7ed',edge)+circle(50,179,8,dark)
    if(c.role!=='spare'){
      s+=rect(20,88,47,30,'#607989',dark,2)+rect(25,92,37,20,dark)+rect(39,94,10,16,light)
    }
    s+=repeat(5,i=>line(22,195+i*4,77,195+i*4,'#778b99',1.5))
  }
  return `<g transform="scale(${w/100} ${h/236})">${s}</g>`
}

function branch(c){
  const {role}=c
  if(role==='tie'){
    return line(-25,0,-15,0)+line(15,0,25,0)+circle(-15,0,3)+circle(15,0,3)+
      line(-15,0,12,-15)+text(0,24,'母联',12)+text(0,44,'联锁待核',11,muted)
  }
  if(role==='spare')return text(0,60,'预留位',12,muted)
  const source=role==='in'||role==='ring'
  const end=source?-76:111
  let s=circle(0,0,3.7)+line(0,0,0,end)
  if(role==='meter'||role==='pt'){
    return s+circle(0,39,11,'white',ink)+circle(0,55,11,'none',ink)+
      rect(-18,79,36,33,'white',ink,2)+text(0,100,role==='pt'?'VT':'Wh',14,ink,true)
  }
  const sign=source?-1:1
  s+=circle(0,sign*21,2.7)+circle(0,sign*44,2.7)+line(0,sign*24,0,sign*41,'white',4)+line(0,sign*21,13,sign*42)
  s+=text(19,sign*32+4,role==='ring'?'QS':'QF',11,muted,false,'start')
  if(role==='cap'){
    s+=line(-17,82,17,82,ink,2.5)+line(-17,90,17,90,ink,2.5)+line(0,84,0,88,'white',4)+text(0,128,'补偿',11,muted)
  }else{
    if(role!=='ring')s+=circle(0,sign*60,7,'none',ink)+text(15,sign*60+4,'CT',11,muted,false,'start')
    s+=line(-5,end-7,0,end)+line(5,end-7,0,end)
    if(source)s+=text(0,-92,role==='ring'?'环网接口':'电源侧',12,muted)
    else s+=text(0,130,c.qty>1?'× '+c.qty+' 回':'负荷侧',12,muted)
  }
  return s
}

function primary(row,ri,lib,selected){
  const step=142, h=506, n=row.cabinets.length, w=Math.max(470,n*step+54), offset=(w-n*step)/2
  const x=i=>offset+(i+.5)*step, y=191
  let bg='',bus='',art='',begin=offset+4
  row.cabinets.forEach((c,i)=>{
    const on=i===selected, cx=x(i)
    if(c.role==='tie'){
      bus+=line(begin,y,cx-24,y,copper,4)
      begin=cx+24
    }
    if(on)bg+=rect(cx-step*.5+2,5,step-4,h-14,'#ebf5fd','#89bbde',3)
    if(i)bg+=line(cx-step/2,12,cx-step/2,h-15,'#cad6e0',1,'4 5')
    let s=rect(-51,17,102,28,on?active:'#ebf0f4','none',3)+text(0,36,short(c.tag,10),15,on?'white':ink,true)
    const family=cabinetFamily(row,c)
    s+=text(0,65,family+' · '+lib.roles[c.role],family.length>4?11:13,ink,true)+group(0,y,branch(c))
    if(c.feeds)s+=text(0,85,'逐路选型',12,muted)
    else if(c.current)s+=text(0,85,c.current+' A',12,muted)
    s+=line(-56,337,56,337,'#d4dfe8',1)
    s+=group(-25,351,face(c,family,50,108,on))+text(0,483,short(c.name||'—',9),13,on?active:muted)
    art+=pick(ri,i,c,group(cx,0,s+rect(-step/2,0,step,h,'transparent')))
  })
  bus+=line(begin,y,w-offset-4,y,copper,4)
  return {w,h,body:bg+bus+art}
}

function elevation(row,ri,lib,selected){
  const measured=row.cabinets.every(c=>c.width&&c.height)
  const scale=measured?320/Math.max(...row.cabinets.map(c=>c.height)):1
  const widths=row.cabinets.map(c=>measured?c.width*scale:138)
  const total=widths.reduce((a,b)=>a+b,0), w=Math.max(530,total+124)
  let x=(w-total)/2, body=line(x-22,395,x+total+22,395,ink,1.4)
  row.cabinets.forEach((c,i)=>{
    const cw=widths[i],ch=measured?c.height*scale:320
    const font=Math.min(14,Math.max(7,cw*.14))
    const family=cabinetFamily(row,c)
    let s=group(x,394-ch,face(c,family,cw,ch,i===selected))
    if(cw>26){
      s+=text(x+cw/2,43,short(c.tag,Math.max(2,Math.floor(cw/font))),font,i===selected?active:ink,true)
      s+=text(x+cw/2,62,family,Math.min(12,(cw-3)/(family.length*.66)),muted)
    }
    s+=line(x,404,x,431,muted,1)+line(x,426,x+cw,426,muted,1)
    if(cw>45)s+=text(x+cw/2,420,c.width||'待确认',12,muted)
    if(cw>76)s+=text(x+cw/2,452,lib.roles[c.role]+(c.qty>1?' ×'+c.qty:''),12,ink)
    body+=pick(ri,i,c,s+rect(x,28,cw,425,'transparent'))
    x+=cw
  })
  body+=line(x,404,x,431,muted,1)+text(w/2,485,measured?'柜列净宽 '+Number((total/scale).toFixed(1))+' mm':'等宽示意 · 填齐柜宽和柜高后按比例排列',13,muted)
  return {w,h:508,body}
}
function pick(r,i,c,body){
  return `<g role="button" tabindex="0" aria-label="选择 ${esc(c.tag)}" data-pick="${r}:${i}" style="cursor:pointer"><title>${esc(c.tag+' '+c.name)}</title>${body}</g>`
}

function secondary(c,lib,items){
  const w=762,h=432
  const functions={
    switch:['操作请求','许可与闭锁条件','分合闸执行','位置反馈'],
    ct:['电流采样','变比与极性核对','测量或保护','电流指示'],
    vt:['电压采样','变比与极性核对','电压测量','电压指示'],
    meter:['计量输入','计量单元','数据采集','电量显示'],
    cap:['补偿支路','投切反馈','运行监测','状态显示'],
    controller:['测量信号','补偿控制器','投切许可','投切请求'],
    relay:['保护采样','保护判据','跳闸请求','动作记录']
  }
  let body=text(32,39,c.tag+'  /  '+lib.roles[c.role]+'   '+short(c.name,23),19,ink,true,'start')
  const rows=items.filter(i=>functions[i.part])
  if(!rows.length)body+=text(w/2,193,'预留柜暂无二次功能单元',16,muted)
  rows.forEach((item,i)=>{
    const y=93+i*90
    body+=text(32,y-14,short(item.name+'   '+(item.spec||'型号待确认'),44),13,muted,false,'start')
    functions[item.part].forEach((name,j)=>{
      const x=32+j*185
      body+=rect(x,y,142,42,j===1?'#deeffd':'#f0f5f8','#9bb3c5',3)+text(x+71,y+26,name,14,ink,true)
      if(j)body+=line(x-43,y+21,x-3,y+21,active)+line(x-10,y+16,x-3,y+21,active)+line(x-10,y+26,x-3,y+21,active)
    })
  })
  body+=text(32,403,'功能框图 · 端子、控制电源、联锁条件与保护定值均待工程确认。',13,muted,false,'start')
  return {w,h,body}
}

// 箱变两侧分图排布，在每页顶部保留同一条 T1 接口索引。
function station(svg,p,selected){
  const w=Math.max(svg.w,650),mid=w/2
  const source=p.rows[0].cabinets.filter(c=>c.role==='out')
  const load=p.rows[1].cabinets.filter(c=>c.role==='in')
  let header=line(mid-125,25,mid+125,25,copper,2)
  for(const [i,ports] of [source,load].entries()){
    const index=p.rows[i].cabinets.indexOf(ports[0])
    const title=(i?'低压进线':'高压出线')+' · '+volts(p.rows[i].voltage)
    const tag=ports.length===1&&ports[0].qty===1?short(ports[0].tag,10):'接口待核对'
    const inner=rect(-104,3,208,44,i===selected?'#dfedfa':'#f4f7fa',i===selected?active:'#c5d4de',2)+
      text(0,20,title,13,ink,true)+text(0,38,tag,12,muted)
    const block=group(mid+(i?210:-210),0,inner)
    header+=index===-1?block:pick(i,index,ports[0],block)
  }
  const kva=p.transformer.kva
  header+=rect(mid-77,3,154,44,'#fff7ed','#d4b790',2)+text(mid,20,'T1 · 变压器',13,ink,true)+
    text(mid,38,kva?kva+' kVA':'容量待确认',12,muted)
  return {w,h:svg.h+58,body:header+group((w-svg.w)/2,58,svg.body)}
}

export function drawing(mode,p,a,lib,ri,ci,feedIndex=0){
  const row=p.rows[ri], c=row.cabinets[ci]
  const feed=c.feeds?.[feedIndex]
  const selected=feed?{...c,name:`第 ${feedIndex+1} 路 · ${feed.name}${feed.current?' · '+feed.current+' A':''}`}:c
  let svg=mode==='secondary'?secondary(selected,lib,a.items.filter(it=>it.row===ri&&it.cabinet===ci&&it.extra==null&&(it.feed==null||it.feed===feedIndex))):
      mode==='front'?elevation(row,ri,lib,ci):primary(row,ri,lib,ci)
  if(mode==='primary'&&p.transformer)svg=station(svg,p,ri)
  const code=short(p.code,Math.max(8,Math.floor((svg.w-350)/13)))
  const family=mode==='secondary'?cabinetFamily(row,c):seriesLabel(row)
  const title=`${code} / ${a.summary[ri].label} / ${family} · ${volts(row.voltage)}`
  const caption=mode==='primary'?'一次系统示意图':mode==='secondary'?'二次功能图':'柜列正视图'
  return `<svg xmlns="http://www.w3.org/2000/svg" width="${svg.w}" height="${svg.h+77}" viewBox="0 0 ${svg.w} ${svg.h+77}" font-family="Microsoft YaHei, sans-serif" aria-label="${caption}">
    ${rect(0,0,svg.w,svg.h+77,'white')}${text(20,26,title,13,ink,true,'start')}${text(svg.w-18,26,caption,13,muted,false,'end')}
    ${line(16,40,svg.w-16,40,'#bccdd9',1)}${group(0,44,svg.body)}
    ${line(16,svg.h+45,svg.w-16,svg.h+45,'#bccdd9',1)}
    ${text(18,svg.h+65,short(p.title,Math.min(40,Math.floor(svg.w/12)-18)),12,muted,false,'start')}
    ${text(svg.w-18,svg.h+65,'方案草稿 · 非施工图',12,'#955618',false,'end')}</svg>`
}
