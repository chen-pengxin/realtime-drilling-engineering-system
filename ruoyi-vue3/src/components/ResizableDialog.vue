<template>
  <el-dialog
    ref="dialogRef"
    v-bind="$attrs"
    :model-value="modelValue"
    :title="undefined"
    class="resizable-dialog-host"
    :width="width"
    :fullscreen="fullscreen"
    draggable
    @update:model-value="emit('update:modelValue', $event)"
    @open="emit('open')"
    @opened="onOpened"
    @close="emit('close')"
    @closed="emit('closed')"
  >
    <template #header>
      <div ref="headerRef" class="resizable-dialog-header">
        <span class="resizable-dialog-title">{{ title }}</span>
        <span class="resizable-dialog-actions">
          <el-button text circle size="small" :title="fullscreen ? '恢复窗口' : '全屏显示'" :aria-label="fullscreen ? '恢复窗口' : '全屏显示'" @click.stop="toggleFullscreen"><el-icon><FullScreen v-if="!fullscreen" /><RefreshLeft v-else /></el-icon></el-button>
        </span>
      </div>
    </template>
    <slot />
    <template #footer><slot name="footer" /><el-button v-if="!slots.footer" @click="closeDialog">取消</el-button></template>
  </el-dialog>
</template>

<script setup>
import { nextTick, ref, useSlots, watch } from 'vue'

defineOptions({ inheritAttrs: false })
const props = defineProps({
  modelValue: { type: Boolean, default: false },
  title: { type: String, default: '' },
  width: { type: [String, Number], default: 'min(620px, calc(100vw - 32px))' }
})
const emit = defineEmits(['update:modelValue', 'close', 'open', 'opened', 'closed'])
const slots = useSlots()
const fullscreen = ref(false)
const dialogRef = ref(null)
const headerRef = ref(null)
let dialogEl = null
let savedStyle = null
let resizeState = null

function closeDialog() { emit('update:modelValue', false) }
async function toggleFullscreen() {
  // ElDialog is teleported; its component $el may be a comment node.
  // Resolve the actual dialog from our rendered header instead.
  dialogEl = headerRef.value?.closest('.el-dialog') || null
  if (!fullscreen.value && dialogEl) {
    savedStyle = {
      position: dialogEl.style.position,
      left: dialogEl.style.left,
      top: dialogEl.style.top,
      width: dialogEl.style.width,
      height: dialogEl.style.height,
      margin: dialogEl.style.margin,
      transform: dialogEl.style.transform
    }
  }
  fullscreen.value = !fullscreen.value
  await nextTick()
  if (fullscreen.value && dialogEl) {
    for (const key of ['position', 'left', 'top', 'width', 'height', 'margin', 'transform']) dialogEl.style[key] = ''
  }
  if (!fullscreen.value && dialogEl && savedStyle) {
    Object.assign(dialogEl.style, savedStyle)
    savedStyle = null
  }
}
function edgeAt(event, rect) {
  const edge = 10
  const left = event.clientX - rect.left <= edge
  const right = rect.right - event.clientX <= edge
  const top = event.clientY - rect.top <= edge
  const bottom = rect.bottom - event.clientY <= edge
  return `${top ? 'n' : ''}${bottom ? 's' : ''}${left ? 'w' : ''}${right ? 'e' : ''}`
}
function onPointerDown(event) {
  if (fullscreen.value || !dialogEl || event.button !== 0) return
  const rect = dialogEl.getBoundingClientRect()
  const edges = edgeAt(event, rect)
  if (!edges) return
  event.preventDefault()
  event.stopPropagation()
  resizeState = { edges, rect, x: event.clientX, y: event.clientY }
  window.addEventListener('pointermove', onPointerMove)
  window.addEventListener('pointerup', onPointerUp, { once: true })
}
function onPointerMove(event) {
  if (!resizeState || !dialogEl) return
  const { edges, rect, x, y } = resizeState
  const minWidth = 360
  const minHeight = 220
  let left = rect.left
  let top = rect.top
  let widthValue = rect.width
  let heightValue = rect.height
  if (edges.includes('e')) widthValue = Math.max(minWidth, rect.width + event.clientX - x)
  if (edges.includes('s')) heightValue = Math.max(minHeight, rect.height + event.clientY - y)
  if (edges.includes('w')) { left = Math.min(rect.right - minWidth, rect.left + event.clientX - x); widthValue = rect.right - left }
  if (edges.includes('n')) { top = Math.min(rect.bottom - minHeight, rect.top + event.clientY - y); heightValue = rect.bottom - top }
  widthValue = Math.min(widthValue, window.innerWidth - 16)
  heightValue = Math.min(heightValue, window.innerHeight - 16)
  Object.assign(dialogEl.style, { position: 'fixed', left: `${Math.max(8, left)}px`, top: `${Math.max(8, top)}px`, width: `${widthValue}px`, height: `${heightValue}px`, margin: '0', transform: 'none' })
}
function onPointerUp() {
  resizeState = null
  window.removeEventListener('pointermove', onPointerMove)
}
function onOpened() {
  emit('opened')
  nextTick(() => {
    dialogEl = headerRef.value?.closest('.el-dialog') || null
    dialogEl?.addEventListener('pointerdown', onPointerDown, true)
  })
}
watch(() => props.modelValue, value => {
  if (!value) {
    fullscreen.value = false
    resizeState = null
    window.removeEventListener('pointermove', onPointerMove)
    dialogEl?.removeEventListener('pointerdown', onPointerDown, true)
    dialogEl = null
    savedStyle = null
  }
})
</script>

<style>
.resizable-dialog-header{display:flex;align-items:center;justify-content:space-between;gap:12px;width:100%}
.resizable-dialog-title{font-size:16px;font-weight:600;color:var(--el-text-color-primary);overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.resizable-dialog-actions{display:flex;align-items:center;gap:2px;flex:none}
.resizable-dialog-actions :deep(.el-button){font-size:18px;line-height:1;min-width:28px;height:28px;padding:0}
.resizable-dialog-host.el-dialog{overflow:auto;min-width:360px;min-height:220px;max-width:calc(100vw - 16px);max-height:calc(100vh - 16px)}
.resizable-dialog-host.el-dialog.is-fullscreen{width:100vw!important;height:100vh!important;max-width:none;max-height:none}
</style>
