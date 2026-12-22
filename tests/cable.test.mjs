import test from 'node:test'
import assert from 'node:assert/strict'
import {wireDiameter,cablePaths} from '../web/cable.js'

const point=(x,y,face='panel')=>({x,y,face})
const duct={id:'D',face:'panel',pins:[],d:35}
const terminal={id:'T',face:'panel',x:10,y:10,w:40,h:20,d:47,rotation:0,
  pins:[{id:'a',x:10,y:15},{id:'b',x:15,y:15}]}

test('线径优先取外径，缺省时按截面估算',()=>{
  assert.equal(wireDiameter({outerDiameter:2.8,area:.25}),2.8)
  assert.ok(wireDiameter({area:.25})<wireDiameter({area:2.5}))
  assert.ok(wireDiameter({area:null})>0)
})

test('正反向现场导线均垂直入孔、平行出槽，保留原路径与下料数据',()=>{
  const field={id:'M',face:'field',pins:[{id:'m1'},{id:'m2'}]}
  const project={devices:[terminal,duct,field],wires:[
    {id:'1',from:'a',to:'m1',area:.75},{id:'2',from:'m2',to:'b',area:.75}
  ]}
  const line=(x,y)=>[point(x,25),point(x,y),point(80,y),point(80,80)]
  const routes={
    1:{path:['D'],points:line(20,60),front:line(20,59),cut:180},
    2:{path:['D'],points:line(25,60).reverse(),front:line(25,61).reverse(),cut:175}
  }
  const original=structuredClone(routes)
  const paths=cablePaths(project,routes)
  const a=paths.get('1').points,b=paths.get('2').points.reverse()
  assert.deepEqual(routes,original)
  for (const [run,x] of [[a,20],[b,25]]) {
    assert.deepEqual(run[0],{x,y:25,face:'panel',z:48})
    assert.equal(run[1].x,x)
    assert.equal(run[1].y,25)
    assert.ok(run[1].z>run[0].z)
    assert.equal(run.at(-1).x,run.at(-2).x)
    assert.ok(run.at(-1).z<run[0].z)
  }
  assert.ok(a.at(-1).x+paths.get('1').diameter<b.at(-1).x)
  assert.ok(a.at(-2).y>b.at(-2).y)
})

test('过门线使用本侧槽深，铰链两侧逐根对齐，密排孔限制直径',()=>{
  const door={...terminal,id:'H',face:'door',d:80,pins:[{id:'c',x:10,y:15},{id:'d',x:12,y:15}]}
  const project={devices:[terminal,door,duct,{...duct,id:'G',face:'door',d:25}],wires:[
    {id:'1',from:'a',to:'c',outerDiameter:6},{id:'2',from:'d',to:'b',area:.25}
  ]}
  const line=(x,u)=>[point(x,25),point(x,60),point(0,60),point(0,60,'door'),point(u,60,'door'),point(u,25,'door')]
  const paths=cablePaths(project,{1:{path:['D','G'],points:line(20,20)},2:{path:['G','D'],points:line(25,22).reverse()}})
  assert.ok(paths.get('1').diameter<2)
  const rows=new Set()
  for(const {points} of paths.values()){
    const [a,b]=points.filter(p=>p.x===0).sort((a,b)=>b.z-a.z)
    assert.equal(a.face,'panel')
    assert.equal(b.face,'door')
    assert.equal(a.y,b.y)
    assert.equal(a.z-b.z,10)
    rows.add(a.y)
  }
  assert.equal(rows.size,2)
})
