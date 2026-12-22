/** One repeating tone for the unread inbox; notification count never layers audio. */
export function createUnreadAlarmSound({play, stop = () => {}, onBlocked = () => {}, intervalMs = 1400, setTimer = setTimeout, clearTimer = clearTimeout}) {
  let timer = null, rows = [], tone = 'TRIPLE', disposed = false, blocked = false, active = false
  function cancel() {
    if (timer !== null) clearTimer(timer)
    timer = null
    if (active) stop()
    active = false
  }
  function tick() {
    timer = null
    if (disposed || !rows.length) return
    blocked = play(tone) === false
    active ||= !blocked
    onBlocked(blocked)
    timer = setTimer(tick, intervalMs)
  }
  return {
    update(unread = [], nextTone = 'TRIPLE') {
      if (disposed) return false
      rows = unread.filter(row => row.sound_requested && row.alarm_code !== 'DEVIATION_REPLANNING')
      tone = nextTone
      if (!rows.length) { cancel(); blocked = false; onBlocked(false); return true }
      if (timer === null || blocked) { if (timer !== null) clearTimer(timer); tick() }
      return !blocked
    },
    dispose() { disposed = true; rows = []; cancel() }
  }
}
