/**
 * Anonymous reporter id, sent with every report so the server can count DIFFERENT people for the
 * "closed" quorum. It is random, contains no personal data, and is created once per app launch
 * (a real product would keep it per installation, or per account).
 */
const ALPHABET = 'abcdefghijklmnopqrstuvwxyz0123456789';
let reporterId: string | null = null;

export function createReporterId(random: () => number = Math.random): string {
  let id = 'app-';
  for (let i = 0; i < 20; i++) id += ALPHABET[Math.floor(random() * ALPHABET.length) % ALPHABET.length];
  return id; // 24 characters, matches ^[A-Za-z0-9_-]{8,64}$ on the server
}

export function getReporterId(): string {
  if (reporterId === null) reporterId = createReporterId();
  return reporterId;
}
