// Display terminology; field keys and source document headings stay unchanged.
export function engineeringLabel(value){
  return String(value??'').replace(/垂深\s*TVD/g,'垂深').replace(/北坐标\s*N\/S/g,'北坐标').replace(/东坐标\s*E\/W/g,'东坐标')
    .replace(/\bTVD\b/g,'垂深').replace(/\bMD\b/g,'测深').replace(/\bINC\b/g,'井斜角').replace(/\bAZI\b/g,'方位角')
    .replace(/井深/g,'测深').replace(/垂直测深/g,'垂深').replace(/标准测深/g,'测深')
    .replace(/井斜(?!角|率|变化|限制)/g,'井斜角').replace(/方位(?=[（(]|字段)/g,'方位角')
}
