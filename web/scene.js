import * as T from './vendor/three.module.min.js'
import { OrbitControls } from './vendor/OrbitControls.js'
import { STLLoader } from './vendor/STLLoader.js'
import { colors,doorSplit,doorSide } from './model.js'
import { cablePaths } from './cable.js'
import { surfaceImage, appearanceKey } from './appearance.js'

const V = T.Vector3
const M = T.Matrix4
const clamp = T.MathUtils.clamp
const rad = T.MathUtils.degToRad
const ink = '#263849', metal = '#a8b7c4', white = '#e7edf3', dark = '#192733'

// Local axes are right, up, and out of the mounting surface. Mirror Z at the door.
function placement(d) {
  const flip = d.rotation % 180 !== 0
  return new M().makeRotationZ(-rad(d.rotation)).setPosition(
    d.x + (flip ? d.h : d.w) / 2, -d.y - (flip ? d.w : d.h) / 2, 0
  )
}

function corners(x,y,z,w,h,d) {
  const points = []
  for (const a of [x,x+w]) for (const b of [y,y+h]) for (const c of [z,z+d]) points.push(new V(a,b,c))
  return points
}

// Aggregate repeated pieces into only a few draw calls per moving assembly.
// instanceId resolves to the actual project ID, including for small fasteners.
class Parts {
  constructor(assets) {
    this.assets = assets
    this.batches = new Map()
    this.at()
  }
  at(id='', transform=new M()) {
    this.id = id
    this.transform = transform
  }
  add(geometry,x,y,z,w,h,d,color) {
    if (!(w>0 && h>0 && d>0)) return
    const matrix = new M().makeScale(w,h,d).setPosition(x,y,z).premultiply(this.transform)
    if (!this.batches.has(geometry)) this.batches.set(geometry, [])
    this.batches.get(geometry).push({id:this.id, matrix, color})
  }
  box(...args) { this.add(this.assets.box,...args) }
  disc(x,y,z,diameter,depth,color) { this.add(this.assets.disc,x,y,z,diameter,diameter,depth,color) }
  screw(x,y,z,size) {
    this.disc(x,y,z,size,1.6,'#82919e')
    this.disc(x,y,z+0.85,size*.76,1,white)
    this.box(x,y,z+1.45,size*.54,size*.14,.5,dark)
  }
  mount(parent) {
    for (const [geometry, items] of this.batches) {
      const mesh = new T.InstancedMesh(geometry,this.assets.paint,items.length)
      const color = new T.Color()
      items.forEach((part,i) => {
        mesh.setMatrixAt(i,part.matrix)
        mesh.setColorAt(i,color.set(part.color))
      })
      mesh.userData.ids = items.map(p=>p.id)
      mesh.castShadow = mesh.receiveShadow = true
      parent.add(mesh)
    }
  }
}

function panelCase(parts, p) {
  const w=Math.max(p.panel.w,p.door.w),h=Math.max(p.panel.h,p.door.h)
  parts.transform=new M().makeTranslation((p.panel.w-w)/2,(h-p.panel.h)/2,0)
  const depth = p.depth
  // Folded edges, shallow metal tray and a recessed door stop.
  parts.box(w/2,-h/2,-17,w+36,h+36,9,'#899eaf')
  for (const x of [-14,w+14]) {
    parts.box(x,-h/2,depth/2-9,8,h+36,depth+16,'#afc0ce')
    parts.box(x,-h/2,depth-3,19,h+36,6,'#d9e3ea')
    parts.box(x,-h/2,depth+.4,6,h+35,1,'#7b8e9d')
  }
  for (const y of [13,-h-13]) {
    parts.box(w/2,y,depth/2-8,w+20,9,depth+16,'#bccbd6')
    parts.box(w/2,y,depth-3,w+44,19,6,'#e0e7ed')
    parts.box(w/2,y,depth+.4,w+35,6,1,'#94a5b3')
  }
}

function cabinetDoor(parts,w,h,leaf='') {
  const right=leaf==='right',hinge=right?w:0
  const leftEdge=right?1.5:-14,rightEdge=leaf==='left'?w-1.5:w+14
  const center=(leftEdge+rightEdge)/2
  parts.box(center,-h/2,8,rightEdge-leftEdge,h+28,14,'#c7d4dc')
  for (const x of [leftEdge+4,rightEdge-4]) {
    parts.box(x,-h/2,-3,8,h+28,14,'#dce4eb')
    parts.box(x<center ? 5 : w-5,-h/2,-.5,6,Math.max(1,h-8),5,'#43515d')
  }
  for (const y of [10,-h-10]) {
    parts.box(center,y,-3,rightEdge-leftEdge-8,8,14,white)
    parts.box(w/2,y>0 ? -5 : -h+5,-.5,Math.max(1,w-12),6,5,'#43515d')
  }
  // Exterior latch and two hinge knuckles.
  const s = Math.min(1,w/230,h/380)
  const latch=right?22*s:w-22*s
  parts.box(latch,-h/2,20,25*s,119*s,11,ink)
  parts.box(latch,-h/2-10*s,29,13*s,85*s,10,dark)
  parts.screw(latch,-h/2+42*s,26,11*s)
  parts.box(latch,-h/2,-5,32*s,58*s,12,metal)
  for (const y of [-h*.16,-h*.84]) {
    parts.box(hinge,y,0,19*s,66*s,20,'#667f92')
    parts.box(hinge,y,0,20*s,27*s,21,'#abbcc8')
  }
}

function trunking(parts,d) {
  const a = Math.max(d.w,d.h), b = Math.min(d.w,d.h), z = d.d
  if (d.h>d.w) parts.transform = parts.transform.clone().multiply(new M().makeRotationZ(Math.PI/2))
  const rail = d.kind==='rail'
  parts.box(0,0,z*.1,a,b*.9,z*.2,rail?'#94a4b2':'#63788b')
  for (const side of [-1,1]) {
    parts.box(0,b*.415*side,z*.47,a,b*.09,z*.92,rail?'#c9d5dc':'#9aaebf')
    parts.box(0,b*.447*side,z*.94,a,b*.106,z*.12,rail?'#edf4fa':'#ccd9e3')
  }
  if (rail) {
    const n = clamp(Math.floor(a/33),1,110)
    for (let i=0;i<n;i++) {
      const x = a*((i+.5)/n-.5)
      parts.box(x,0,z*.22,Math.min(a/n*.55,22),b*.21,z*.05,'#546879')
    }
  } else {
    const n = clamp(Math.floor(a/15),1,170)
    const plastic = d.disabled?'#e29c91':'#adbfce'
    for (let i=0;i<n;i++) for (const side of [-1,1]) {
      const x = a*((i+.5)/n-.5)
      parts.box(x,b*.44*side,z*.54,a/n*.64,b*.115,z*.67,plastic)
    }
    parts.box(0,0,z*.8,a,b*.77,z*.08,d.disabled?'#b34c40':'#8095a7')
    for (const side of [-1,1]) parts.box(0,b*.309*side,z*.87,a,b*.09,z*.13,plastic)
  }
}

