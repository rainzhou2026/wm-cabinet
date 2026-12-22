import test from 'node:test'
import assert from 'node:assert/strict'
import {replacePart,template} from '../web/model.js'
const pin=(id,no,role,side='内侧')=>({id,no,role,layer:'1',side,capacity:1})
const x={id:'x',tag:'X1',model:'X',face:'panel',confirmed:true,pins:[
  pin('a','03','指示输出'),pin('b','03','备用','外侧'),pin('c','04','指示返回')
]}
const h={id:'h',tag:'H1',model:'H',face:'door',confirmed:true,pins:[
  pin('d','1','指示输入'),pin('e','2','指示返回')
]}
test('T05 柜门模板批量应用，并保留手工锁定导线',()=>{
  const p={devices:[x,h],wires:[],rules:{models:['X','H'],roles:[['指示输出','指示输入'],['指示返回','指示返回']]}}
  p.wires=template(p,'x','h').map(r=>r.wire)
  p.wires[0].locked=true
  const before=structuredClone(p.wires)
  assert.deepEqual(p.wires.map(w=>w.no),['W001','W002'])
  assert.deepEqual(template(p,'x','h').map(r=>r.status),['保留','保留'])
  assert.deepEqual(p.wires,before)
})
test('T06 少一个引脚且端子顺序变化，保留可匹配的原始 ID',()=>{
  const alt={...x,pins:[x.pins[2],x.pins[1]]}
  const {d,unmatched}=replacePart(x,alt)
  assert.deepEqual(d.pins.map(t=>t.id),['c','b'])
  assert.deepEqual(unmatched.map(t=>t.id),['a'])
  assert.equal(x.pins[0].id,'a')
})
