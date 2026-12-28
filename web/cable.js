import {size} from './model.js'

// Outside diameter in mm, for display only. A missing jacket size is estimated
// from the equivalent round conductor and a thin insulation allowance.
export function wireDiameter(w) {
  if (Number.isFinite(w.outerDiameter) && w.outerDiameter>0) return w.outerDiameter
  const area=Number.isFinite(w.area) && w.area>0 ? w.area : .5
  return .8+Math.sqrt(4*area/Math.PI)
}

function terminalLimit({d,t}) {
  if (d.face==='field') return Infinity
  const pitch=Math.min(...d.pins.filter(p=>p!==t).map(p=>Math.hypot(p.x-t.x,p.y-t.y)).filter(n=>n>0))
  return Math.min(pitch*.78,Math.min(d.w,d.h)*.75)
}

// Order the conductors at the common opening by their approach direction.
// The opening stays centred on the project entry, but every core gets its
// own centreline. Reuse the engine's existing tracks around the last elbow.
function spreadEntry(group,axis) {
  const along=axis==='x'?'y':'x'
  group.sort((a,b)=>a.run[2][axis]-b.run[2][axis])
  let offset=-group.reduce((total,g)=>total+g.diameter+.45,0)/2
  for (const {run,diameter} of group) {
    const pitch=diameter+.45
    run[0][axis]+=offset+pitch/2
    run[1][axis]=run[0][axis]
    offset+=pitch
  }
  for (const sign of [-1,1]) {
    const side=group.map(g=>g.run).filter(g=>Math.sign(g[2][axis]-g[0][axis])===sign && g[3]?.[axis]===g[2][axis])
    if (side.length<2) continue
    const direction=Math.sign(side[0][0][along]-side[0][1][along])
    const tracks=side.map(g=>g[1][along]).sort((a,b)=>direction*(a-b))
    side.sort((a,b)=>sign*(a[2][axis]-b[2][axis]))
    side.forEach((g,i)=>g[1][along]=g[2][along]=tracks[i])
  }
}

function spreadHinge(group) {
  // A row feeding the side duct should turn in nested order. Swap only
  // lanes on the same pair of ducts, without moving any terminal.
  const bundles=new Map()
  for (const {panel,key} of group) {
    if (panel.length!==5 || panel[0].x!==panel[1].x || panel[2].x!==panel[3].x) continue
    if (!bundles.has(key)) bundles.set(key,[])
    bundles.get(key).push(panel)
  }
  for (const runs of bundles.values()) {
    const sign=Math.sign(runs[0][1].y-runs[0][0].y)
    const rows=runs.map(p=>p[1].y).sort((a,b)=>sign*(a-b))
    const cols=runs.map(p=>p[2].x).sort((a,b)=>b-a)
    runs.sort((a,b)=>a[0].x-b[0].x).forEach((p,i)=>{
      p[1].y=p[2].y=rows[i]
      p[2].x=p[3].x=cols[i]
    })
  }
  group.sort((a,b)=>a.panel[0].y-b.panel[0].y || a.panel[0].x-b.panel[0].x)
  const pitch=Math.min(2.15,20/Math.max(1,group.length-1))
  group.forEach(({panel,door},i)=>{
    const shift=(i-(group.length-1)/2)*pitch
    const hinge=panel.at(-1)
    if (hinge.y===panel.at(-2)?.y && panel.length>2) panel.at(-2).y+=shift
    if (panel.length>1) hinge.y+=shift
    // Move whole runs together, never the vertical drop to a door contact.
    const original=door.map(q=>({...q}))
    for (let j=1;j<door.length-1;j++) {
      const a=original[j-1],b=original[j]
      if (a.y===b.y) door[j-1].y=door[j].y=b.y+shift
      else if (a.x===b.x && j>1) door[j-1].x=door[j].x=b.x-shift
    }
    if (door.length>1) door[0].y=hinge.y
  })
}

// Extend straight out of each real contact, clear its housing, then slope
// down to the local trough. A tall device must not raise the opposite end.
function lead(points,d,diameter) {
  if (d.face==='field') return
  const [a,b]=points
  a.z=d.d+1
  const z=a.z+Math.max(4,diameter*1.5)
  const stub=[{...a,z}]
  const [w,h]=size(d)
  const dx=b.x-a.x,dy=b.y-a.y
  if (z>b.z && (dx || dy)) {
    const edge=dx ? (dx>0?d.x+w-a.x:a.x-d.x) : (dy>0?d.y+h-a.y:a.y-d.y)
    const t=Math.min(.85,Math.max(0,edge+diameter)/Math.hypot(dx,dy))
    if (t>0) stub.push({...a,x:a.x+dx*t,y:a.y+dy*t,z})
  }
  points.splice(1,0,...stub)
}

// All edits here apply to private display points. Keep the analysed route,
// duct constraints and cutting length unchanged, including for reversed wires.
export function cablePaths(project,routes) {
  const parts=new Map(project.devices.map(d=>[d.id,d]))
  const pins=new Map(project.devices.flatMap(d=>d.pins.map(t=>[t.id,{d,t}])))
  const paths=new Map(), entries={x:[],y:[]}, hinges=[]
  for (const wire of project.wires) {
    const route=routes?.[wire.id], start=pins.get(wire.from), end=pins.get(wire.to)
    if (!route?.points?.length || !start || !end) continue
    const diameter=Math.min(wireDiameter(wire),terminalLimit(start),terminalLimit(end))
    const ducts=route.path.map(id=>parts.get(id))
    const depth=face=>Math.max(0,...ducts.filter(d=>d?.face===face).map(d=>d.d))+1.5+diameter/2
    if(route.points.some(pt=>pt.leaf)){
      // 双开门导线可有「左门、安装板、右门」三段，按路径原序保留每段所在门扇。
      paths.set(wire.id,{points:route.points.map(pt=>({...pt,z:depth(pt.face)})),diameter})
      continue
    }
    const panel=(route.front?.length ? route.front : route.points.filter(p=>p.face==='panel')).map(p=>({...p,z:depth('panel')}))
    const door=route.points.filter(p=>p.face==='door').map(p=>({...p,z:depth('door')}))
    const reverse=route.points[0].face==='door'
    const points=reverse ? door.concat(panel) : panel.concat(door)
    if (points.length<2) continue
    if (panel.length && door.length) {
      const key=ducts.filter(d=>d?.face==='panel').map(d=>d.id).sort().join('/')
      hinges.push({panel:reverse?panel.reverse():panel,door:reverse?door.reverse():door,key})
    }
    if (start.d.face==='field' || end.d.face==='field') {
      const run=start.d.face==='field'?points:points.slice().reverse()
      const [a,b,c]=run
      if (c && a.face===c.face) {
        if (a.x===b.x && b.y===c.y) entries.x.push({run,diameter})
        if (a.y===b.y && b.x===c.x) entries.y.push({run,diameter})
      }
    }
    paths.set(wire.id,{points,diameter})
  }
  spreadEntry(entries.x,'x')
  spreadEntry(entries.y,'y')
  spreadHinge(hinges)
  for (const wire of project.wires) {
    const path=paths.get(wire.id)
    if (!path) continue
    const {points,diameter}=path
    lead(points,pins.get(wire.from).d,diameter)
    lead(points.reverse(),pins.get(wire.to).d,diameter)
    points.reverse()
  }
  return paths
}
