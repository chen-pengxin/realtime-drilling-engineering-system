import test from 'node:test'
import assert from 'node:assert/strict'
import {needsStoredCollisionProfile} from '../src/utils/collisionProfile.js'

const methods = ['closest', 'horizontal_plane', 'normal_plane']
const atDepth = md => methods.map(distance_method => ({md, distance_method}))
const blocks = [{key: 'stored-profile'}]

test('loads the full stored scan when only the three bit samples are inline', () => {
  assert.equal(needsStoredCollisionProfile({profile_blocks: blocks, profile_count: 9, profile: atDepth(3456.991118)}), true)
})

test('loads a summary or inherited profile, even without a row count on an older result', () => {
  assert.equal(needsStoredCollisionProfile({profile_blocks: blocks, profile_count: 9}), true)
  assert.equal(needsStoredCollisionProfile({profile_history_parent_result_id: 7, profile: atDepth(25)}), true)
})

test('keeps already expanded historical profiles and inline planning reviews', () => {
  const profile = [...atDepth(0), ...atDepth(3456.991118)]
  assert.equal(needsStoredCollisionProfile({profile_blocks: blocks, profile_count: profile.length, profile}), false)
  assert.equal(needsStoredCollisionProfile({profile: atDepth(25)}), false)
})
