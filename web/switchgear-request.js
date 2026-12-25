// 只传递识别到的模板选项。原始需求与库存留在控制柜页面。
export function switchgearRequest(requirement){
  const text=requirement.normalize('NFKC').toUpperCase().replace(/\s/g,'')
  const family=text.match(/KYN28A-?12|GGD|GCK|GCS|MNS|环网柜|RMU/)?.[0]
  const box=/箱式变电站|箱变/.test(text)
  const hv=text.match(/(?:^|[^\d.])(6|10)(?:KV|千伏)/)?.[1]
  const lv=text.match(/(?:^|[^\d.])(380|400)(?:V|伏)/)?.[1]
  if(!box&&!family&&!/(高压|低压|中压|高低压)(成套)?(开关|配电|进线|出线)?柜|成套配电柜|母联柜|电容补偿柜/.test(text)
      &&!((hv||lv)&&/配电柜|开关柜|进线柜|出线柜/.test(text)))return null
  const kind=box?'box':/KYN|环网柜|RMU|高压|中压/.test(text)||hv?'high':'low'
  const params=new URLSearchParams({preset:kind})
  if(/KYN28A-?12/.test(text))params.set('highFamily','KYN28A-12')
  else if(/环网柜|RMU/.test(text))params.set('highFamily','RMU')
  const low=text.match(/GGD|GCK|GCS|MNS/)?.[0]
  if(low)params.set('lowFamily',low)
  if(hv)params.set('hv',String(+hv*1000))
  if(lv)params.set('lv',lv)
  if(!box&&!/无母联|不设母联|不带母联/.test(text)&&/双进线|母联/.test(text))params.set('layout','split')
  const feeders=text.match(/(\d+)(?:台|面|个)出线柜|出线柜[×X*]?(\d+)(?:台|面|个)?/)
  const count=feeders&&Number(feeders[1]||feeders[2])
  if(count>=1&&count<=12)params.set('feeders',String(count))
  return './switchgear.html?'+params
}
