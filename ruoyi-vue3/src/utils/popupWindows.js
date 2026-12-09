const MESSAGE_BOX_METHODS = ['alert', 'confirm', 'prompt']
const DRAWER_SELECTOR = '.el-drawer'
const DRAWER_HEADER_SELECTOR = '.el-drawer__header'
const INTERACTIVE_SELECTOR = 'button, a, input, textarea, select, [contenteditable="true"], .el-button'
const DRAWER_STYLE_PROPERTIES = ['position', 'left', 'top', 'right', 'bottom', 'transform', 'transition', 'width', 'height']

export function enableDraggableMessageBoxes(messageBox) {
  for (const method of MESSAGE_BOX_METHODS) {
    const original = messageBox?.[method]
    if (typeof original !== 'function' || original.__draggable) continue

    const draggableMethod = function (...args) {
      if (args[1] && typeof args[1] === 'object') {
        args[1] = { ...args[1], draggable: true }
      } else {
        args[2] = { ...(args[2] || {}), draggable: true }
      }
      return original.apply(this, args)
    }
    draggableMethod.__draggable = true
    messageBox[method] = draggableMethod
  }
}

export function installDrawerDragging() {
  if (typeof document === 'undefined' || !document.body || document.body.dataset.drawerDraggingInstalled) return
  document.body.dataset.drawerDraggingInstalled = 'true'

  const originalStyles = new WeakMap()
  let drag = null

  const rememberStyles = drawer => {
    if (originalStyles.has(drawer)) return
    originalStyles.set(drawer, Object.fromEntries(DRAWER_STYLE_PROPERTIES.map(property => [property, drawer.style[property]])))
  }

  const restoreStyles = drawer => {
    const styles = originalStyles.get(drawer)
    if (!styles) return
    drawer.classList.remove('is-popup-dragging')
    for (const [property, value] of Object.entries(styles)) drawer.style[property] = value
    originalStyles.delete(drawer)
  }

  const onPointerDown = event => {
    if (event.button !== 0 || event.target.closest(INTERACTIVE_SELECTOR)) return

    const header = event.target.closest(DRAWER_HEADER_SELECTOR)
    const drawer = header?.closest(DRAWER_SELECTOR) || event.target.closest(DRAWER_SELECTOR)
    if (!drawer?.classList.contains('open')) return

    const rect = drawer.getBoundingClientRect()
    if (!header && (drawer.querySelector(DRAWER_HEADER_SELECTOR) || event.clientY > rect.top + 14)) return

    drag = {
      drawer,
      rect,
      startX: event.clientX,
      startY: event.clientY,
      moved: false
    }
    window.addEventListener('pointermove', onPointerMove)
    window.addEventListener('pointerup', onPointerUp, { once: true })
    window.addEventListener('pointercancel', onPointerUp, { once: true })
  }

  const onPointerMove = event => {
    if (!drag) return
    const { drawer, rect, startX, startY } = drag
    const deltaX = event.clientX - startX
    const deltaY = event.clientY - startY
    if (!drag.moved && Math.abs(deltaX) + Math.abs(deltaY) < 3) return

    if (!drag.moved) {
      drag.moved = true
      rememberStyles(drawer)
      drawer.classList.add('is-popup-dragging')
      Object.assign(drawer.style, {
        position: 'fixed',
        width: `${rect.width}px`,
        height: `${rect.height}px`,
        right: 'auto',
        bottom: 'auto',
        transform: 'none',
        transition: 'none'
      })
      event.preventDefault()
    }

    const handleHeight = drawer.querySelector(DRAWER_HEADER_SELECTOR)?.getBoundingClientRect().height || 36
    const maxLeft = Math.max(0, window.innerWidth - rect.width)
    const maxTop = Math.max(0, window.innerHeight - Math.min(rect.height, handleHeight))
    const left = Math.min(maxLeft, Math.max(0, rect.left + deltaX))
    const top = Math.min(maxTop, Math.max(0, rect.top + deltaY))
    drawer.style.left = `${left}px`
    drawer.style.top = `${top}px`
  }

  const onPointerUp = () => {
    drag = null
    window.removeEventListener('pointermove', onPointerMove)
    window.removeEventListener('pointercancel', onPointerUp)
  }

  const observer = new MutationObserver(records => {
    for (const record of records) {
      const drawer = record.target
      if (drawer.matches?.(DRAWER_SELECTOR) && !drawer.classList.contains('open')) restoreStyles(drawer)
    }
  })

  observer.observe(document.body, { subtree: true, attributes: true, attributeFilter: ['class'] })
  document.addEventListener('pointerdown', onPointerDown, true)
}
