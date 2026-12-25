import test from 'node:test'
import assert from 'node:assert/strict'
import {arrange,check,clear,connect,course,history,newBoard,remove} from '../web/training-model.js'

const line=(from,to)=>({from,to})
const project={
  devices:[
    {tag:'XD.9',kind:'terminal',pins:[{id:'a',no:'B',layer:1,side:'左'},{id:'b',no:'B',layer:2,side:'左'}]},
    {tag:'HL1',pins:[{id:'c',no:'X1'},{id:'d',no:'X2'}]},
    {tag:'A1',pins:[{id:'e',no:'X1'},{id:'f',no:'X2'}]}
  ],
  wires:[line('a','c'),line('b','d'),line('a','e')]
}

test('参考接线使用端子 ID 区分同号的不同层，不改动原工程',()=>{
  const original=structuredClone(project),board=newBoard()
  const {pins,sets}=course(project)
  assert.equal(sets[0].lines.length,2)
  assert.notEqual(pins.get('a').name,pins.get('b').name)
  assert.equal(connect(board,pins,'c','a','蓝色'),'')
  assert.equal(connect(board,pins,'a','e','红色'),'')
  assert.match(connect(board,pins,'a','c','黑色'),/已经相连/)
  assert.match(connect(board,pins,'c','c','黑色'),/自身/)
  assert.match(connect(board,pins,'a','unknown','黑色'),/找不到/)
  assert.equal(board.undo.length,2)
  assert.equal(check(project.wires,board.lines).correct,2)
  assert.deepEqual(project,original)
})

test('端点改接、换色、删线和清空均可撤销，改接重复不破坏旧线',()=>{
  const board=newBoard(),{pins}=course(project)
  connect(board,pins,'a','b','红色')
  connect(board,pins,'c','d','红色')
  assert.match(connect(board,pins,'d','c','红色',0),/已经相连/)
  assert.equal(board.lines[0].to,'b')
  connect(board,pins,'a','c','蓝色',0)
  assert.equal(board.lines[0].color,'蓝色')
  remove(board,1)
  clear(board)
  assert.equal(board.lines.length,0)
  history(board,'undo');history(board,'undo')
  assert.equal(board.lines.length,2)
  history(board,'redo')
  assert.equal(board.lines.length,1)
  connect(board,pins,'d','a','绿色')
  assert.equal(board.redo.length,0)
})

test('对照答案判分，反接有效，漏接、重复、错接、额外导线不能满分',()=>{
  const r=project.wires
  assert.equal(check(r,[]).score,0)
  assert.equal(check(r,r.map(w=>line(w.to,w.from)).reverse()).score,100)
  const partial=check(r,[line('c','a'),line('a','c'),line('a','d')])
  assert.deepEqual(partial.results,[0,-2,-1])
  assert.deepEqual(partial.matched,[0,-1,-1])
  assert.equal(partial.missing,2)
  assert.equal(partial.extra,2)
  assert.equal(partial.score,20)
  assert.equal(check(r,[...r,line('b','f')]).score,75)
  assert.equal(check([],[]).exact,false)
  const large=Array.from({length:270},(_,i)=>line('p',i))
  assert.equal(check(large,large.slice(1)).score,99)
})

test('排除无效参考线，全柜搜索和跨页选择保留端点',()=>{
  const {pins,sets,omitted}=course({...project,wires:[...project.wires,line('c','a'),line('b','b'),line('d','unknown')]})
  assert.equal(omitted,3)
  const all=sets.at(-1).lines
  for(const exam of [true,false]){
    const bank=arrange(pins,all,['f','b','invalid'],exam).flat()
    assert.deepEqual(bank.sort(),['a','b','c','d','e','f'])
  }
  assert.equal(course({devices:[],wires:[]}).sets.length,0)
})
