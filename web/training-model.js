import {pinMap} from './model.js'

export const groupNames={door:'柜门',io:'控制',ac:'进线',dc:'直流供电',axis:'驱动',field:'现场接线',enc:'编码反馈',power:'供电与 FE',emr:'机械输出',ssr:'固态输出'}
export const perPage=6
// 两端按工程内的接点 ID 匹配。端子编号可能重名，线号和点击方向不参与判分。
export const pair=({from,to})=>JSON.stringify([from,to].sort())

export function course(project){
  const pins=pinMap(project),seen=new Set(),labels=new Map()
  for(const pin of pins.values())labels.set(pin.label,(labels.get(pin.label)||0)+1)
  for(const pin of pins.values()){
    pin.name=labels.get(pin.label)>1?pin.detail:pin.label
  }
  const wires=project.wires.filter(w=>{
    if(!pins.has(w.from)||!pins.has(w.to)||w.from===w.to||seen.has(pair(w)))return false
    seen.add(pair(w))
    return true
  })
  const sets=[]
  const add=(name,lines)=>{if(lines.length)sets.push({name,lines})}
  const byTag=pattern=>wires.filter(w=>[w.from,w.to].some(id=>pattern.test(pins.get(id).d.tag)))
  const lights=byTag(/^HL(1|2|6)$/)
  if(lights.length&&lights.length<wires.length)add('入门 · 柜门指示灯',lights)
  const buttons=byTag(/^SB\d+$/)
  if(buttons.length>=5)add('五线练习 · 按钮',buttons.slice(0,5))
  for(const [id,name] of Object.entries(groupNames)){
    const lines=wires.filter(w=>w.group===id)
    if(lines.length<wires.length)add('回路 · '+name,lines)
  }
  add('整柜接线',wires)
  return {pins,sets,omitted:project.wires.length-wires.length}
}

export function check(reference,attempt){
  // 每根标准线最多得分一次，多接的线也计入分母，防止靠穷举得满分。
  const targets=new Map(reference.map((w,i)=>[pair(w),i]))
  const matched=reference.map(()=>-1)
  const results=attempt.map((w,i)=>{
    const target=targets.get(pair(w))
    if(target===undefined)return -1
    if(matched[target]!==-1)return -2
    matched[target]=i
    return target
  })
  const total=reference.length,correct=matched.filter(i=>i!==-1).length
  const extra=attempt.length-correct,missing=total-correct
  const exact=total>0&&!extra&&!missing
  const score=exact?100:Math.min(99,Math.round(100*correct/(total+extra||1)))
  return {total,correct,missing,extra,score,exact,results,matched}
}

export function newBoard(){
  return {lines:[],undo:[],redo:[]}
}
function commit(board,next){
  board.undo.push(board.lines)
  if(board.undo.length>150)board.undo.shift()
  board.lines=next
  board.redo=[]
}
export function connect(board,pins,from,to,color,at=-1){
  if(!pins.has(from)||!pins.has(to))return '找不到端子，请重新选择。'
  if(from===to)return '不能连接到自身，请选择另一个端子。'
  if(at>=board.lines.length||at< -1)return '请重新选择导线。'
  const next={from,to,color}
  if(board.lines.some((w,i)=>at!==i&&pair(w)===pair(next)))return '这两个端子已经相连，请换一对端子。'
  const lines=board.lines.slice()
  lines[at===-1?lines.length:at]=next
  commit(board,lines)
  return ''
}
export function remove(board,at){
  if(at>=0&&at<board.lines.length)commit(board,board.lines.filter((_,i)=>i!==at))
}
export function clear(board){
  if(board.lines.length)commit(board,[])
}
export function history(board,action){
  if(!board[action]?.length)return
  board[action==='undo'?'redo':'undo'].push(board.lines)
  board.lines=board[action].pop()
}

// 每页展开六条参考线的端子，跨页接线或选中其他端子时保留相应接点。
export function arrange(pins,lines,more=[],exam=false){
  const left=new Set(),right=new Set()
  const rank=id=>pins.get(id).d.kind==='terminal'||/^X[A-Z]/.test(pins.get(id).d.tag)
  const has=id=>left.has(id)||right.has(id)
  for(const {from,to} of lines){
    const [a,b]=rank(to)&&!rank(from)?[to,from]:[from,to]
    if(!has(a))(left.has(b)?right:left).add(a)
    if(!has(b))(right.has(a)?left:right).add(b)
  }
  for(const id of more)if(pins.has(id)&&!has(id))(left.size>right.size?right:left).add(id)
  const sort=(a,b)=>pins.get(a).name.localeCompare(pins.get(b).name,'zh-CN',{numeric:true})
  const a=[...left].sort(sort),b=[...right].sort(sort)
  if(exam&&b.length>2)b.push(...b.splice(0,Math.ceil(b.length/2)))
  return [a,b]
}