// Stylized envelope details are only graphics. Electrical contacts below are
// created exclusively from the project's pin list.
function envelope(parts,d,textured=false) {
  const {w,h,d:z} = d
  const b = (x,y,level,sx,sy,sz,c)=>parts.box(x*w,y*h,level*z,sx*w,sy*h,sz*z,c)
  if (d.kind==='rail' || d.kind==='duct') return trunking(parts,d)
  if (d.kind==='lamp') {
    const size = Math.min(w,h)
    parts.disc(0,0,-6,size,12,ink)
    parts.disc(0,0,-16,size,5,ink)
    parts.disc(0,0,-19,size*.9,3,metal)
    parts.disc(0,0,-21,size*.76,9,'#0fa775')
    parts.disc(0,0,z*.26,size*.82,z*.52,dark)
    parts.disc(0,0,z*.13,size,z*.10,'#9baab5')
    parts.disc(0,0,z*.39,size*.92,z*.17,'#13ae83')
    b(0,-.04,.733,.77,.83,.53,'#324659')
    b(0,-.46,.89,.78,.08,.22,'#4d6371')
    b(0,.1,.955,.76,.32,.1,'#1eab82')
  } else if (d.kind==='board') {
    if (textured) {
      b(0,0,.44,.94,.93,.88,'#244346')
      b(0,0,.94,1,1,.12,'#166654')
      return
    }
    b(0,0,.14,1,1,.28,'#2c4a51')
    b(0,0,.31,1,1,.07,'#0b6b57')
    b(0,0,.36,.98,.985,.04,'#18866b')
    for (let i=0;i<7;i++) {
      const y = -.3+i*.096
      b(-.33,y,.49,.19,.072,.23,'#e5ebe8')
      b(-.338,y,.625,.115,.053,.04,'#a0b2b0')
      b(.33,y,.54,.145,.063,.31,dark)
      b(.16,y,.39,.15,.009,.01,'#7eb796')
    }
    for (const y of [-.175,.185]) {
      for (let i=0;i<8;i++) b((i-3.5)*.033,y,.47,.014,.33,.07,'#c7d2c0')
      b(0,y,.55,.29,.238,.27,'#212e36')
      b(0,y,.69,.22,.18,.02,'#30434a')
    }
    for (const hole of d.holes) parts.screw(hole.x-w/2,h/2-hole.y,z*.4,Math.max(5,hole.d*2))
  } else if (d.kind==='drive') {
    b(0,0,.24,.95,1,.48,ink)
    for (let i=0;i<9;i++) b(0,0,.06+i*.041,1,.965,.018,'#637886')
    b(0,0,.71,.97,.99,.52,'#334557')
    if (textured) return b(0,0,.985,.97,.99,.03,'#34434c')
    b(-.37,.01,.98,.14,.93,.04,'#00a292')
    b(.078,.23,.984,.585,.27,.032,dark)
    b(.078,.253,1,.455,.151,.006,'#4a6876')
    for (let i=0;i<7;i++) b(.08,-.12-i*.04,.983,.61,.019,.027,'#132332')
    for (let i=0;i<3;i++) b(.38-i*.08,.438,.98,.037,.018,.042,metal)
  } else if (d.kind==='power') {
    b(0,0,.44,.99,.98,.88,'#93a6b5')
    b(0,0,.91,1,1,.17,'#dbe2e8')
    if (textured) return
    for (let i=0;i<6;i++) for (let j=0;j<8;j++) {
      b((i-2.5)*.13,.347-j*.062,.995,.074,.028,.01,'#506375')
    }
    b(0,-.32,.998,.91,.13,.012,'#384d5d')
    b(0,-.26,1,.91,.03,.014,'#e8a44b')
  } else if (d.kind==='terminal') {
    const xs = [...new Set(d.pins.map(p=>p.x))].sort((a,b)=>a-b)
    b(0,0,.33,1,.92,.66,'#4f6370')
    if (textured) return b(0,0,.83,1,1,.34,'#becbd4')
    for (let i=0;i<xs.length;i++) {
      const x = (xs[i]/w)-.5
      const size = Math.min((xs[i+1]-xs[i] || w/7)/w,.14)
      b(x,0,.775,size*.94,1,.45,'#d3dfe6')
      b(x,0,.956,size*.92,.47,.09,'#9bb0be')
      for (const side of [-1,1]) b(x,.295*side,.998,size*.52,.105,.023,'#f09b3c')
    }
    for (const side of [-1,1]) b(.47*side,0,.71,.06,1,.58,'#668aa3')
  } else {
    b(0,0,.46,1,1,.92,'#8298ab')
    b(0,0,.96,.975,.975,.08,'#b8c8d4')
  }
}

function frontSurface(geometry,material,d,matrix) {
  const mesh=new T.Mesh(geometry,material)
  const door=d.face==='door'
  const lamp=door && d.kind==='lamp'
  const vertical=!d.photoFile && (d.kind==='duct' || d.kind==='rail') && d.h>d.w
  let w=vertical?d.h:d.w,h=vertical?d.w:d.h
  if(d.catalogId&&!d.photoFile){
    const image=material.map.image, fit=Math.min(w/image.width,h/image.height)
    w=image.width*fit
    h=image.height*fit
  }
  // The door assembly mirrors local Z. Keep the outer lens facing out and
  // compensate for that reflection on photos viewed from inside the door.
  mesh.matrixAutoUpdate=false
  mesh.matrix.copy(matrix).multiply(new M().makeTranslation(0,0,lamp?-25.7:d.d+.2))
  if (vertical) mesh.matrix.multiply(new M().makeRotationZ(-Math.PI/2))
  mesh.matrix.scale(new V(door&&!lamp?-w:w,h,lamp?-1:1))
  mesh.receiveShadow=true
  mesh.raycast=()=>{} // Only the underlying solids and conductors are pickable.
  return mesh
}

