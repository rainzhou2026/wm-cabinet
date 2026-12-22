import {visiblePart} from './draft-tools.js'
import {wireDiameter} from './cable.js'
import {colors,world,pinMap} from './model.js'
export const hue=w=>Object.hasOwn(colors,w.color)?colors[w.color]:'#476177'
const ink='#193048'
function box(ctx,x,y,w,h,r,fill){
  ctx.fillStyle=fill;ctx.beginPath();ctx.roundRect(x,y,w,h,r);ctx.fill()
}
function caption(c,str,x,y,w,h,color=ink,bg='#fffe',size=h*.68){
  box(c,x-w/2,y-h/2,w,h,.8,bg)
  c.save()
  c.translate(x,y);c.scale(size/32,size/32)
  c.fillStyle=color;c.font='bold 32px "SFMono-Regular",Consolas,Arial,"PingFang SC","Hiragino Sans GB","Microsoft YaHei",sans-serif'
  c.textAlign='center';c.textBaseline='alphabetic'
  const m=c.measureText(str)
  c.fillText(str,0,(m.actualBoundingBoxAscent-m.actualBoundingBoxDescent)/2,(w-1)*32/size)
  c.restore()
}
function pathOf(points){
  const path=new Path2D()
  const p=points[0]
  path.moveTo(p.x,p.y)
  for(let i=1;i<points.length-1;i++){
    const a=points[i-1],b=points[i],d=points[i+1]
    const r=Math.min(2.4,Math.hypot(a.x-b.x,a.y-b.y)*.38,Math.hypot(b.x-d.x,b.y-d.y)*.38)
    path.arcTo(b.x,b.y,d.x,d.y,r)
  }
  const last=points.at(-1);path.lineTo(last.x,last.y)
  return path
}
// 展开图和 PDF 共用安装坐标，操作面单独取原厂门外图。
// 在柜门背面空白区展开两只 CN1，针号和线号始终来自当前工程。
function axisDetails(c,p,view,strip,text){
  const pins=pinMap(p),byTag=tag=>p.devices.find(d=>d.tag===tag)
  const items=new Map(view.items.filter(i=>i.mode!=='face').map(i=>[i.tag,i]))
  const lead=new Map()
  for(const w of p.wires)for(const [a,b] of [[w.from,w.to],[w.to,w.from]]){
    lead.set(a,{w,end:pins.get(b)?.label||'缺失'})
  }
  const blue='#244b64',teal='#05766e'
  for(let i=0;i<2;i++){
    const n=i+1, key='U'+n, label='XY'[i], d=byTag(key)
    if(!d)continue
    const x=78+i*508, y=338
    strip(x,y,483,304,label+' 轴     /     '+key+'    ·    '+d.model+'     /     CN1 母座正视与公头焊线侧')
    const cn=d.pins.filter(t=>t.no.startsWith('CN1:')),xs=cn.map(t=>t.x),ys=cn.map(t=>t.y)
    const norm=(x,a)=>(x-Math.min(...a))/(Math.max(...a)-Math.min(...a)||1)
    box(c,x+16,y+34,82,247,17,'#274354')
    for(const t of cn){
      const u=x+32+norm(t.x,xs)*49,v=y+50+norm(t.y,ys)*216
      const live=lead.has(t.id)
      caption(c,t.no.slice(4),u,v,13.3,12,live?'#0b373a':'#c7dbe5',live?'#6df6ce':'#163347',8.4)
    }
    for(const [name,l] of [['针号',119],['线号',169],['转接端子',232],['信号',326]])text(name,x+l,y+40,92,9.8,blue)
    const sorted=cn.filter(t=>lead.has(t.id)).sort((a,b)=>+a.no.slice(4)-b.no.slice(4))
    const line=Math.min(22,224/Math.max(1,sorted.length))
    sorted.forEach((t,j)=>{
      const {w,end}=lead.get(t.id),v=y+62+j*line
      if(j%2===0)box(c,x+110,v-line*.45,361,line*.9,1,'#ecf5f9')
      caption(c,t.no.slice(4),x+130,v,22,line*.67,'#073d3b','#9ae6d7',9.6)
      box(c,x+158,v-5,3,10,1,hue(w))
      text(w.no,x+169,v,53,10.5)
      text(end,x+232,v,85,10)
      text(w.signal.replace(label+' 轴 ',''),x+326,v,137,10)
    })
    text(key+'-CN1    /    AWG24 屏蔽双绞线    ·    两端接 PE',x+116,y+283,346,9.4,teal)
  }
  const y=673
  strip(78,y,991,194,'端子与回路索引     /     '+p.number)
  const table=[['A1','G1','QF1','KM1','QF2','QF3'],['U1','M1','U2','M2','KA7','HL6']]
  table.forEach((tags,k)=>tags.forEach((tag,i)=>{
    const d=byTag(tag), x=96+k*301,at=y+39+i*24
    if(!d)return
    caption(c,tag,x+15,at,32,15,'white',blue,9.7)
    text(d.circuit,x+39,at,98,9.6)
    text(d.kind==='drive'?d.model:d.order,x+140,at,143,9.2)
  }))
  for(const [i,s] of ['X 轴    PTO1    Q0.0 / Q0.1      使能 Q0.4    复位 Q0.6','Y 轴    PTO2    Q0.2 / Q0.3      使能 Q0.5    复位 Q0.7',
    'SB4 请求上电    ·    SB5 断电    ·    SB2 普通停止',
    'KA2 / KA4 串联切断 KM1，外部急停链设在进线侧',
    '浅绿为已接针脚    ·    黄条为固定桥接片    ·    交叉不接',
    '端子按接线侧标注，电机采用原厂系列接头示意'].entries()){
    text(s,712,y+39+i*24,340,i<2?10.3:9.7,i<2?teal:blue)
  }
  const foot=view.areas.at(-1).y
  for(let j=0;j<2;j++){
    const x=44+j*525
    text('XY'[j]+' 轴     /     U'+(j+1)+'  →  M'+(j+1),x,foot+42,420,12,teal)
    for(let k=0;k<2;k++){
      const name='CB'+(1+j*2+k),order=p.extras.find(e=>e.tag===name)?.order||'待选'
      text(name+(k?'    编码器     ':'    动力线     ')+order,x,foot+72+k*23,415,10.7)
    }
    text('动力插头    4 白 U    3 黑 V    2 红 W    1 黄绿 PE',x,foot+121,438,9.7,blue)
    const part=items.get('M'+(j+1))
    if(part)text('XY'[j]+' 轴   M'+(j+1),part.x-112,foot+82,96,13,teal)
  }
  const bp=p.airGuide,plate=view.areas.find(a=>a.label.startsWith('安装板'))
  if(bp&&plate){
    const x=plate.x+bp.x,y=plate.y+30+bp.y
    box(c,x,y,bp.w,bp.h,1,'#527078')
    caption(c,'BP1   导风板',x+bp.w/2,y+10,83,12,'#ffffff','#476573',8.5)
  }
}

