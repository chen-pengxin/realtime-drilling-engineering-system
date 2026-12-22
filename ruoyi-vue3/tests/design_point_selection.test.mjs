import test from 'node:test'
import assert from 'node:assert/strict'
import {designPointAt,nearestDesignPoint} from '../src/utils/designPointSelection.js'
const points=[100,200,300].map(md=>({md,north:md+.123456789,east:2.987654321,tvd:md/2,inclination:60.123456789,azimuth:330.987654321}))
test('manual design target retains full stored coordinates and pose',()=>{
  const target=designPointAt(points,'200')
  assert.deepEqual(target,points[1])
  target.north=0
  assert.notEqual(points[1].north,0)
})
test('MD location resolves a genuine design station and rejects missing values',()=>{
  assert.deepEqual(nearestDesignPoint(points,199.9),points[1])
  assert.equal(designPointAt(points,199.9),null)
  assert.equal(nearestDesignPoint(points,null),null)
  assert.equal(designPointAt([{...points[0],north:null}],100),null)
  assert.equal(nearestDesignPoint([],100),null)
})
