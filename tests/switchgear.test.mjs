import test from 'node:test'
import assert from 'node:assert/strict'
import {switchgearRequest} from '../web/switchgear-request.js'
import {drawing,cabinetFamily,isDrawer} from '../web/switchgear-drawing.js'

function fields(request){
  const route=switchgearRequest(request)
  assert.ok(route.startsWith('./switchgear.html?'))
  return Object.fromEntries(new URLSearchParams(route.split('?')[1]))
}

test('旧柜列追加一面抽屉柜后，图纸按柜位区分柜体系列',()=>{
  const fixed={tag:'AA01',name:'固定',role:'out',qty:4}
  const drawer={...fixed,tag:'AA02',family:'GCS',name:'抽屉'}
  const row={family:'GGD',voltage:400,cabinets:[fixed,drawer]}
  const p={title:'柜列',code:'LV-01',rows:[row]}
  const a={summary:[{label:'低压侧'}],items:[]},lib={roles:{out:'出线柜'}}
  assert.equal(isDrawer(fixed,cabinetFamily(row,fixed)),false)
  assert.equal(isDrawer(drawer,cabinetFamily(row,drawer)),true)
  for(const mode of ['primary','front']){
    const svg=drawing(mode,p,a,lib,0,1)
    assert.match(svg,/GGD \+ GCS · 400 V/)
    assert.match(svg,/data-pick="0:0".*?GGD.*?data-pick="0:1".*?GCS/s)
  }
  assert.match(drawing('secondary',p,a,lib,0,1),/低压侧 \/ GCS · 400 V/)
})

test('配柜入口区分控制柜、低压抽屉柜和高压分段方案',()=>{
  assert.equal(switchgearRequest('单相 220 V，4 路输入，3 路输出'),null)
  assert.equal(switchgearRequest('24 V 直流配电，400 mA，六路'),null)
  assert.deepEqual(fields('380 V GCS 配电柜，6 面出线柜'),{preset:'low',lowFamily:'GCS',lv:'380',feeders:'6'})
  assert.deepEqual(fields('10 kV KYN28A-12 双进线带母联，出线柜 × 4'),{
    preset:'high',highFamily:'KYN28A-12',hv:'10000',layout:'split',feeders:'4'})
})

test('箱变两侧分别识别，模板链接不传递客户文本',()=>{
  assert.deepEqual(fields('项目文字不外传，箱变 6kV 环网柜 + 400V MNS'),{
    preset:'box',highFamily:'RMU',lowFamily:'MNS',hv:'6000',lv:'400'})
  assert.deepEqual(fields('GGD 单进线，无母联'),{preset:'low',lowFamily:'GGD'})
})
