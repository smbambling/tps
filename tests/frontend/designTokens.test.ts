// D-30 (docs/DESIGN.md §2): components use theme tokens only. Hex values live in
// src/index.css; Tailwind palette colours (red-600, amber-700...) and banned patterns
// (gradients, glass, pills) never appear in components.
const SOURCES = import.meta.glob<string>(['/src/**/*.{ts,tsx,css}', '!/src/index.css'], {
  query: '?raw',
  import: 'default',
  eager: true,
})

const PALETTE =
  /\b(?:bg|text|border|ring|fill|stroke|outline|from|to|via)-(?:red|amber|emerald|zinc|sky|blue|green|slate|gray|yellow|orange|rose|indigo|violet|purple|pink|teal|cyan|lime|stone)-\d{2,3}\b/
const HEX = /#[0-9a-fA-F]{6}\b|#[0-9a-fA-F]{3}\b(?![0-9a-fA-F])/
const BANNED = /\b(?:bg-gradient-to-|bg-linear-to-|backdrop-blur|rounded-full|rounded-(?:2xl|3xl|4xl))\b/

test('components use design tokens, not hard-coded colours or banned patterns', () => {
  const offenders: string[] = []
  expect(Object.keys(SOURCES).length).toBeGreaterThan(50)
  for (const [rel, text] of Object.entries(SOURCES)) {
    text
      .split('\n')
      .forEach((line, i) => {
        if (/^\s*(\/\/|\*)/.test(line)) return
        if (PALETTE.test(line) || HEX.test(line) || BANNED.test(line)) offenders.push(`${rel}:${i + 1}: ${line.trim()}`)
      })
  }
  expect(offenders).toEqual([])
})
