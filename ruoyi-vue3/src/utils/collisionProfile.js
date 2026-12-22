// Block-backed scans can include only the current bit or forecast samples inline.
// Compare against the stored row count (including every distance method).
export function needsStoredCollisionProfile(pair) {
  if (!Array.isArray(pair?.profile_blocks) && pair?.profile_history_parent_result_id == null) return false
  const count = pair.profile_count == null ? NaN : Number(pair.profile_count)
  return !Array.isArray(pair.profile) || !Number.isSafeInteger(count) || count !== pair.profile.length
}
