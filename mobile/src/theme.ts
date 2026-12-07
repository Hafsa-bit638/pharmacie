/** Shared presentation tokens. System fonts; no locale, mode or application state. */
export const colors = {
  background: '#f4f7f6',
  surface: '#ffffff',
  text: '#173b35',
  secondaryText: '#4c625e',
  primary: '#176b58',
  primaryPressed: '#115243',
  primarySoft: '#e9f3ee',
  border: '#d7e2de',
  error: '#9c2f26',
  errorSurface: '#fff2f0',
  disabledBackground: '#e2e9e6',
  disabledText: '#52655e',
  mapBackground: '#edf2f0',
  mapRealPosition: '#2563eb',
  mapDemoPosition: '#b45309',
} as const;

export const spacing = { xs: 4, sm: 8, md: 12, lg: 16, xl: 20, xxl: 24, section: 32 } as const;
export const radii = { control: 12, card: 16 } as const;

export const typography = {
  eyebrow: { fontSize: 12, lineHeight: 18, fontWeight: '700', letterSpacing: 1 },
  display: { fontSize: 32, lineHeight: 40, fontWeight: '700' },
  pharmacyName: { fontSize: 26, lineHeight: 34, fontWeight: '700' },
  distance: { fontSize: 36, lineHeight: 44, fontWeight: '700' },
  heading: { fontSize: 24, lineHeight: 32, fontWeight: '700' },
  section: { fontSize: 20, lineHeight: 28, fontWeight: '700' },
  body: { fontSize: 17, lineHeight: 26, fontWeight: '400' },
  action: { fontSize: 17, lineHeight: 26, fontWeight: '600' },
  small: { fontSize: 15, lineHeight: 23, fontWeight: '400' },
  label: { fontSize: 15, lineHeight: 23, fontWeight: '600' },
  caption: { fontSize: 14, lineHeight: 22, fontWeight: '400' },
} as const;
