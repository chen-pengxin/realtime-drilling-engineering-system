import test from 'node:test'
import assert from 'node:assert/strict'
import {bindTrajectoryTargets,trajectoryTargets,targetPosition,projectTarget,targetCallout} from '../src/utils/trajectoryTargets.js'

const stations=[{md:0,north:4200000,east:19400000,tvd:0},{md:100,north:4200020,east:19400010,tvd:98}]
test('design and measured curves never share target records when overlaid',()=>{
 const design=bindTrajectoryTargets('DESIGN',[{target_name:'A（设计）',north:4200030,east:19400012,tvd:97}])
 const actual=bindTrajectoryTargets('ACTUAL',[{target_no:'靶点A',md:100,survey_version_id:12}])
 assert.deepEqual(trajectoryTargets({kind:'DESIGN',targetPoints:design},actual),design)
 assert.deepEqual(trajectoryTargets({kind:'ACTUAL',targetPoints:actual},design),actual)
 assert.deepEqual(trajectoryTargets({kind:'DESIGN'},actual),[])
 assert.deepEqual(trajectoryTargets({kind:'DESIGN',targetPoints:[]},actual),[])
 assert.deepEqual(trajectoryTargets({kind:'NEIGHBOR',trajectory_kind:'DESIGN',targetPoints:design}),design)
})
test('a design target stays at target-area coordinates without MD and even off the curve',()=>{
 const target={north:4200030,east:19400012,tvd:97}
 assert.deepEqual(targetPosition(target,{kind:'DESIGN',points:stations}),{...target,md:null})
 assert.deepEqual(projectTarget({...target,md:null},{north:4200000,east:19400000},'horizontal'),[12,30])
 assert.deepEqual(projectTarget(target,{north:4200000,east:19400000},'vertical',0),[30,97])
 assert.equal(targetPosition({north:null,east:12,tvd:97},{kind:'DESIGN',points:stations}),null)
})
test('measured hit prefers measured coordinates; missing fields use its own version and MD',()=>{
 const actual={kind:'ACTUAL',points:stations}
 assert.deepEqual(targetPosition({md:50,north:4200015,east:19400007,tvd:49.5},actual),{md:50,north:4200015,east:19400007,tvd:49.5})
 assert.deepEqual(targetPosition({md:50,north:null,east:'',tvd:49.5},actual),{md:50,north:4200010,east:19400005,tvd:49.5})
 assert.equal(targetPosition({md:101},actual),null)
 assert.equal(targetPosition({md:null},actual),null)
 assert.deepEqual(targetPosition({md:50},{kind:'ACTUAL',points:[{...stations[0],north:100},{...stations[1],north:120}]}),{md:50,north:110,east:19400005,tvd:49})
})
test('template callouts use an actual dashed line and a plain target-centre label',()=>{
 const {shape,annotation}=targetCallout([12,30],'A（设计）',1)
 assert.equal(shape.line.dash,'dash')
 assert.equal(shape.xanchor,12);assert.equal(shape.yanchor,30)
 assert.equal(annotation.showarrow,false)
 assert.equal(annotation.text,'A（设计） 靶心')
 assert.equal(annotation.borderwidth,undefined)
})

test('callout layout accepts an explicit offset without changing the target anchor',()=>{
 const {shape,annotation}=targetCallout([12,30],'A',0,{dx:120,dy:-48})
 assert.equal(shape.xanchor,12);assert.equal(shape.yanchor,30)
 assert.equal(shape.x1,120);assert.equal(shape.y1,-48)
 assert.equal(annotation.xshift,125);assert.equal(annotation.yshift,-48)
})
