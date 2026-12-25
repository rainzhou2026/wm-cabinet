import test from 'node:test'
import assert from 'node:assert/strict'
import {switchgearRequest} from '../web/switchgear-request.js'

function fields(request){
  const route=switchgearRequest(request)
  assert.ok(route.startsWith('./switchgear.html?'))
  return Object.fromEntries(new URLSearchParams(route.split('?')[1]))
}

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
