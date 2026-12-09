<template>
  <section class="source-pdf-reader" v-loading="loading" aria-label="原文档阅读器">
    <div v-if="pages" class="reader-toolbar">
      <el-button size="small" :disabled="page<=1" @click="goToPage(page-1)">上一页</el-button>
      <el-input v-model="jumpPage" type="number" :min="1" :max="pages" aria-label="文档页码" size="small" @focus="editingPage=true" @blur="editingPage=false" @keyup.enter="goToPage(jumpPage)" />
      <span>/ {{ pages }}</span>
      <el-button size="small" @click="goToPage(jumpPage)">跳转</el-button>
      <el-button size="small" :disabled="page>=pages" @click="goToPage(page+1)">下一页</el-button>
      <el-button size="small" :disabled="zoom<=.5" @click="zoom=Math.max(.5,zoom-.25)">缩小</el-button>
      <el-button size="small" :disabled="zoom>=3" @click="zoom=Math.min(3,zoom+.25)">放大</el-button>
    </div>
    <div ref="surface" class="reader-surface" @scroll.passive="queueVisiblePage">
      <div v-for="number in pages" :key="number" class="reader-page" :data-page="number" :ref="element => setPageElement(element, number)">
        <canvas :ref="element => setCanvas(element, number)" :aria-label="`原文档第 ${number} 页`" />
      </div>
    </div>
    <el-alert v-if="error" :title="error" type="error" :closable="false" />
  </section>
</template>
<script setup>
import {nextTick,onBeforeUnmount,onMounted,ref,watch} from 'vue'
import * as pdfjs from 'pdfjs-dist'
import pdfWorker from 'pdfjs-dist/build/pdf.worker.min.mjs?url'
pdfjs.GlobalWorkerOptions.workerSrc=pdfWorker
const props=defineProps({url:String})
const pages=ref(0),page=ref(1),jumpPage=ref(1),editingPage=ref(false),zoom=ref(1),loading=ref(false),error=ref(''),surface=ref()
const pageElements=[],canvasElements=[]
let document,loadTask,renderTasks=new Map(),resizeObserver,scrollFrame=0,revision=0,disposed=false
function setPageElement(element,number){if(element)pageElements[number]=element}
function setCanvas(element,number){if(element)canvasElements[number]=element}
function goToPage(value){
 const target=Math.min(pages.value,Math.max(1,Math.trunc(Number(value))||1));page.value=target;jumpPage.value=target
 nextTick(()=>{
  const element=pageElements[target],container=surface.value
  if(element&&container){
   const top=container.scrollTop+element.getBoundingClientRect().top-container.getBoundingClientRect().top-container.clientTop-12
   container.scrollTo({top:Math.max(0,top),behavior:'instant'});queueVisiblePage()
  }
 })
}
function queueVisiblePage(){
 if(scrollFrame)return
 scrollFrame=requestAnimationFrame(()=>{
  scrollFrame=0
  const container=surface.value;if(!container)return
  const top=container.getBoundingClientRect().top+container.clientTop,bottom=top+container.clientHeight
  let current=page.value,largestOverlap=0
  for(let number=1;number<=pages.value;number++){
   const bounds=pageElements[number]?.getBoundingClientRect();if(!bounds)continue
   const overlap=Math.max(0,Math.min(bottom,bounds.bottom)-Math.max(top,bounds.top))
   if(overlap>largestOverlap){largestOverlap=overlap;current=number}
  }
  page.value=current
  if(!editingPage.value)jumpPage.value=current
 })
}
async function render(){
 if(!document||!surface.value||!pages.value)return
 const token=++revision;loading.value=true
 for(const task of renderTasks.values())task.cancel();renderTasks.clear()
 try{
  await nextTick()
  const ratio=Math.min(window.devicePixelRatio||1,2),width=Math.max(200,surface.value.clientWidth-48)
  for(let number=1;number<=pages.value;number++){
   if(disposed||token!==revision) return
   const node=canvasElements[number];if(!node)continue
   const pdfPage=await document.getPage(number),base=pdfPage.getViewport({scale:1}),scale=width/base.width*zoom.value,viewport=pdfPage.getViewport({scale})
   node.width=Math.ceil(viewport.width*ratio);node.height=Math.ceil(viewport.height*ratio);node.style.width=`${viewport.width}px`;node.style.height=`${viewport.height}px`
   const task=pdfPage.render({canvasContext:node.getContext('2d'),viewport,transform:ratio===1?null:[ratio,0,0,ratio,0,0]});renderTasks.set(number,task)
   await task.promise
  }
  if(token===revision)error.value=''
 }catch(e){if(e.name!=='RenderingCancelledException'&&!disposed)error.value='文档页面读取失败，请下载原件查看'}
 finally{if(token===revision){loading.value=false;queueVisiblePage()}}
}
async function load(){
 revision++;loadTask?.destroy();document?.destroy();document=null;pages.value=0;page.value=1;jumpPage.value=1;pageElements.length=0;canvasElements.length=0;error.value=''
 if(!props.url)return
 loading.value=true
 try{
  loadTask=pdfjs.getDocument({url:props.url,useSystemFonts:true})
  loadTask.onPassword=()=>{error.value='文档已加密，请下载原件查看';loadTask.destroy()}
  const result=await loadTask.promise;if(disposed){result.destroy();return}document=result;pages.value=result.numPages;await nextTick();await render()
 }catch(e){if(!disposed){error.value=error.value||'原文档读取失败，请下载原件查看';loading.value=false}}
}
watch(()=>props.url,load)
watch(zoom,render)
onMounted(()=>{
 load();resizeObserver=new ResizeObserver(()=>render());resizeObserver.observe(surface.value)
})
onBeforeUnmount(()=>{disposed=true;revision++;resizeObserver?.disconnect();if(scrollFrame)cancelAnimationFrame(scrollFrame);for(const task of renderTasks.values())task.cancel();loadTask?.destroy();document?.destroy()})
</script>
<style scoped>
.source-pdf-reader{width:100%;min-width:0;background:#e5e7eb}.reader-toolbar{display:flex;align-items:center;justify-content:center;gap:8px;flex-wrap:wrap;padding:8px;background:var(--el-bg-color);border-bottom:1px solid var(--el-border-color-light);position:sticky;top:0;z-index:1}.reader-toolbar .el-button{margin:0}.reader-toolbar .el-input{width:64px}.reader-surface{height:min(66vh,700px);min-height:350px;overflow:auto;padding:12px;box-sizing:border-box}.reader-page{display:flex;justify-content:center;padding:0 0 16px}.reader-surface canvas{display:block;max-width:100%;background:white;box-shadow:0 1px 6px #0003}
</style>
