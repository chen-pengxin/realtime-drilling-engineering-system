export function credentialForSave(form, mode, token) {
  const payload={...form}
  if(mode==='BEARER') {
    const value=token.trim()
    if(/[\r\n]/.test(value)) throw new Error('访问令牌不能包含换行')
    if(value && form.credentialRef?.trim()) throw new Error('访问令牌与环境变量引用只能填写一项')
    payload.credential=value ? 'Bearer '+value : ''
  }
  if(payload.credential || payload.credentialRef?.trim()) payload.clearCredential=false
  return payload
}
