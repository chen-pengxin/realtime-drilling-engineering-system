import test from 'node:test'
import assert from 'node:assert/strict'
import {trainingDatasetCsv,trainingCell} from '../src/views/drilling/basic/survey/trainingDatasetExport.js'

test('download preserves null cells, zero and full numeric precision',()=>{
 const csv=trainingDatasetCsv([{md:1.23456789,wob:null,rpm:0,rock:'泥岩,"砂岩"'}],[{key:'md',label:'测深(m)'},{key:'wob',label:'钻压'},{key:'rpm',label:'转速'},{key:'rock',label:'岩性'}])
 assert.equal(csv,'\ufeff"测深(m)","钻压","转速","岩性"\r\n"1.23456789","","0","泥岩,""砂岩"""\r\n')
 assert.equal(trainingCell({drilling_mode:null},'drilling_mode'),'')
 assert.equal(trainingCell({drilling_mode:'SLIDING'},'drilling_mode'),'滑动钻进')
})
test('download contains all supplied rows across page boundaries and escapes formula strings',()=>{
 const rows=Array.from({length:43},(_,md)=>({md,comment:md===42?'=1+1':'正常'}))
 const csv=trainingDatasetCsv(rows,[{key:'md',label:'测深'},{key:'comment',label:'备注'}])
 assert.equal(csv.split('\r\n').length,45)
 assert.ok(csv.endsWith('"42","\'=1+1"\r\n'))
})
