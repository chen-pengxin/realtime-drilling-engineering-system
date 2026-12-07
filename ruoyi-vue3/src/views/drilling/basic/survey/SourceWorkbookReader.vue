<template>
  <section class="workbook-reader" aria-label="原始电子表格阅读器" v-loading="loading">
    <div class="formula-bar"><span>{{ selectedAddress }}</span><b>fx</b><input :value="selected?.formula || selected?.value || ''" readonly aria-label="原始单元格内容" /></div>
    <div ref="viewport" class="workbook-viewport" @scroll.passive="scroll">
      <div class="workbook-canvas" :style="{width:`${x.at(-1)+48}px`,height:`${y.at(-1)+28}px`}">
        <div v-for="cell in visibleCells" :key="`${cell.row}:${cell.column}`" class="workbook-cell" :class="{selected:selected?.row===cell.row&&selected?.column===cell.column}" :style="cellStyle(cell)" @click="selected=cell" :title="cell.formula || cell.text">{{cell.text}}</div>
        <img v-for="(pic,index) in model.images||[]" :key="`image:${index}`" :src="pic.data" :style="{position:'absolute',left:`${(x[pic.column]||0)+48+(pic.offset_x||0)}px`,top:`${(y[pic.row]||0)+28+(pic.offset_y||0)}px`,width:`${pic.width}px`,height:`${pic.height}px`,pointerEvents:'none'}" />
        <div v-for="c in columnIndices" :key="`col:${c}`" class="sheet-heading col-heading" :style="{left:`${x[c]+48}px`,top:`${scrollTop}px`,width:`${x[c+1]-x[c]}px`}">{{columnName(c)}}</div>
        <div v-for="r in rowIndices" :key="`row:${r}`" class="sheet-heading row-heading" :style="{left:`${scrollLeft}px`,top:`${y[r]+28}px`,height:`${y[r+1]-y[r]}px`}">{{r+1}}</div>
        <div class="sheet-heading corner" :style="{left:`${scrollLeft}px`,top:`${scrollTop}px`}"></div>
      </div>
    </div>
    <div class="sheet-tabs"><button v-for="sheet in model.sheets||[]" :key="sheet.name" :class="{active:sheet.name===model.sheet}" @click="changeSheet(sheet.name)">{{sheet.name}}</button><span>{{model.row_count||0}} 行 × {{model.column_count||0}} 列</span></div>
    <el-alert v-if="error" :title="error" type="error" :closable="false" />
  </section>
