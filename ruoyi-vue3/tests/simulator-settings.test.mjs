import {test} from 'node:test'
import assert from 'node:assert/strict'
import {applySenderSettings,credentialForSave} from '../src/views/drilling/centers/connectors/simulatorSettings.js'
test('sender settings preserve selected engineering scope and discard cross-protocol credential',()=>{
 const form={id:59,name:'F51：增斜',wellId:546,type:'SQL_SERVER',credentialConfigured:true,config:{wellboreId:740,pollSeconds:2}}
 const result=applySenderSettings(form,{name:'F51：增斜',type:'WITS_TCP',endpoint:'tcp://127.0.0.1:18861',config:{wellboreId:999,wireFormat:'WITS0',northReference:'TRUE_NORTH'}})
 assert.equal(result.id,59);assert.equal(result.wellId,546);assert.equal(result.config.wellboreId,740)
 assert.equal(result.config.pollSeconds,2);assert.equal(result.config.northReference,'TRUE_NORTH');assert.equal(result.clearCredential,true)
 assert.equal(form.type,'SQL_SERVER')
})
test('bearer token is composed once, blank preserves, new secret replaces old',()=>{
 assert.equal(credentialForSave({clearCredential:true},'BEARER',' token ').credential,'Bearer token')
 assert.equal(credentialForSave({clearCredential:true},'BEARER','token').clearCredential,false)
 assert.equal(credentialForSave({},'BEARER','').credential,'')
 assert.throws(()=>credentialForSave({credentialRef:'env:SOURCE'},'BEARER','token'))
 assert.throws(()=>credentialForSave({},'BEARER','bad\r\ntoken'))
 assert.equal(credentialForSave({credential:'Basic abc'},'HEADER','ignored').credential,'Basic abc')
})
