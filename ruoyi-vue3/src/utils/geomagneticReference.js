// Apply a reference to the existing model schema; never create a second model.
export function withGeomagneticReference(settings, reference) {
  const next=JSON.parse(JSON.stringify(settings||{}))
  const field=Number(reference?.magnetic_field_strength??reference?.total_intensity_nt)
  const dip=Number(reference?.magnetic_dip??reference?.dip_deg)
  const declination=Number(reference?.magnetic_declination??reference?.declination_deg)
  if(![field,dip,declination].every(Number.isFinite)||field<=0||Math.abs(dip)>90||Math.abs(declination)>180)return next
  if(next.uncertainty_model?.type==='iscwsa_rev0')next.uncertainty_model.parameters={...next.uncertainty_model.parameters,b_total_nt:field,dip_deg:dip,declination_deg:declination}
  if(next.uncertainty_model?.type==='iscwsa')next.header={...next.header,b_total:field,dip,declination}
  return next
}
