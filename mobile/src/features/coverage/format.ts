/** 12.5 -> "12,5 %" */
export function formatPercent(value: number): string {
  return `${value.toFixed(1).replace('.', ',')} %`;
}

/** 9.3 -> "+9,3 points" */
export function formatGain(points: number): string {
  return `+${points.toFixed(1).replace('.', ',')} point${points >= 2 ? 's' : ''}`;
}