// The software rasterizer samples the same photo as WebGL. A small pyramid of
// prefiltered sizes keeps fine printed details stable at cabinet scale.
function photoLevels(source) {
  const canvas=document.createElement('canvas')
  const width=source.naturalWidth||source.width, height=source.naturalHeight||source.height
  const levels=[]
  for (let scale=Math.min(1,1536/Math.max(width,height));scale*Math.max(width,height)>=1;scale/=2) {
    canvas.width=Math.max(1,Math.round(width*scale))
    canvas.height=Math.max(1,Math.round(height*scale))
    const ctx=canvas.getContext('2d',{willReadFrequently:true})
    ctx.imageSmoothingQuality='high'
    ctx.drawImage(source,0,0,canvas.width,canvas.height)
    levels.push(ctx.getImageData(0,0,canvas.width,canvas.height))
  }
  return levels
}

function contact(parts,d,pin) {
  const x=pin.x-d.w/2, y=d.h/2-pin.y
  const size=Math.min(19,d.w*.22,d.h*.23)
  if (d.kind==='terminal') {
    parts.disc(x,clamp(y,(size-d.h)/2,(d.h-size)/2),d.d,size*.65,1,ink)
  } else if (d.kind!=='lamp') {
    const z = d.kind==='board'?.67:.89
    parts.box(clamp(x,(size*1.4-d.w)/2,(d.w-size*1.4)/2),clamp(y,(size-d.h)/2,(d.h-size)/2),
      d.d*z,size*1.4,size,d.d*(1-z)*2,d.kind==='board'?'#b5d5b0':ink)
  }
  parts.screw(x,y,d.d+.15,size*.47)
}

// One orthographic camera and the same mesh transforms also work on PCs that
// have WebGL disabled. A depth buffer keeps wires behind a closed door hidden.
function softwareDraw(ctx,scene,camera) {
  const {width:w,height:h} = ctx.canvas
  const image = ctx.createImageData(w,h), pixels = new Uint32Array(image.data.buffer)
  const depth = new Float32Array(w*h).fill(Infinity)
  const view = new M().makeScale(w/2,-h/2,1).setPosition(w/2,h/2,0)
    .multiply(camera.projectionMatrix).multiply(camera.matrixWorldInverse)
  const screen=new M(), local=new M(), world=new M(), color=new T.Color(), normal=new T.Matrix3()
  const a=new V(), b=new V(), c=new V(), n=new V()
  const light=new V(-.25,.5,1).normalize()
  const viewer=camera.getWorldDirection(new V()).negate()
  scene.traverseVisible(mesh=>{
    if (!mesh.isMesh) return
    const {index,attributes} = mesh.geometry
    const get = i=>index ? index.getX(i) : i
    for (let i=0;i<(mesh.isInstancedMesh ? mesh.count : 1);i++) {
      if (mesh.isInstancedMesh) {
        mesh.getMatrixAt(i,local)
        mesh.getColorAt(i,color)
        world.multiplyMatrices(mesh.matrixWorld,local)
      } else {
        color.copy(mesh.material.color)
        world.copy(mesh.matrixWorld)
      }
      screen.multiplyMatrices(view,world)
      normal.getNormalMatrix(world)
      color.convertLinearToSRGB().multiplyScalar(255)
      const levels=mesh.material.userData.levels
      let photo
      if (levels) {
        if (n.set(0,0,1).applyNormalMatrix(normal).dot(viewer)<=0) continue
        const e=screen.elements
        const ratio=Math.min(levels[0].width/Math.hypot(e[0],e[1]),levels[0].height/Math.hypot(e[4],e[5]))
        photo=levels[clamp(Math.round(Math.log2(ratio)),0,levels.length-1)]
      }
      for (let j=0; j<(index?.count ?? attributes.position.count); j+=3) {
        a.fromBufferAttribute(attributes.position,get(j)).applyMatrix4(screen)
        b.fromBufferAttribute(attributes.position,get(j+1)).applyMatrix4(screen).sub(a)
        c.fromBufferAttribute(attributes.position,get(j+2)).applyMatrix4(screen).sub(a)
        const det=b.x*c.y-c.x*b.y
        if (Math.abs(det)<.001) continue
        const left=Math.max(0,Math.ceil(a.x+Math.min(0,b.x,c.x)))
        const top=Math.max(0,Math.ceil(a.y+Math.min(0,b.y,c.y)))
        const right=Math.min(w-1,a.x+Math.max(0,b.x,c.x))
        const bottom=Math.min(h-1,a.y+Math.max(0,b.y,c.y))
        if (right<left || bottom<top) continue
        n.fromBufferAttribute(attributes.normal,get(j)).applyNormalMatrix(normal)
        const k=Math.min(1,.69+.31*Math.max(0,n.dot(light))+.07*n.y)
        const rgb=(color.r*k)|((color.g*k)<<8)|((color.b*k)<<16)|0xff000000
        let u,v,us,ut,vs,vt
        if (photo) {
          const uv=attributes.uv
          u=uv.getX(get(j))
          v=uv.getY(get(j))
          us=uv.getX(get(j+1))-u
          ut=uv.getX(get(j+2))-u
          vs=uv.getY(get(j+1))-v
          vt=uv.getY(get(j+2))-v
        }
        for (let y=top;y<=bottom;y++) for (let x=left;x<=right;x++) {
          const s=((x-a.x)*c.y-(y-a.y)*c.x)/det, t=((y-a.y)*b.x-(x-a.x)*b.y)/det
          if (s<0 || t<0 || s+t>1) continue
          const z=a.z+s*b.z+t*c.z, offset=y*w+x
          if (z<depth[offset]) {
            if (photo) {
              const tx=clamp(Math.floor((u+us*s+ut*t)*photo.width),0,photo.width-1)
              const ty=clamp(Math.floor((1-v-vs*s-vt*t)*photo.height),0,photo.height-1)
              const data=photo.data, q=(ty*photo.width+tx)*4
              if (data[q+3]<100) continue
              pixels[offset]=(data[q]*k)|((data[q+1]*k)<<8)|((data[q+2]*k)<<16)|0xff000000
            } else pixels[offset]=rgb
            depth[offset]=z
          }
        }
      }
    }
  })
  // Shallow contact shadows from the software depth buffer.
  const step=2/(camera.far-camera.near)/camera.zoom
  const samples=[1,3,6,10].map(d=>[Math.round(d*.6)+d*w,step*d])
  for (let i=0;i<depth.length;i++) {
    if (!pixels[i]) continue
    let k=1
    for (const [offset,threshold] of samples) {
      if (depth[i]-depth[i-offset]>threshold) k-=.045
    }
    if (k!==1) {
      image.data[i*4]*=k
      image.data[i*4+1]*=k
      image.data[i*4+2]*=k
    }
  }
  ctx.putImageData(image,0,0)
}

