import test from 'node:test'
import assert from 'node:assert/strict'
import {surveyImportReference,confirmedSurveyReference} from '../src/utils/surveyImportReference.js'

test('reviewed coordinates and CRS survive parser zero and blank defaults', () => {
  const reference = surveyImportReference({}, {origin_north:0, origin_east:0, crs:''},
    {origin_north:2226000, origin_east:7218000, crs:'EPSG:32650', depth_datum:'WELLHEAD'},
    {md:0, north:2226000, east:7218000})
  assert.equal(reference.origin_north,2226000)
  assert.equal(reference.origin_east,7218000)
  assert.equal(reference.crs,'EPSG:32650')
  assert.equal(reference.depth_datum,'WELLHEAD')
})
test('absolute initial coordinates use the project default datum without inventing a projection CRS', () => {
  const reference=surveyImportReference({}, {origin_north:0,origin_east:0}, {},
    {md:0,north:2460000,east:9000000})
  assert.equal(reference.origin_north,2460000)
  assert.equal(reference.origin_east,9000000)
  assert.equal(reference.crs,undefined)
  assert.equal(reference.coordinate_system,'BEIJING54')
  assert.equal(reference.coordinate_frame_assumption,'PROJECT_DEFAULT_BEIJING54_SHARED')
})
test('explicit CRS or datum is preserved instead of being relabeled as the project default', () => {
  const projected=surveyImportReference({}, {crs:'EPSG:4547'}, {}, {md:0})
  assert.equal(projected.crs,'EPSG:4547')
  assert.equal(projected.coordinate_system,undefined)
  const datum=surveyImportReference({}, {coordinate_system:'XIAN80'}, {}, {md:0})
  assert.equal(datum.coordinate_system,'XIAN80')
  assert.equal(datum.coordinate_frame_assumption,undefined)
})
test('relative coordinates, positive-MD starts and reviewed zero origins remain intact', () => {
  for(const [source,review,first] of [
    [{coordinates_are_offsets:true},{},{md:0,north:10,east:20}],
    [{},{},{md:30,north:10,east:20}],
    [{},{origin_north:0,origin_east:0},{md:0,north:10,east:20}],
    [{},{},{md:0,offset_north:10,offset_east:20}]
  ]){
    const r=surveyImportReference({},source,review,first)
    assert.equal(r.origin_north,0)
    assert.equal(r.origin_east,0)
  }
})
test('source local frame and wellhead units are retained', () => {
  const r=surveyImportReference({}, {length_unit:'ft',wellhead_north:304.8,
    wellhead_east:609.6,coordinate_system:'LOCAL_ENU',local_frame_id:'模拟平面坐标',local_frame_explicit:true},
    {crs:'',origin_north:null}, {md:0})
  assert.equal(r.origin_north,1000)
  assert.equal(r.origin_east,2000)
  assert.equal(r.local_frame_explicit,true)
  assert.equal(r.local_frame_id,'模拟平面坐标')
})

test('history versions restore the confirmed direction of the selected extraction only',()=>{
  const confirmation={associations:[
    {selected_extraction_id:10,reference:{north_reference:'TRUE_NORTH',meridian_convergence:0.61}},
    {selected_extraction_id:11,reference:{north_reference:'GRID_NORTH'}}]}
  const source={survey_source:'DRILLING_LOG'}
  assert.equal(surveyImportReference({},source).north_reference,undefined)
  const daily=surveyImportReference({},source,confirmedSurveyReference(confirmation,11))
  assert.equal(daily.north_reference,'GRID_NORTH')
  assert.equal(daily.meridian_convergence,undefined)
  const record=surveyImportReference({},{survey_source:'SURVEY_RECORD'},confirmedSurveyReference(confirmation,10))
  assert.equal(record.meridian_convergence,0.61)
  assert.equal(record.north_reference,'TRUE_NORTH')
})