function unfolded(c,p,images,view,layers){
  const devices=new Map(p.devices.map(d=>[d.id,d]))
  const layer=i=>({rail:0,duct:1}[devices.get(i.id).kind]??2)
  const text=(s,x,y,width,size,color=ink)=>{
    c.save();c.translate(x,y);c.scale(size/32,size/32)
    c.fillStyle=color;c.font='600 32px Arial,"PingFang SC","Hiragino Sans GB","Microsoft YaHei",sans-serif'
    c.textAlign='left';c.textBaseline='middle';c.fillText(s,0,0,width*32/size);c.restore()
  }
  const steel=c.createLinearGradient(0,0,view.w,view.h)
  ;['#e4eaee','#f5f7f7','#c3cdd3','#e9eef0'].forEach((v,i)=>steel.addColorStop(i/3,v))
  box(c,-6,-6,view.w+12,view.h+12,3,'#eef3f6')
  const strip=(x,y,w,h,title,field=false)=>{
    box(c,x-1.7,y-1.7,w+3.4,h+3.4,3,'#8496a1')
    box(c,x,y,w,h,1.5,field?'#f9fbfd':steel)
    const span=field?277:w
    box(c,x,y,span,18,1.5,'#18384d')
    box(c,x+3,y+4,2,10,.6,'#65cfbf')
    text(title,x+11,y+9,span-19,9.2,'white')
  }
  view.areas.forEach((area,i)=>strip(area.x,area.y,area.w,area.h,area.label,i===3))
  if(p.fixture==='voice'){
  const byTag=tag=>p.devices.find(d=>d.tag===tag)
  strip(0,491,388,123,'设备索引     /     '+p.number,true)
  for(const [i,[l,r]] of [['QF1','G1'],['U1','A1'],['K1','B1'],['M1','B2']].entries()){
    for(const [j,tag] of [l,r].entries()){
      const d=byTag(tag)
      if(!d)continue
      const x=9+j*193,y=523+i*20
      caption(c,d.tag,x+13,y,26,12,'white','#31566b',7.8)
      const brand=d.brand.replace(/^[一-龥]+ +/,'')
      const part=d.catalogId==='vcm-pmc'?d.order:d.model
      text(brand+'  '+part,x+32,y,146,8.1)
    }
  }
  text('● 接线端点     交叉处不相接     黄色短横条为桥接片',10,602,362,7.2,'#487082')
  const foot=view.areas[3].y
  text('CB1    音圈线圈    /    2 芯 + 屏蔽',10,foot+40,266,9.2)
  text('CB2    光栅读头    /    5 芯 + 屏蔽',10,foot+63,266,9.2)
  text('SH1、SH2 为电缆屏蔽层，现场端绝缘。',10,foot+90,266,7.4,'#48616f')
  text('线圈用厂家侧照，L1、L2 为引线编号。',10,foot+110,266,7.4,'#48616f')
  text('J4 与 PU210 端子按接线面展开。',10,foot+130,266,7.4,'#48616f')
  }
  const pair=p.axisType==='servo'&&p.devices.some(d=>d.tag==='U2')
  if(pair)axisDetails(c,p,view,strip,text)
  else if(p.axisType==='servo'){
    const byTag=tag=>p.devices.find(d=>d.tag===tag)
    const drive=byTag('U1'), pins=pinMap(p), connections=new Map()
    for(const w of p.wires){
      for(const [a,b] of [[w.from,w.to],[w.to,w.from]]){
        const pin=pins.get(a)
        if(pin?.d===drive&&pin.t.no.startsWith('CN1:'))connections.set(a,{w,end:pins.get(b)?.label||'缺失'})
      }
    }
    strip(45,327,670,308,'U1    /    CN1 母座正视    ·    与公头焊线侧同向',true)
    box(c,71,363,80,244,19,'#284859')
    const cn1=(drive?.pins||[]).filter(t=>t.no.startsWith('CN1:'))
    const xs=cn1.map(t=>t.x),ys=cn1.map(t=>t.y)
    const norm=(x,a)=>(x-Math.min(...a))/(Math.max(...a)-Math.min(...a)||1)
    for(const t of cn1){
      const x=87+norm(t.x,xs)*48,y=378+norm(t.y,ys)*214
      const use=connections.has(t.id)
      caption(c,t.no.slice(4),x,y,13,12,use?'#102f43':'#cddce4',use?'#68efcc':'#153447',8.3)
    }
    text('针脚',177,368,42,9)
    text('线号',221,368,49,9)
    text('另一端',280,368,103,9)
    text('信号',397,368,185,9)
    let n=0
    for(const t of cn1.filter(t=>connections.has(t.id)).sort((a,b)=>Number(a.no.slice(4))-Number(b.no.slice(4)))){
      const {w,end}=connections.get(t.id),y=390+21*n++
      if(n%2)box(c,168,y-9,361,18,2,'#e6f0f4')
      caption(c,t.no.slice(4),187,y,20,13,'#053c3f','#99ebd8',9)
      box(c,213,y-5,3,10,1,hue(w))
      text(w.no,221,y,50,9.8)
      text(end,280,y,103,9.8)
      text(w.signal,397,y,124,9.2)
    }
    text('器件索引',547,368,145,9)
    for(const [i,tag] of ['A1','U1','M1','G1','QF1','QF2','KA1','KA2','KM1'].entries()){
      const d=byTag(tag)
      if(!d)continue
      caption(c,tag,559,391+i*23,26,14,'#fff','#31566b',8.8)
      text(['U1','KA1'].includes(tag)?d.model:d.order,578,391+i*23,129,9)
    }
    text('浅绿色为已接针脚     ·     黄条为固定桥接片     ·     交叉无接点     ·     SB2 为普通停止',174,614,520,8.7,'#466377')
    const foot=view.areas.at(-1).y
    text('CB1    电机动力线     /     S6-L-M107-3.0',25,foot+44,415,12)
    text('CB2    编码器线        /     S6-L-P124-3.0',25,foot+75,415,12)
    text('电机采用原厂系列斜视图，端点标记对应插头位置。请核对两根预制线的实际长度。',25,foot+114,654,10,'#456070')
    if(['SB4','SB5','KA2','KM1'].every(byTag)){
      text('驱动主电源',1490,foot+44,240,11)
      text('SB4 上电   /   SB5 断电   /   KA2 报警断开 KM1 自保持',1490,foot+71,300,9.6)
      text('SB2 普通停止。上级隔离、剩余电流保护和急停回路按现场核对。',1490,foot+99,300,9.2,'#456070')
    }
    text('M1    动力插头',575,foot+44,237,12)
    for(const [i,w] of p.wires.filter(w=>w.cable==='CB1').entries()){
      const x=575+i*74
      caption(c,w.core,x+10,foot+76,20,15,'white','#31566b',10)
      text(pins.get(w.to)?.t.no||'',x+26,foot+76,38,10)
    }
  }
  for(const item of [...view.items].sort((a,b)=>layer(a)-layer(b))){
    const {x,y,w,h,id,tag,mode}=item,d=devices.get(id)
    if(layers&&!visiblePart(d,layers))continue
    const img=images.get(id+(mode==='face'?'-face':''))
    c.save()
    if(mode==='face'){
      c.translate(x+w/2,y+h/2)
      box(c,-w/2-.8,-h/2-.2,w+2,h+2,w/2+1,'#7a8996')
      c.save();c.beginPath();c.arc(0,0,w/2,0,Math.PI*2);c.clip()
      if(img)c.drawImage(img,-w/2,-h/2,w,h)
      c.restore();if(!layers)caption(c,tag,0,h/2+8,59,13,ink,'#fbfcfd',8.6)
    }else if(d.boundary){
      const field=d.face==='field'
      box(c,x,y,w,h,1.2,field?'#657683':'#254258')
      for(const t of d.pins)caption(c,t.no,x+w*t.x/d.w,y+h/2,16,7.5,'#fff','#ffffff00',5)
      const head=field?tag+'  端部绝缘':tag+'  '+d.name
      const sy=field||d.pins[0]?.y===0?y+h+6.5:y-5.7
      if(!layers)caption(c,head,x+w/2,sy,Math.max(36,head.length*5.2),9,ink,'#fdfefb',5.6)
    }else{
      const stock=layer(item)<2
      c.translate(x+w/2,y+h/2)
      box(c,-w/2+.7,-h/2+1,w,h,1,'#1c314949')
      c.save()
      const turn=stock?(h>w?90:0):d.rotation
      const a=turn%180?h:w,b=turn%180?w:h
      c.rotate(turn*Math.PI/180)
      if(img)c.drawImage(img,-a/2,-b/2,a,b)
      else box(c,-a/2,-b/2,a,b,0,'#b2bfc9')
      c.restore()
      if(stock){
        if(d.kind==='duct')box(c,-w/2,-h/2,w,h,.4,'#e5edf2aa')
      }else if(layers){
        // 交互视图的位号和端子号在缩放后单独绘制。
      }else if(d.kind==='terminal'){
        c.rotate(-Math.PI/2);caption(c,d.tag,0,0,11.4,4.9,ink,'#fffeee',3.1)
      }else if(d.face==='door'){
        const side=d.pins[0]?.x<d.w*.35?1:-1
        caption(c,d.tag,side*33,-3,28,11,ink,'#fffef3',8)
        caption(c,d.order||d.model,side*33,7,32,8,'white','#29495b',5.4)
      }else if(d.face==='field'){
        if(d.tag==='B2')caption(c,d.tag+'  尺带',-w/2-24,0,41,11,ink,'#e5edf2',7.2)
        else caption(c,d.tag+'   '+d.model,0,h/2+6,Math.min(133,w+15),10,ink,'#e5edf2',7.1)
      }else{
        const large=w>85
        if(pair&&/^KA\d+$/.test(tag)){
          caption(c,tag,0,-h/2-8,16,8,ink,'#fffef6',5.9)
          c.restore();continue
        }
        if(p.axisType==='servo'&&['KA1','KA2','U1','U2'].includes(tag)){
          const x=tag.startsWith('U')?0:17, y=tag.startsWith('U')?-h/2-21:tag==='KA1'?-12:12
          caption(c,d.tag,x,y,26,11,ink,'#fffef6',8)
          caption(c,tag.startsWith('U')?d.model:d.order,x,y+10,tag.startsWith('U')?57:24,9,'white','#223e51',6)
          c.restore();continue
        }
        const at=d.catalogId==='vcma-escon'?-17:0
        caption(c,d.tag,0,at,Math.min(w-1,33),large?13:11,ink,'#fffef6',large?9.6:7.7)
        if(large||w>30)caption(c,d.order||d.model,0,at+10,large?67:w-1,8,'white','#223e51',5.6)
        if(d.catalogId==='vcma-escon'){
          // J4 是侧向插座。按手册图 3-7 标出缺口和两排触点。
          const pins=d.pins.filter(t=>t.no.startsWith('J4.'))
          if(pins.length){
            box(c,-w/2+5,-h/2+41,18,8,1,'#132c3b')
            box(c,-w/2+11.3,-h/2+40,5,2,.25,'#ddd')
            for(const t of pins)box(c,t.x-w/2-.64,t.y-h/2-.64,1.28,1.28,.15,'#fbd574')
            caption(c,'J4',-w/2+29,2.7,10,6.5,ink,'#fff',4.4)
          }
        }
      }
    }
    c.restore()
  }
  for(const b of view.bridges){
    box(c,b.x1-.2,b.y-1.25,b.x2-b.x1+.4,2.5,.5,'#b77209')
    box(c,b.x1,b.y-.9,b.x2-b.x1,1.8,.3,'#ffd449')
  }
}