</template>
<script setup>
import {ref,computed,onMounted,onBeforeUnmount} from 'vue'
import request from '@/utils/request'
const props=defineProps({wellGroupId:Number,sourceId:Number})
const model=ref({}),selected=ref(),viewport=ref(),loading=ref(false),error=ref(''),scrollTop=ref(0),scrollLeft=ref(0)
let serial=0,timer,loaded={r:0,c:0},pending=false
function positions(count,widths,base){const result=[0];for(let i=0;i<count;i++)result.push(result.at(-1)+(widths?.[i]??base));return result}
const x=computed(()=>positions(model.value.column_count||1,model.value.column_widths,88)),y=computed(()=>positions(model.value.row_count||1,model.value.row_heights,24))
function indexAt(values,target){let a=0,b=values.length-1;while(a<b){const m=Math.floor((a+b+1)/2);if(values[m]<=target)a=m;else b=m-1}return Math.min(a,values.length-2)}
const firstRow=computed(()=>Math.max(0,indexAt(y.value,scrollTop.value)-3)),firstCol=computed(()=>Math.max(0,indexAt(x.value,scrollLeft.value)-2))
const rowIndices=computed(()=>Array.from({length:Math.max(0,Math.min(model.value.row_count||0,firstRow.value+80)-firstRow.value)},(_,i)=>firstRow.value+i))
const columnIndices=computed(()=>Array.from({length:Math.max(0,Math.min(model.value.column_count||0,firstCol.value+50)-firstCol.value)},(_,i)=>firstCol.value+i))
const mergeMap=computed(()=>new Map((model.value.merges||[]).map(m=>[`${m.row}:${m.column}`,m])))
const visibleCells=computed(()=>{const cells=new Map((model.value.cells||[]).map(c=>[`${c.row}:${c.column}`,c]));for(const r of rowIndices.value)for(const c of columnIndices.value){const key=`${r}:${c}`;if(!cells.has(key))cells.set(key,{row:r,column:c,text:'',style:{}})}return [...cells.values()].filter(cell=>!(model.value.merges||[]).some(m=>(cell.row!==m.row||cell.column!==m.column)&&cell.row>=m.row&&cell.row<m.row+m.rowspan&&cell.column>=m.column&&cell.column<m.column+m.colspan))})
function columnName(index){let name='';for(index++;index;index=Math.floor((index-1)/26))name=String.fromCharCode(65+(index-1)%26)+name;return name}
const selectedAddress=computed(()=>selected.value?`${columnName(selected.value.column)}${selected.value.row+1}`:'A1')
function cellStyle(cell){const m=mergeMap.value.get(`${cell.row}:${cell.column}`),r=cell.row,c=cell.column;return {...cell.style,left:`${x.value[c]+48}px`,top:`${y.value[r]+28}px`,width:`${(x.value[c+(m?.colspan||1)]??x.value.at(-1))-x.value[c]}px`,height:`${(y.value[r+(m?.rowspan||1)]??y.value.at(-1))-y.value[r]}px`}}
async function load(sheet='',r=0,c=0){const token=++serial;pending=true;loading.value=!model.value.sheet;error.value='';try{const result=await request({url:`/api/drilling/well-groups/${props.wellGroupId}/registry/sources/${props.sourceId}/workbook-preview`,params:{sheet,rowStart:r,columnStart:c},timeout:120000});if(token!==serial)return;model.value=result;loaded={r,c}}catch(e){if(token===serial)error.value=e.message||'电子表格读取失败'}finally{if(token===serial){loading.value=false;pending=false}}}
function changeSheet(sheet){if(sheet===model.value.sheet)return;model.value={};selected.value=null;viewport.value.scrollTop=0;viewport.value.scrollLeft=0;scrollTop.value=0;scrollLeft.value=0;load(sheet)}
function scroll(){scrollTop.value=viewport.value.scrollTop;scrollLeft.value=viewport.value.scrollLeft;clearTimeout(timer);timer=setTimeout(()=>{const r=firstRow.value,c=firstCol.value;if(!pending&&(r<loaded.r||r+80>loaded.r+150||c<loaded.c||c+50>loaded.c+60))load(model.value.sheet,r,c)},80)}
onMounted(()=>load());onBeforeUnmount(()=>{serial++;clearTimeout(timer)})
</script>
<style scoped>
.workbook-reader{width:100%;height:min(72vh,800px);display:flex;flex-direction:column;min-width:0;background:white;color:#222}.formula-bar{display:flex;align-items:center;height:32px;border:1px solid #ccd3d8;flex-shrink:0}.formula-bar span{min-width:80px;text-align:center;border-right:1px solid #ccc}.formula-bar b{padding:0 12px;color:#68706b;font-style:italic}.formula-bar input{width:100%;border:0;outline:0;background:transparent;color:inherit}.workbook-viewport{position:relative;overflow:auto;flex:1;min-height:250px}.workbook-canvas{position:relative;background:#fff}.workbook-cell{position:absolute;box-sizing:border-box;border:1px solid #e0e3e7;margin:0;padding:2px 4px;overflow:hidden;font:13px Arial;line-height:1.2;cursor:cell;background:#fff}.workbook-cell.selected{outline:2px solid #16824b;outline-offset:-2px;z-index:2}.sheet-heading{position:absolute;box-sizing:border-box;background:#f2f4f3;border:1px solid #d5d9d7;display:flex;align-items:center;justify-content:center;color:#535d57;font:12px Arial;z-index:4}.col-heading{height:28px}.row-heading{width:48px}.corner{width:48px;height:28px;z-index:5}.sheet-tabs{display:flex;align-items:center;gap:2px;border-top:1px solid #ccd3d8;background:#f5f7f6;min-height:34px;overflow:auto;flex-shrink:0}.sheet-tabs button{white-space:nowrap;padding:7px 14px;border:0;background:transparent;color:#33473b;cursor:pointer}.sheet-tabs .active{background:#fff;border-bottom:3px solid #16824b;color:#10703e;font-weight:600}.sheet-tabs span{margin-left:auto;white-space:nowrap;padding:0 12px;font-size:12px;color:#65736a}
</style>
