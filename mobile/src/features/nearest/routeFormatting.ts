export function formatDistance(metres: number): string {
  return metres < 1000 ? `${Math.round(metres)} m` : `${(metres / 1000).toFixed(2).replace('.', ',')} km`;
}

export function formatMinutes(seconds: number): string {
  if (seconds === 0) return '0 min';
  if (seconds < 60) return 'moins d’une minute';
  return `${Math.round(seconds / 60)} min`;
}
