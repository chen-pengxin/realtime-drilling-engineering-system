import test from 'node:test'
import assert from 'node:assert/strict'
import {displayRate,canonicalRate,doglegUnit,canonicalTrajectoryRates} from '../src/utils/engineeringUnits.js'
import {standardRows,trajectoryColumns} from '../src/utils/appendixTables.js'

test('changing the display base is reversible during editing',()=>{
 for(const base of [25,30,100]){
  const units={doglegIntervalM:base}
  assert.equal(canonicalRate(displayRate(1.2,units),units),1.2)
  assert.equal(doglegUnit(units),`°/${base}m`)
 }
 const row={md:25,dogleg:1};assert.equal(canonicalTrajectoryRates(row,{doglegIntervalM:25}).dogleg,1.2);assert.equal(row.dogleg,1)
})
test('trajectory headers and displayed values use the same configured unit',()=>{
 const units={doglegIntervalM:25},rows=standardRows([{md:0,north:0,east:0,inclination:0,azimuth:0},{md:25,north:0,east:0,inclination:1,azimuth:0,curvature:Math.PI/180/25}],{},false,{units})
 assert.ok(Math.abs(rows[1].dogleg-1)<1e-12)
 assert.match(trajectoryColumns(false,units).find(c=>c.key==='dogleg').label,/25m/)
})
