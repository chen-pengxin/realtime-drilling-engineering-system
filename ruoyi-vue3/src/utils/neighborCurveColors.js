// A distinct deterministic colour for each curve in the neighbour network.
export function neighborCurveColor(index){return `hsl(${(index*137.508+210)%360}, 65%, 42%)`}
