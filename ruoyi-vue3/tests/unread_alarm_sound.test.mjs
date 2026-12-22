import test from 'node:test'
import assert from 'node:assert/strict'
import {createUnreadAlarmSound} from '../src/utils/unreadAlarmSound.js'
function fixture(){
  const timers=new Map(),played=[],stopped=[],blocked=[];let id=0,allowed=true
  const sound=createUnreadAlarmSound({play:tone=>{played.push(tone);return allowed},stop:()=>stopped.push(true),onBlocked:value=>blocked.push(value),setTimer:fn=>{timers.set(++id,fn);return id},clearTimer:key=>timers.delete(key)})
  return {sound,played,stopped,blocked,timers,allow:value=>{allowed=value},tick(){const [key,fn]=timers.entries().next().value;timers.delete(key);fn()}}
}
test('unread alarms repeat until read and one batch has only one timer',()=>{
  const f=fixture(),rows=[1,2,3].map(notification_id=>({notification_id,sound_requested:true}))
  f.sound.update(rows);assert.equal(f.played.length,1)
  f.sound.update(rows);assert.equal(f.played.length,1)
  f.tick();f.tick();assert.equal(f.played.length,3)
  f.sound.update([]);assert.equal(f.timers.size,0);assert.equal(f.stopped.length,1)
})
test('new unread notifications and a failed acknowledgement can resume sound',()=>{
  const f=fixture(),row={sound_requested:true}
  f.sound.update([row]);f.sound.update([]);f.sound.update([row],'LOW')
  assert.deepEqual(f.played,['TRIPLE','LOW']);assert.equal(f.timers.size,1)
  f.sound.dispose();assert.equal(f.timers.size,0)
  f.sound.update([row]);assert.equal(f.played.length,2)
})
test('blocked audio retries after permission; silent notices do not stop sound preview',()=>{
  const f=fixture(),row={sound_requested:true}
  f.sound.update([{sound_requested:false}]);assert.equal(f.stopped.length,0)
  f.allow(false);assert.equal(f.sound.update([row]),false)
  f.allow(true);assert.equal(f.sound.update([row]),true)
  assert.equal(f.timers.size,1);assert.equal(f.blocked.at(-1),false)
})