export function cabinet(c,p,images,view=null,layers=null){
  if(view)return unfolded(c,p,images,view,layers)
  const {w,h}=p.panel
  const steel=c.createLinearGradient(0,0,w,h)
  ;['#f2f5f5','#bbc3c7','#e1e6e6','#ccd3d6'].forEach((v,i)=>steel.addColorStop(i/3,v))
  box(c,-6,-6,w+12,h+12,4,'#71818b');box(c,-5,-5,w+10,h+10,3,'#abb5bc')
  box(c,-3,-3,w+6,h+6,2,'#75818a');box(c,0,0,w,h,1.6,steel)
  for(const x of [5,w-5])for(const y of [5,h-5]){
    box(c,x-2.4,y-2.4,4.8,4.8,2.4,'#65737b')
    box(c,x-1.7,y-1.7,3.4,3.4,1.7,'#d2d8db')
    box(c,x-1,y-.32,2,.64,.3,'#394b5e')
  }
  const layer=d=>d.kind==='rail'?0:d.kind==='duct'?1:2
  for(const d of p.devices.filter(d=>d.face==='panel').sort((a,b)=>layer(a)-layer(b))){
    if(layers&&!visiblePart(d,layers))continue
    const [w,h]=[d.w,d.h],img=images.get(d.id)
    c.save()
    c.translate(...world(d,{x:0,y:0}));c.rotate(d.rotation*Math.PI/180)
    if(d.boundary){
      box(c,0,0,w,h,1,'#23394b')
      if(!layers)caption(c,d.tag,-10,h*.5,16,7,ink,'#fffffa',4.5)
      for(const t of d.pins)caption(c,t.no,t.x,t.y-6,11,6,'white','#23394b',4)
      c.restore();continue
    }
    const stock=layer(d)<2
    box(c,1,1.6,w,h,1,'#35445060')
    c.save()
    if(stock&&w<h){c.translate(w,0);c.rotate(Math.PI/2)}
    const a=stock?Math.max(w,h):w,b=stock?Math.min(w,h):h
    if(img)c.drawImage(img,0,0,a,b)
    else box(c,0,0,a,b,1,'#b2bfc9')
    c.restore()
    if(d.kind==='duct'){
      const vert=w<h
      box(c,vert?1.9:0,vert?0:1.9,w-(vert?3.8:0),h-(vert?0:3.8),.3,'#4c617647')
    }else if(!stock&&!layers){
      const wide=d.kind!=='terminal',labelWidth=wide?Math.min(35,w*.85):Math.min(w*.92,19)
      caption(c,d.tag,w/2,wide?h*.47:h*.5,labelWidth,wide?7.2:6.2,ink,'#fffef3',wide?5.2:4.4)
      if(wide&&h>48&&w>38)caption(c,d.order||d.model,w/2,h*.47+6,labelWidth,4.7,'#eaf2fc','#152a3c',3.25)
    }
    c.restore()
  }
}
function marker(c,x,y,no,{d,t},toward){
  c.save()
  c.translate(x,y)
  if(toward){
    const dx=toward.x-x,dy=toward.y-y
    const sign=Math.sign(Math.abs(dx)>Math.abs(dy)?dx:dy)
    if(t.no.startsWith('CN1:')){c.restore();return}
    const compact=d.catalogId==='vcm-pu'||(d.catalogId==='vcma-escon'&&t.no.startsWith('J4.'))
    const gap=d.boundary?6.4:d.catalogId==='vcma-escon'&&t.no.startsWith('J4.')?25:8
    if(Math.abs(dx)>Math.abs(dy))c.translate(sign*gap,0)
    else {c.translate(0,sign*gap);c.rotate(-Math.PI/2)}
    if(compact)c.scale(1,.61)
    if(d.boundary)caption(c,no,0,0,9.6,3.2,ink,'#fffef0',2.75)
    else{
      box(c,-5.45,-1.7,10.9,3.4,.42,'#233d50')
      caption(c,no,0,-.75,10.45,1.8,ink,'#fffdef',1.95)
      caption(c,t.no,0,.9,10.35,1.58,'#fff','#233d50',1.68)
    }
    c.restore();return
  }
  c.rotate(d.rotation*Math.PI/180)
  if(d.boundary){
    caption(c,no,t.x>d.w-14?-11:11,-5.6,9,3.6,ink,'#faf9ef',2.6)
  }else{
    const inner=(d.catalogId==='opta-variants'&&t.no.startsWith('I'))||t.no==='FE'
    const side=t.y<d.h/2?-1:1
    c.translate(0,side*(inner?-6.5:6.5))
    c.rotate(-Math.PI/2)
    box(c,-4.75,-1.93,9.5,3.86,.6,'#425365')
    caption(c,no,0,-.76,9.15,2.12,ink,'#fffdf2',2.06)
    caption(c,t.no,0,1,9.15,1.69,'white','#425365',1.65)
  }
  c.restore()
}
export function paintWires(c,entries,selected,labels,screenScale=0){
  c.lineCap='round';c.lineJoin='round'
  const ids=[],markers=[]
  for(const item of entries){
    const {w,path,points}=item
    const active=selected===w.id
    if(selected&&!active)continue
    const col=hue(w)
    const thickness=Math.max(.85,Math.min(1.65,wireDiameter(w)*.69))
    if(active){c.strokeStyle='#ffda52';c.lineWidth=Math.max(thickness+2.6,screenScale?5/screenScale:0);c.stroke(path)}
    for(const [delta,color] of [[.8,'#f2f6f6e0'],[.36,'#19273c'],[0,col]]){
      c.strokeStyle=color;c.lineWidth=thickness+delta;c.stroke(path)
    }
    if(w.color==='黄绿双色'){
      c.save();c.strokeStyle='#ffdc43';c.setLineDash([2.1,3.5]);c.stroke(path);c.restore()
    }
    c.save();c.translate(-.18,-.18);c.strokeStyle='#ffffff58';c.lineWidth=.3;c.stroke(path);c.restore()
    for(const n of [0,points.length-1]){
      const {x,y}=points[n]
      if(active){
        box(c,x-2.5,y-2.5,5,5,2.5,'#ffdf60')
        ids.push([x,y,n?item.b:item.a])
      }
      box(c,x-1.36,y-1.36,2.72,2.72,1.36,'#111b29')
      box(c,x-.98,y-.98,1.96,1.96,.98,'#fff')
      box(c,x-.69,y-.69,1.38,1.38,.69,col)
      const end=item.ends[n?1:0]
      if(labels&&!selected&&end&&(item.unfolded||end.d.face==='panel')){
        markers.push([x,y,w.no,end,item.unfolded?points[n?points.length-2:1]:null])
      }
    }
  }
  for(const values of markers)marker(c,...values)
  if(screenScale&&ids.length){
    // 在低倍全图下保持端子代号可读，相邻端点的标注分置于连线两侧。
    const k=1/screenScale,dy=ids[0][1]<=ids[1][1]?-1:1
    const matrix=c.getTransform()
    for(const [i,[x,y,label]] of ids.entries()){
      const width=Math.max(48,8*label.length+12)*k
      const px=Math.min((c.canvas.width-matrix.e)/matrix.a-width/2-3*k,Math.max(x,-matrix.e/matrix.a+width/2+3*k))
      const py=Math.min((c.canvas.height-matrix.f)/matrix.d-13*k,Math.max(y+(i?-dy:dy)*24*k,-matrix.f/matrix.d+13*k))
      c.beginPath();c.moveTo(x,y);c.lineTo(px,py);c.lineWidth=1.3*k;c.strokeStyle='#41371b';c.stroke()
      box(c,x-4*k,y-4*k,8*k,8*k,4*k,'#352f1e')
      box(c,x-2.5*k,y-2.5*k,5*k,5*k,2.5*k,'#ffdf60')
      box(c,px-width/2-k,py-11*k,width+2*k,22*k,2*k,'#41371b')
      caption(c,label,px,py,width,20*k,'#1e2830','#ffe082',13*k)
    }
    return
  }
  for(const [x,y,label] of ids){
    const w=Math.max(25,label.length*3.15)
    caption(c,label,x,y>19?y-9:y+9,w,7,ink,'#ffe16e',4.6)
  }
}
export function frontEntries(p,analysis){
  const pins=pinMap(p)
  return p.wires.map(w=>{
    const r=analysis.routes[w.id]
    const unfolded=!!analysis.overview
    const points=(unfolded?analysis.overview.routes[w.id]:r?.front)||[]
    const ends=[pins.get(w.from),pins.get(w.to)]
    return {w,points,ends,unfolded,path:points.length>1?pathOf(points):null,a:ends[0]?.label||'缺失',b:ends[1]?.label||'缺失'}
  })
}
