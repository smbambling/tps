import type { BuildRef, CatalogBuild } from '@/api/types'

/**
 * D-86: a build's value in a select, and how an instance's own build or a chart override stores
 * it: the tag, or `tag@sha256:…` for one copy of a tag the image records more than once. The
 * backend resolves it (`builds.Catalog.at_text`); nothing is decided here.
 */
export const buildValue = (b: Pick<BuildRef, 'tag' | 'digest'>): string => (b.digest ? `${b.tag}@${b.digest}` : b.tag)

/** The reference a select's value names (see `buildValue`). */
export function buildFromValue(productId: string, value: string): BuildRef {
  const at = value.indexOf('@')
  return at > 0
    ? { product_id: productId, tag: value.slice(0, at), digest: value.slice(at + 1) }
    : { product_id: productId, tag: value }
}

/** The backend's label: `9.18 @ sha256:aaa1bbb2ccc3…` for a copy, else the tag. */
export const buildLabel = (b: Pick<CatalogBuild, 'tag' | 'label'>): string => b.label || b.tag

/** The catalog build a reference names: a digest picks its copy, no digest the copy listed first. */
export function findBuild(builds: CatalogBuild[], ref: Pick<BuildRef, 'product_id' | 'tag' | 'digest'>) {
  const same = builds.filter((b) => b.product_id === ref.product_id && b.tag === ref.tag)
  const digest = ref.digest?.trim().toLowerCase()
  if (!digest) return same[0]
  return same.find((b) => !b.digest || b.digest === digest)
}

/** A reference as stored: the digest only when the build is one copy of a repeated tag. */
export const refOf = (b: CatalogBuild): BuildRef =>
  b.digest ? { product_id: b.product_id, tag: b.tag, digest: b.digest } : { product_id: b.product_id, tag: b.tag }
