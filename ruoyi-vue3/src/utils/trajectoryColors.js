// Fixed engineering legend colors.  They are semantic colors, so changing the
// selected well never changes what a line means.
export const trajectoryColors = Object.freeze({
  ACTUAL: '#0057B8',
  DESIGN: '#7E22CE',
  PREDICTED: '#16a34a',
  NEIGHBOR: '#6B7280',
  PLANNED: '#000000'
})

export const riskColors = Object.freeze({
  RED: '#dc2626',
  ORANGE: '#ea580c',
  YELLOW: '#ca8a04',
  BLUE: '#2563eb'
})

export const riskLabels = Object.freeze({
  RED: '危险',
  ORANGE: '警告',
  YELLOW: '关注',
  BLUE: '安全'
})