// A ring at each bend sample preserves short insertion stubs even on a long
// cabinet run. Straight spans need only their two end rings.
class CableCurve extends T.Curve {
  constructor(points) {
    super()
    this.samples=[points[0]]
    for (let i=1;i<points.length-1;i++) {
      const a=points[i-1],b=points[i],c=points[i+1]
      const before=b.distanceTo(a),after=b.distanceTo(c)
      const r=Math.min(10,before*.44,after*.44)
      const arc=new T.QuadraticBezierCurve3(b.clone().lerp(a,r/before),b,b.clone().lerp(c,r/after))
      this.samples.push(...arc.getPoints(6))
    }
    this.samples.push(points.at(-1))
  }
  getPointAt(t,out=new V()) {
    return out.copy(this.samples[Math.round(t*(this.samples.length-1))])
  }
  getTangentAt(t,out=new V()) {
    const i=Math.round(t*(this.samples.length-1))
    const a=this.samples[i-1],b=this.samples[i],c=this.samples[i+1]
    if (!a) return out.subVectors(c,b).normalize()
    if (!c) return out.subVectors(b,a).normalize()
    out.subVectors(b,a).normalize().add(c.clone().sub(b).normalize())
    if (out.lengthSq()<1e-8) out.subVectors(c,b)
    return out.normalize()
  }
}

async function readModel(path,signal) {
  if (!/^assets\/[^/\\]+\.stl$/i.test(path)) throw new Error('非 STL 模型')
  const response=await fetch('/assets/'+encodeURIComponent(path.slice(7)),{signal})
  if (!response.ok) throw new Error('模型未找到')
  const data=await response.arrayBuffer()
  const prefix=new TextDecoder().decode(data.slice(0,10))
  if (!prefix.includes('solid') && (data.byteLength<84 || new DataView(data).getUint32(80,true)*50+84!==data.byteLength)) {
    throw new Error('STL 文件不完整')
  }
  const geometry=new STLLoader().parse(data)
  geometry.computeBoundingBox()
  const {x,y,z}=geometry.boundingBox.getSize(new V())
  if (![x,y,z].every(n=>Number.isFinite(n) && n>0)) {
    geometry.dispose()
    throw new Error('模型包络无效')
  }
  geometry.center().scale(1/x,1/y,1/z)
  geometry.computeVertexNormals()
  return geometry
}

function makeViewport(container) {
  const root=document.createElement('div')
  root.className='cabinet-scene'
  root.innerHTML=`
    <canvas tabindex="0" aria-label="柜体三维视图，拖动旋转，滚轮缩放，右键拖动平移"></canvas>
    <canvas class="scene-hud" aria-hidden="true"></canvas>
    <div class="scene-tools" role="group" aria-label="三维视图工具">
      <button type="button" data-tool="door">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round">
          <path d="M4 20V4h14v16M4 4l9-2v20l-9-2M10 11v2M2 20h20"/>
        </svg><span></span>
      </button>
      <button type="button" data-tool="shell">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linejoin="round">
          <path d="M12 2 2.8 7v10L12 22l9.2-5V7L12 2ZM3 7l9 5 9-5M12 12v10"/>
        </svg><span>外壳</span>
      </button>
      <button type="button" data-tool="reset" aria-label="复位三维视图" title="复位三维视图">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round" stroke-linecap="round">
          <path d="M8 3H3v5M16 3h5v5M8 21H3v-5m13 5h5v-5"/><circle cx="12" cy="12" r="3.5"/>
        </svg>
      </button>
    </div>
    <span class="scene-key"></span>`
  container.append(root)
  const [canvas,hud]=root.querySelectorAll('canvas')
  const [door,shell,reset]=root.querySelectorAll('button')
  const key=root.querySelector('.scene-key')
  return {root,canvas,hud,door,shell,reset,key}
}

