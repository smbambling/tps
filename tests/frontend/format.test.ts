import { shortVersion } from '@/lib/format'

test('shortVersion drops build metadata but keeps K3s/RKE2 revisions', () => {
  expect(shortVersion('17.0.21.1+2')).toBe('17.0.21.1')
  expect(shortVersion('27.0.1.1+4')).toBe('27.0.1.1')
  expect(shortVersion('v1.35.12+k3s1')).toBe('v1.35.12+k3s1')
  expect(shortVersion('v1.30.4+rke2r2')).toBe('v1.30.4+rke2r2')
  expect(shortVersion('1.30.9')).toBe('1.30.9')
})
