import { displayVersion, shortVersion } from '@/lib/format'

test('shortVersion drops build metadata but keeps K3s/RKE2 revisions', () => {
  expect(shortVersion('17.0.21.1+2')).toBe('17.0.21.1')
  expect(shortVersion('27.0.1.1+4')).toBe('27.0.1.1')
  expect(shortVersion('v1.35.12+k3s1')).toBe('1.35.12+k3s1')
  expect(shortVersion('v1.30.4+rke2r2')).toBe('1.30.4+rke2r2')
  expect(shortVersion('1.30.9')).toBe('1.30.9')
})

test('displayVersion drops only a leading v (D-37)', () => {
  expect(displayVersion('v4.5.6')).toBe('4.5.6')
  expect(displayVersion('V2.0')).toBe('2.0')
  expect(displayVersion('17.0.21.1+2')).toBe('17.0.21.1+2')
  expect(displayVersion('vault-1.2')).toBe('vault-1.2')
})
