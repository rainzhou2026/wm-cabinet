import * as T from './vendor/three.module.min.js'
import {OrbitControls} from './vendor/OrbitControls.js'
import {cabinetFamily,isDrawer} from './switchgear-drawing.js'

// 已知外形时按毫米建模，否则整列使用统一的示意比例，避免混用估值与实测尺寸。
export function scene(node,row,selected,pick){
  const sized=row.cabinets.every(c=>c.width&&c.height&&c.depth)
  const scale=sized?2.2/Math.max(...row.cabinets.map(c=>c.height)):1
  const sizes=row.cabinets.map(c=>sized?[c.width*scale,c.height*scale,c.depth*scale]:[.88,2.2,.96])
  const total=sizes.reduce((s,v)=>s+v[0],0), deep=Math.max(...sizes.map(s=>s[2]))
  const world=new T.Scene(), camera=new T.OrthographicCamera(-1,1,1,-1,.01,500)
  world.background=new T.Color('#edf2f6')
  const renderer=new T.WebGLRenderer({antialias:true})
  renderer.setPixelRatio(Math.min(2,devicePixelRatio))
  const canvas=renderer.domElement
  canvas.setAttribute('aria-label','成套柜列，可拖动旋转、滚轮缩放、点击选择柜体')
  node.append(canvas)
  const orbit=new OrbitControls(camera,canvas)
  orbit.maxPolarAngle=Math.PI*.49
  orbit.target.set(0,1.05,0)
  camera.position.set(5,4,10).normalize().multiplyScalar(total+deep+10).add(orbit.target)
  orbit.update()
  const sun=new T.DirectionalLight(0xffffff,2.1)
  sun.position.set(5,8,4)
  world.add(sun,new T.HemisphereLight(0xfaffff,0xb4bdcf,1.65))
  const grid=new T.GridHelper(Math.ceil(total+deep+10),Math.ceil(total+deep+10)*2,0xa8bac6,0xd3dfe6)
  grid.position.y=-.002
  world.add(grid)
  const geometry=new T.BoxGeometry(),materials=new Map(),units=[]
  function box(parent,color,x,y,z,w,h,d){
    if(!materials.has(color))materials.set(color,new T.MeshStandardMaterial({color,roughness:.59,metalness:.18}))
    const obj=new T.Mesh(geometry,materials.get(color))
    obj.position.set(x,y,z);obj.scale.set(w,h,d);parent.add(obj)
    return obj
  }
  const edges='#556a7c', base='#2d4153', face='#cfdae2'
  let start=-total/2
  row.cabinets.forEach((c,i)=>{
    const [w,h,d]=sizes[i],unit=new T.Group()
    units.push(unit)
    unit.scale.set(w,h,d)
    unit.position.set(start+w/2,0,(deep-d)/2)
    start+=w
    unit.userData.index=i
    world.add(unit)
    box(unit,base,0,.025,0,.97,.05,.96)
    box(unit,'#8699a7',0,.52,0,.992,.94,.996)
    box(unit,face,0,.986,0,.98,.018,.992)
    box(unit,i===selected?'#1068a9':base,0,.942,.504,.96,.078,.022)
    box(unit,'#bccad4',0,.8,.505,.96,.2,.02)
    box(unit,base,-.19,.8,.523,.34,.116,.024)
    box(unit,'#60c6d2',-.19,.812,.538,.25,.06,.01)
    for(let k=0;k<3;k++){
      box(unit,['#209871','#c7403d','#e5a424'][k],.07+k*.13,.824,.536,.06,.025,.03)
      box(unit,base,.07+k*.13,.77,.536,.05,.026,.03)
    }
    const family=cabinetFamily(row,c),drawer=isDrawer(c,family)
    const count=drawer?Math.min(8,c.qty):1
    for(let k=0;k<count;k++){
      const dh=.638/count,y=.056+dh*(k+.5)
      box(unit,i===selected?'#a6cbe7':face,0,y,.508,.96,dh-.008,.032)
      box(unit,base,.38,y,.54,.038,Math.min(dh*.5,.107),.038)
      if(drawer)box(unit,edges,-.18,y,.536,.22,.026,.022)
    }
    if(!drawer && c.role!=='spare'){
      box(unit,base,-.04,.538,.54,.46,.13,.052)
      box(unit,'#c6d6df',-.04,.538,.576,.09,.08,.03)
      for(let k=0;k<5;k++)box(unit,edges,0,.12+k*.02,.528,.54,.006,.01)
    }
    const label=document.createElement('canvas');label.width=512;label.height=96
    const ctx=label.getContext('2d');ctx.fillStyle='white';ctx.font='600 60px Microsoft YaHei, sans-serif'
    ctx.textAlign='center';ctx.fillText(c.tag+'  '+family,256,70,480)
    const map=new T.CanvasTexture(label)
    map.colorSpace=T.SRGBColorSpace
    const mesh=new T.Mesh(new T.PlaneGeometry(.89,.07),new T.MeshBasicMaterial({map,transparent:true}))
    mesh.position.set(0,.942,.519);unit.add(mesh)
  })
  const draw=()=>renderer.render(world,camera)
  function fit(){
    const w=Math.max(node.clientWidth,1),h=Math.max(node.clientHeight,1)
    const half=Math.max((total+deep*.55)*.62*h/w,1.72+(total+deep)*.09)
    Object.assign(camera,{left:-half*w/h,right:half*w/h,top:half,bottom:-half})
    camera.updateProjectionMatrix()
    renderer.setSize(w,h,false)
    draw()
  }
  const observer=new ResizeObserver(fit)
  observer.observe(node);orbit.addEventListener('change',draw);fit()
  let startXY
  canvas.onpointerdown=e=>{startXY=[e.clientX,e.clientY]}
  canvas.onpointerup=e=>{
    if(!startXY||Math.hypot(e.clientX-startXY[0],e.clientY-startXY[1])>4)return
    const r=canvas.getBoundingClientRect(),ray=new T.Raycaster()
    ray.setFromCamera(new T.Vector2((e.clientX-r.left)/r.width*2-1,1-(e.clientY-r.top)/r.height*2),camera)
    const hit=ray.intersectObjects(units,true)[0]
    if(hit)pick(hit.object.parent.userData.index)
  }
  return ()=>{
    observer.disconnect();orbit.dispose()
    world.traverse(o=>{o.geometry?.dispose();o.material?.map?.dispose();o.material?.dispose()})
    renderer.dispose();renderer.forceContextLoss();canvas.remove()
  }
}
