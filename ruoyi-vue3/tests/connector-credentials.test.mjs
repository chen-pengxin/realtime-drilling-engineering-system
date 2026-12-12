import {test} from 'node:test'
import assert from 'node:assert/strict'
import {credentialForSave} from '../src/views/drilling/centers/connectors/connectorCredentials.js'
test('bearer token is composed once, blank preserves, new secret replaces old',()=>{
 assert.equal(credentialForSave({clearCredential:true},'BEARER',' token ').credential,'Bearer token')
 assert.equal(credentialForSave({clearCredential:true},'BEARER','token').clearCredential,false)
 assert.equal(credentialForSave({},'BEARER','').credential,'')
 assert.throws(()=>credentialForSave({credentialRef:'env:SOURCE'},'BEARER','token'))
 assert.throws(()=>credentialForSave({},'BEARER','bad\r\ntoken'))
 assert.equal(credentialForSave({credential:'Basic abc'},'HEADER','ignored').credential,'Basic abc')
})