export function createScene(container,onSelect) {
  const ui=makeViewport(container)
  const {canvas,hud,root}=ui
  const ctx=hud.getContext('2d')
  const scene=new T.Scene()
  const camera=new T.OrthographicCamera(-1,1,1,-1,.01,1e5)
  const controls=new OrbitControls(camera,canvas)
  controls.rotateSpeed=.67
  controls.zoomSpeed=1.35
  controls.zoomToCursor=true
  const lights=new T.DirectionalLight('#fff9ee',2.14)
  lights.castShadow=true
  lights.shadow.mapSize.set(1536,1536)
  lights.shadow.bias=-.00038
  lights.shadow.normalBias=.95
  lights.shadow.intensity=.72
  const rim=new T.DirectionalLight('#ddeffe',.92)
  rim.position.set(1,.6,-.32)
  scene.add(new T.HemisphereLight('#f5faff','#bdcad8',2.23),lights,lights.target,rim)

  let renderer=null
  const gl=canvas.getContext('webgl2',{antialias:true,alpha:true,powerPreference:'low-power'})
  if (gl) {
    renderer=new T.WebGLRenderer({canvas,context:gl,alpha:true,antialias:true})
    renderer.shadowMap.enabled=true
    renderer.shadowMap.type=T.PCFSoftShadowMap
  }
  const fallback=renderer ? null : canvas.getContext('2d')
  const assets={
    box:new T.BoxGeometry(),
    disc:new T.CylinderGeometry(.5,.5,1,24).rotateX(Math.PI/2),
    face:new T.PlaneGeometry(1,1),
    paint:new T.MeshStandardMaterial({roughness:.76,metalness:.14})
  }
  const models=new Map(), devices=new Map(), pins=new Map(), connections=new Map()
  const surfaces=new Map()
  let surfacesChanged=false
  const shell=new T.Group(), door=new T.Group(), skin=new T.Group(), inside=new T.Group(), plate=new T.Group()
  const rightDoor=new T.Group(),rightSkin=new T.Group(),rightInside=new T.Group()
  inside.scale.z=rightInside.scale.z=-1
  door.add(skin,inside)
  rightDoor.add(rightSkin,rightInside)
  scene.add(shell,door,rightDoor,plate)
  let project,selection='',layoutKey='',wireKey='',projectKey=''
  let wiring=false,startPin='',hoverPin='',modelStatus=''
  let alive=true,width=0,height=0,angle=0,opened=true,frame=0,autoFit=true
  let swing,focusId='',composing=false
  const projected=p=>p.clone().project(camera).multiply(new V(width*.5,-height*.5,1)).add(new V(width*.5,height*.5,0))
  const worldPoint=(face,p,leaf)=>face==='door'?p.clone().applyMatrix4((leaf==='right'?rightInside:inside).matrixWorld):p.clone()
  const currentDevice=id=>devices.get(id) || pins.get(id)?.device

  async function loadSurface(key,d) {
    const entry={}
    surfaces.set(key,entry)
    try {
      const source=await surfaceImage(d)
      if (!alive || surfaces.get(key)!==entry || !source?.width || !source.height) return
      const levels=renderer?null:photoLevels(source)
      const map=new T.Texture(source)
      map.colorSpace=T.SRGBColorSpace
      map.anisotropy=renderer?Math.min(8,renderer.capabilities.getMaxAnisotropy()):1
      map.needsUpdate=true
      entry.material=new T.MeshStandardMaterial({map,roughness:.85,metalness:.1,alphaTest:100/255})
      if (levels) entry.material.userData.levels=levels
      surfacesChanged=true
      draw()
    } catch {
      // A missing or unreadable image leaves the original solid in place.
    }
  }

  function dropSurface(key) {
    const material=surfaces.get(key).material
    material?.map.dispose()
    material?.dispose()
    surfaces.delete(key)
  }

  function rebuild() {
    surfacesChanged=false
    for (const group of [shell,skin,plate,inside,rightSkin,rightInside]) {
      for (const mesh of group.children) if (mesh.isInstancedMesh) mesh.dispose()
      group.clear()
    }
    devices.clear()
    pins.clear()
    const outer=new Parts(assets), doorSkin=new Parts(assets), panel=new Parts(assets), mounted=new Parts(assets)
    panelCase(outer,project)
    const f=project.door, split=doorSplit(f)
    const rightOuter=new Parts(assets),rightMounted=new Parts(assets)
    cabinetDoor(doorSkin,split??f.w,f.h,split?'left':'')
    if(split)cabinetDoor(rightOuter,f.w-split,f.h,'right')
    const {w,h}=project.panel
    panel.box(w/2,-h/2,-5,w,h,10,'#dce4e9')
    for (const x of [12,w-12]) for (const y of [-12,-h+12]) panel.screw(x,y,1,11)
    const inUse=new Set(),usedSurfaces=new Set()
    let count=0, loaded=0, failed=0
    for (const d of project.devices) {
      const matrix=placement(d)
      const dev={d,matrix}
      devices.set(d.id,dev)
      for (const pin of d.pins) pins.set(pin.id,{pin,device:dev})
      if (d.face==='field') continue
      const right=doorSide(project,d)==='right'
      const parts=right?rightMounted:d.face==='door'?mounted:panel
      parts.at(d.id,matrix)
      if (d.modelFile) {
        inUse.add(d.modelFile)
        if (!models.has(d.modelFile)) load(d.modelFile)
      }
      const model=models.get(d.modelFile)
      dev.model=!!model?.geometry
      if (dev.model) {
        parts.add(model.geometry,0,0,d.d/2,d.w,d.h,d.d,'#98afbc')
        loaded++
      } else {
        let material
        if ((!model || model.failed) && !d.disabled) {
          const key=d.kind+'|'+appearanceKey(d)
          usedSurfaces.add(key)
          if (!surfaces.has(key)) loadSurface(key,d)
          material=surfaces.get(key).material
        }
        envelope(parts,d,!!material)
        if (material) {
          const parent=right?rightInside:d.face==='door'?inside:plate
          parent.add(frontSurface(assets.face,material,d,matrix))
        }
        count++
        if (model?.failed) failed++
      }
      parts.at(d.id,matrix)
      for (const pin of d.pins) {
        if (dev.model) parts.disc(pin.x-d.w/2,d.h/2-pin.y,d.d,6,2,'#007d70')
        else if (d.catalogId || d.boundary) parts.disc(pin.x-d.w/2,d.h/2-pin.y,d.d+1,1.8,1.8,ink)
        else contact(parts,d,pin)
      }
    }
    for (const [name,item] of models) if (!inUse.has(name)) {
      item.abort.abort()
      item.geometry?.dispose()
      models.delete(name)
    }
    for (const key of surfaces.keys()) if (!usedSurfaces.has(key)) dropSurface(key)
    outer.mount(shell)
    doorSkin.mount(skin)
    panel.mount(plate)
    mounted.mount(inside)
    door.position.set((w-f.w)/2,(f.h-h)/2,project.depth)
    rightDoor.visible=!!split
    if(split){
      rightOuter.mount(rightSkin)
      rightMounted.mount(rightInside)
      rightDoor.position.copy(door.position)
      rightDoor.position.x+=f.w
      rightInside.position.x=-f.w
      rightSkin.position.x=split-f.w
      rightDoor.rotation.y=angle
      rightDoor.updateMatrixWorld(true)
    }
    door.updateMatrixWorld(true)
    buttons()

    const status=[]
    if (!renderer) status.push('软件渲染')
    if (loaded) status.push('STL × '+loaded)
    if (count) status.push('占位模型 × '+count)
    if (failed) status.push(failed+' 个模型未加载')
    modelStatus=status.join('  ·  ')
    ui.key.title='柜壳及器件细节为示意。STL 按包络缩放，端点来自工程。'+(failed?'未加载的模型以占位模型显示。':'')
    const range=Math.max(w,h,project.door.w,project.door.h,project.depth)*1.65
    lights.target.position.set(w*.25,-h*.5,project.depth)
    lights.position.set(-range*.22,range*.36,range*2.3).add(lights.target.position)
    Object.assign(lights.shadow.camera,{left:-range,right:range,top:range,bottom:-range,near:1,far:range*5})
    lights.shadow.camera.updateProjectionMatrix()
  }

  async function load(name) {
    const item={abort:new AbortController()}
    models.set(name,item)
    try {
      item.geometry=await readModel(name,item.abort.signal)
    } catch {
      item.failed=true
    }
    if (!alive || models.get(name)!==item) { item.geometry?.dispose(); return }
    rebuild()
    draw()
  }

  function endpoint(id) {
    const target=pins.get(id)
    if (!target) return null
    const {pin,device:{d,matrix}}=target
    if (d.face==='field') {
      for (const {wire,points} of connections.values()) {
        if (points && wire.from===id) return points[0].clone()
        if (points && wire.to===id) return points.at(-1).clone()
      }
      return new V(project.entry.x,-project.entry.y,48)
    }
    return worldPoint(d.face,new V(pin.x-d.w/2,d.h/2-pin.y,d.d+1).applyMatrix4(matrix),doorSide(project,d))
  }

  function clearWire(item) {
    if (!item.mesh) return
    scene.remove(item.mesh)
    item.mesh.geometry.dispose()
    item.mesh.material.dispose()
    item.mesh=null
  }

  function buildWire(item) {
    const {wire,path}=item
    clearWire(item)
    if (!path) return
    const pts=path.points.map(({x,y,z,face,leaf})=>worldPoint(face,new V(x,-y,z),leaf))
      .filter((p,i,all)=>!i || p.distanceToSquared(all[i-1])>1e-6)
    if (pts.length<2) return
    const curve=new CableCurve(pts)
    const tube=new T.TubeGeometry(curve,curve.samples.length-1,path.diameter/2,8,false)
    const active=wire.id===selection
    const color=Object.hasOwn(colors,wire.color)?colors[wire.color]:(/^#[\da-f]{6}$/i.test(wire.color)?wire.color:'#466da0')
    const material=new T.MeshStandardMaterial({color,roughness:.52})
    if (active) material.color.lerp(new T.Color('#ffcc55'),.38)
    const mesh=new T.Mesh(tube,material)
    mesh.castShadow=true
    mesh.userData.id=wire.id
    scene.add(mesh)
    item.mesh=mesh
    item.points=curve.samples
  }

  function swingTo(value) {
    angle=value
    door.rotation.y=-angle
    door.updateMatrixWorld(true)
    rightDoor.rotation.y=angle
    rightDoor.updateMatrixWorld(true)
    for (const item of connections.values()) if (item.crossing) buildWire(item)
  }

  function bounds(id) {
    const dev=currentDevice(id)
    if (dev) {
      const {d,matrix}=dev
      if (d.face==='field') return [new V(project.entry.x,-project.entry.y,48)]
      return corners(-d.w/2,-d.h/2,0,d.w,d.h,d.d).map(p=>worldPoint(d.face,p.applyMatrix4(matrix),doorSide(project,d)))
    }
    const conn=connections.get(id)
    if (conn) {
      const {wire}=conn
      const pts=conn.points || [endpoint(wire.from),endpoint(wire.to)].filter(Boolean)
      if (pts.length) return pts
    }
    const {panel:p,door:f,depth}=project
    const split=doorSplit(f),w=Math.max(p.w,f.w),h=Math.max(p.h,f.h)
    const pts=corners((p.w-w)/2-23,-(h+p.h)/2-23,-23,w+46,h+46,depth+23)
    pts.push(...corners(-16,-f.h-16,-36,(split??f.w)+32,f.h+32,50).map(p=>worldPoint('door',p)))
    if(split)pts.push(...corners(split-16,-f.h-16,-36,f.w-split+32,f.h+32,50).map(p=>worldPoint('door',p,'right')))
    return pts
  }

  // Fit projected corners rather than a world AABB so the opened door doesn't
  // shrink the cabinet to a tiny object when the split view is tall and narrow.
  function compose() {
    const size=Math.max(project.panel.w,project.panel.h,project.door.w,project.door.h,project.depth,80)
    const focused=currentDevice(focusId)?.d
    const dir=focused?.face==='door' && angle>1.5 ?
      new V(doorSide(project,focused)==='right'?-1.1:1.1,.16,.58) : new V(.133,.178,1)
    dir.normalize()
    const pts=bounds(focusId)
    camera.far=Math.max(size*25,1e5)
    camera.position.copy(dir).multiplyScalar(size*7)
    camera.lookAt(0,0,0)
    camera.updateMatrixWorld()
    const viewBox=new T.Box3().setFromPoints(pts.map(v=>v.clone().applyMatrix4(camera.matrixWorldInverse)))
    const span=viewBox.getSize(new V())
    const minimum=focusId?120:1
    controls.minZoom=Math.min(width,height)*.035/size
    controls.maxZoom=Math.max(width,height)/6
    camera.zoom=Math.max(.00001,Math.min(
      Math.max(width-24,30)/Math.max(minimum,span.x),
      Math.max(height-92,30)/Math.max(minimum,span.y)
    ))
    const target=viewBox.getCenter(new V())
    target.y+=Math.min(8,height*.03)/camera.zoom
    controls.target.copy(target.applyMatrix4(camera.matrixWorld))
    camera.position.add(controls.target)
    camera.updateProjectionMatrix()
    composing=true
    controls.update()
    composing=false
  }

  const tagAreas=[]
  function label(text,point,id,active=false) {
    if (!text || point.x<0 || point.y<0 || point.x>width || point.y>height) return
    const short=text.length>19?text.slice(0,18)+'…':text
    ctx.font='600 11px system-ui, sans-serif'
    ctx.textAlign='center'
    ctx.textBaseline='middle'
    const w=ctx.measureText(short).width+10,h=17
    const x=Math.round(clamp(point.x-w/2,3,width-w-3)),y=Math.round(clamp(point.y-h/2,3,height-h-3))
    if (!active && tagAreas.some(t=>t.x<x+w && t.x+t.w>x && t.y<y+h && t.y+t.h>y)) return
    tagAreas.push({x,y,w,h,id})
    ctx.fillStyle=active?'#007d70':'#ffffffef'
    ctx.strokeStyle=active?'#fff':'#53687a77'
    ctx.lineWidth=1
    ctx.beginPath()
    ctx.roundRect(x+.5,y+.5,w,h,3)
    ctx.fill()
    ctx.stroke()
    ctx.fillStyle=active?'white':ink
    ctx.fillText(short,x+w/2+.5,y+9)
  }

  function ring(p,id) {
    const target=pins.get(id)
    if (!target || !p) return
    ctx.beginPath()
    ctx.arc(p.x,p.y,5,0,Math.PI*2)
    ctx.fillStyle='#ffc63e'
    ctx.fill()
    ctx.lineWidth=2
    ctx.strokeStyle='#005e56'
    ctx.stroke()
    label(target.device.d.tag+':'+target.pin.no,new V(p.x,p.y+17),id,true)
  }

  function wireContacts() {
    const placed=[], field=[]
    for (const [id,{device:{d},pin}] of pins) {
      if (d.face==='field') {
        field.push({id,text:'现场 · '+d.tag+':'+pin.no})
        continue
      }
      const p=projected(endpoint(id))
      if (p.x<0 || p.x>width || p.y<0 || p.y>height) continue
      const dot=p.clone()
      // Near edge-on, several physical pins can project to the same few
      // pixels. Spread the handles, keeping a leader to the true position.
      for (let n=1;n<=16 && placed.some(q=>Math.hypot(q.x-dot.x,q.y-dot.y)<11);n++) {
        dot.x=p.x+12*Math.ceil(n/2)*(n%2 ? 1 : -1)
      }
      const active=id===startPin || id===hoverPin
      placed.push(dot)
      ctx.lineWidth=1.4
      ctx.strokeStyle='#006b60'
      ctx.beginPath()
      ctx.moveTo(p.x,p.y)
      ctx.lineTo(dot.x,dot.y)
      ctx.stroke()
      ctx.beginPath()
      ctx.arc(dot.x,dot.y,active?5.5:4.3,0,Math.PI*2)
      ctx.fillStyle=active?'#ffd45d':'#f6fffc'
      ctx.fill()
      ctx.stroke()
      ctx.fillStyle='#007d70'
      ctx.beginPath()
      ctx.arc(dot.x,dot.y,1.8,0,Math.PI*2)
      ctx.fill()
      if (active) label(d.tag+':'+pin.no,new V(dot.x,dot.y-17),id,true)
      tagAreas.unshift({id,x:dot.x-5.5,y:dot.y-5.5,w:11,h:11})
    }
    if (!field.length) return
    // A list of external contacts, not a fictitious motor inside the cabinet.
    const entry=projected(endpoint(field[0].id))
    const x=clamp(entry.x,78,width-78)
    const y=clamp(entry.y+22,65,height-43-(field.length-1)*20)
    field.forEach(({id,text},i)=>label(text,new V(x,y+20*i),id,true))
  }

  function overlay() {
    ctx.clearRect(0,0,width,height)
    tagAreas.length=0
    const viewer=camera.position.clone().sub(controls.target).normalize()
    const showInside=!shell.visible || (viewer.z>0 && angle>1.16)
    const active=currentDevice(selection), wire=connections.get(selection)?.wire
    const tags=[]
    for (const item of devices.values()) {
      const {d,matrix}=item, selected=item===active
      if (d.face==='field') {
        if (selected) label(d.tag+' · 现场接口',projected(bounds(d.id)[0]),d.id,true)
        continue
      }
      const lamp=d.face==='door'&&d.kind==='lamp'
      const leaf=doorSide(project,d)
      const backVisible=viewer.dot(new V(Math.sin(leaf==='right'?-angle:angle),0,-Math.cos(angle)))>0
      if (!showInside && !lamp) continue
      if (!selected && !lamp && (d.face==='door'&&!backVisible || d.kind==='rail'||d.kind==='duct')) continue
      const center=new V(0,0,lamp&&!backVisible?-20:d.d)
      const pos=projected(worldPoint(d.face,center.applyMatrix4(matrix),leaf))
      if (selected) {
        const ps=bounds(d.id).map(projected)
        ctx.beginPath()
        for (let i=0;i<8;i++) for (const edge of [1,2,4]) if (!(i & edge)) {
          ctx.moveTo(ps[i].x,ps[i].y)
          ctx.lineTo(ps[i+edge].x,ps[i+edge].y)
        }
        ctx.lineWidth=1.55
        ctx.strokeStyle='#008a79'
        ctx.stroke()
        pos.y=Math.max(15,Math.min(...ps.map(p=>p.y))-12)
      } else if (lamp) {
        pos.y-=Math.max(16,Math.min(60,d.h*camera.zoom*.66))
      }
      const suffix=selected ? (item.model?' · STL':' · 占位') : ''
      tags.push({text:d.tag+suffix,pos,id:d.id,selected})
    }
    if (wire && showInside && !wiring) {
      const routed=connections.get(selection).route
      if (!routed?.points?.length) label(wire.no+' · 无可用路径',new V(width/2,height-53),wire.id,true)
      for (const id of [wire.from,wire.to]) {
        const point=endpoint(id)
        if (point) ring(projected(point),id)
      }
    } else if (pins.has(selection) && showInside) {
      ring(projected(endpoint(selection)),selection)
    }
    tags.sort((a,b)=>b.selected-a.selected).forEach(t=>label(t.text,t.pos,t.id,t.selected))
    if (wiring && showInside) wireContacts()
    const start=pins.get(startPin)
    ui.key.textContent=!wiring ? modelStatus : !showInside ? '打开柜门或隐藏外壳后选择端子' :
      start ? start.device.d.tag+':'+start.pin.no+' → 请选择终点' : '请选择起点端子'

    // Screen-space axis triad follows orbit and stays readable at any zoom.
    const x=33,y=height-34
    ctx.font='600 10px system-ui, sans-serif'
    ctx.textAlign='center'
    ctx.textBaseline='middle'
    const axes=[[1,0,0,'X','#c06055'],[0,-1,0,'Y','#368673'],[0,0,1,'Z','#3477b0']]
      .map(([a,b,c,text,color])=>({v:new V(a,b,c).transformDirection(camera.matrixWorldInverse),text,color}))
    for (const {v,text,color} of axes.sort((a,b)=>a.v.z-b.v.z)) {
      ctx.lineWidth=1.8
      ctx.strokeStyle=ctx.fillStyle=color
      ctx.beginPath()
      ctx.moveTo(x,y)
      ctx.lineTo(x+17*v.x,y-17*v.y)
      ctx.stroke()
      ctx.fillText(text,x+24*v.x,y-24*v.y)
    }
  }

  function draw() {
    if (!alive || frame || !project || !width || !height) return
    frame=requestAnimationFrame(now=>{
      if (surfacesChanged) rebuild()
      if (swing) {
        const t=clamp((now-swing.start)/swing.duration,0,1)
        swingTo(T.MathUtils.lerp(swing.a,swing.b,t*t*(3-2*t)))
        if (t>=1) swing=null
      }
      if (autoFit) compose()
      scene.updateMatrixWorld(true)
      camera.updateMatrixWorld()
      if (renderer) renderer.render(scene,camera)
      else softwareDraw(fallback,scene,camera)
      overlay()
      frame=0
      if (swing) draw()
    })
  }

  function openAngle() {
    if(project&&doorSplit(project.door))return rad(clamp(121+12*(width/Math.max(height,1)-.5),121,144))
    return rad(clamp(99+23*(width/Math.max(height,1)-.5),99,125))
  }
  function buttons() {
    const pair=project&&doorSplit(project.door)
    const title=(opened?'关闭':'打开')+(pair?'双开门':'柜门')
    ui.door.title=title
    ui.door.setAttribute('aria-label',title)
    ui.door.querySelector('span').textContent=pair?(opened?'关双门':'开双门'):(opened?'关门':'开门')
    ui.shell.title=shell.visible?'隐藏外壳':'显示外壳'
    ui.shell.setAttribute('aria-label',ui.shell.title)
    ui.shell.setAttribute('aria-pressed',String(shell.visible))
  }
  function toggleDoor() {
    if (!project) return
    opened=!opened
    const target=opened?openAngle():0
    swing={start:performance.now(),duration:440,a:angle,b:target}
    if (!renderer || matchMedia('(prefers-reduced-motion: reduce)').matches) {
      swing=null
      swingTo(target)
    }
    autoFit=true
    focusId=''
    buttons()
    draw()
  }

  function fit(id='') {
    autoFit=true
    focusId=id
    if (id && !opened && shell.visible) {
      opened=true
      swing=null
      swingTo(openAngle())
      buttons()
    }
    draw()
  }

  function update(p,a,id='',view={}) {
    const nextKey=p.id+'|'+p.revision
    const layout=JSON.stringify([p.panel,p.door,p.depth,p.devices])
    const newWires=JSON.stringify([p.wires,p.entry,a?.routes])
    const switching=projectKey!==nextKey
    const changed=layout!==layoutKey || switching
    const previous=selection
    const entering=!wiring && view.tool==='wire'
    wiring=view.tool==='wire'
    startPin=view.start||''
    if (!wiring) hoverPin=''
    canvas.style.cursor=wiring?'crosshair':''
    project=p
    selection=id
    if (switching) {
      swing=null
      projectKey=nextKey
      opened=shell.visible=skin.visible=rightSkin.visible=true
      autoFit=true
      focusId=''
      angle=openAngle()
      door.rotation.y=-angle
      buttons()
    }
    if (changed) {
      rebuild()
      layoutKey=layout
    }
    if (changed || wireKey!==newWires) {
      wireKey=newWires
      for (const connection of connections.values()) clearWire(connection)
      connections.clear()
      const paths=cablePaths(p,a?.routes)
      p.wires.forEach(wire=>{
        const route=a?.routes?.[wire.id],path=paths.get(wire.id)
        const item={wire,route,path,crossing:path?.points.some(pt=>pt.face==='door')}
        connections.set(wire.id,item)
        buildWire(item)
      })
    } else if (selection!==previous) {
      for (const key of [selection,previous]) if (connections.has(key)) buildWire(connections.get(key))
    }
    if (!switching && previous!==selection && selection && width && height) {
      const offScreen=bounds(selection).map(projected).every(p=>p.x<0 || p.y<0 || p.x>width || p.y>height)
      if (focusId || offScreen || (!opened && shell.visible && currentDevice(selection)?.d.face!=='door')) {
        fit(selection)
      }
    }
    if (entering && shell.visible && !opened) toggleDoor()
    draw()
  }

  function resize() {
    width=root.clientWidth
    height=root.clientHeight
    if (!width || !height) return
    const ratio=Math.min(devicePixelRatio||1,renderer?2:1.5)
    hud.width=Math.round(width*ratio)
    hud.height=Math.round(height*ratio)
    ctx.setTransform(ratio,0,0,ratio,0,0)
    if (renderer) {
      renderer.setPixelRatio(ratio)
      renderer.setSize(width,height,false)
    } else {
      canvas.width=hud.width
      canvas.height=hud.height
    }
    Object.assign(camera,{left:-width/2,right:width/2,top:height/2,bottom:-height/2})
    camera.updateProjectionMatrix()
    if (autoFit && opened && !swing) swingTo(openAngle())
    draw()
  }

  const raycaster=new T.Raycaster()
  function pick(event) {
    const rect=canvas.getBoundingClientRect()
    const x=event.clientX-rect.left, y=event.clientY-rect.top
    const tag=tagAreas.find(t=>x>=t.x && x<=t.x+t.w && y>=t.y && y<=t.y+t.h)
    if (tag) return tag.id
    raycaster.setFromCamera({x:x/width*2-1,y:1-y/height*2},camera)
    const objects=[]
    scene.traverseVisible(node=>{if (node.isMesh) objects.push(node)})
    const hit=raycaster.intersectObjects(objects,false)[0]
    if (hit?.object.userData.id) return hit.object.userData.id
    // Make thin wires easy to pick without selecting through the closed door.
    let id=hit?.object.userData.ids?.[hit.instanceId] || ''
    let nearest=(4.5/camera.zoom)**2
    const point=new V()
    for (const item of connections.values()) if (item.mesh) {
      for (let i=1;i<item.points.length;i++) {
        const d=raycaster.ray.distanceSqToSegment(item.points[i-1],item.points[i],point)
        if (d<nearest && (!hit || point.distanceTo(raycaster.ray.origin)<hit.distance+3.2)) {
          nearest=d
          id=item.wire.id
        }
      }
    }
    return id
  }
  let down
  canvas.addEventListener('pointermove',e=>{
    if (!wiring || e.buttons) return
    const rect=canvas.getBoundingClientRect()
    const x=e.clientX-rect.left,y=e.clientY-rect.top
    const hit=tagAreas.find(t=>pins.has(t.id) && x>=t.x && x<=t.x+t.w && y>=t.y && y<=t.y+t.h)
    const id=hit?.id||''
    if (id!==hoverPin) {hoverPin=id; draw()}
  })
  canvas.addEventListener('pointerdown',e=>{
    down=e.isPrimary && e.button===0 ? {x:e.clientX,y:e.clientY} : null
  })
  canvas.addEventListener('pointerup',e=>{
    if (down && Math.hypot(down.x-e.clientX,down.y-e.clientY)<4) onSelect(pick(e))
    down=null
  })
  canvas.addEventListener('dblclick',e=>fit(pick(e)))
  controls.addEventListener('change',()=>{
    if (composing) return
    autoFit=false
    focusId=''
    draw()
  })
  ui.door.onclick=toggleDoor
  ui.shell.onclick=()=>{
    shell.visible=skin.visible=rightSkin.visible=!shell.visible
    buttons()
    draw()
  }
  ui.reset.onclick=()=>fit()
  buttons()
  const observer=new ResizeObserver(resize)
  observer.observe(root)
  resize()
  function dispose() {
    alive=false
    observer.disconnect()
    controls.dispose()
    cancelAnimationFrame(frame)
    for (const connection of connections.values()) clearWire(connection)
    for (const key of surfaces.keys()) dropSurface(key)
    for (const model of models.values()) {
      model.abort.abort()
      model.geometry?.dispose()
    }
    scene.traverse(node=>{ if (node.isInstancedMesh) node.dispose() })
    Object.values(assets).forEach(asset=>asset.dispose())
    lights.shadow.dispose()
    renderer?.dispose()
    root.remove()
  }
  return {update,fit,dispose}
}
