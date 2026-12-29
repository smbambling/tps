import { ExternalLinkIcon } from 'lucide-react'
import { useId } from 'react'
import { Link } from 'react-router'

import { useImageBuilds } from '@/api/queries'
import type { BuildRef, CatalogBuild, ServiceInstance } from '@/api/types'
import { TOOLTIPS } from '@/components/report/tooltips'
import { NativeSelect, NativeSelectOption } from '@/components/ui/native-select'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { catalogEditHref } from '@/lib/routes'

/**
 * D-73: the container image a software set runs, picked from the catalog's builds (nothing is
 * typed here): the image, the set's default build and, per instance, its own build when it runs
 * another one. The build's contents are the backend's (`GET /images/builds`), shown read-only.
 */
export function SetImageBuild({
  image,
  instances,
  onImage,
  onInstanceBuild,
}: {
  image: BuildRef | null
  instances: { instance: ServiceInstance; idx: number }[]
  onImage: (next: BuildRef | null) => void
  onInstanceBuild: (idx: number, tag: string | null) => void
}) {
  const uid = `sib${useId().replace(/:/g, '')}`
  const all = useImageBuilds()
  const builds = all.data ?? []
  const images = [...new Map(builds.map((b) => [b.product_id, b])).values()]
  const mine = image ? builds.filter((b) => b.product_id === image.product_id) : []
  const chosen = image ? mine.find((b) => b.tag === image.tag) : undefined
  const imageKnown = !image || images.some((b) => b.product_id === image.product_id)
  const buildKnown = !image || !!chosen

  return (
    <section aria-label="Container image build" className="space-y-3">
      <div className="space-y-1">
        <h4 className="text-sm font-semibold">Container image</h4>
        <p className="max-w-3xl text-xs text-text-muted">{TOOLTIPS.serviceBuild.text}</p>
      </div>
      <div className="flex flex-wrap items-end gap-3">
        <div className="flex flex-col gap-1">
          <label htmlFor={`${uid}-image`} className="text-xs font-medium">
            Image
          </label>
          <NativeSelect
            id={`${uid}-image`}
            size="sm"
            className="min-w-40"
            value={image?.product_id ?? ''}
            disabled={all.isLoading}
            onChange={(e) => {
              const pid = e.target.value
              if (!pid) return onImage(null)
              const first = builds.find((b) => b.product_id === pid)
              onImage(first ? { product_id: pid, tag: first.tag } : null)
            }}
          >
            <NativeSelectOption value="">None</NativeSelectOption>
            {images.map((b) => (
              <NativeSelectOption key={b.product_id} value={b.product_id}>
                {b.image_name} ({b.source === 'custom' ? 'custom' : 'external'})
              </NativeSelectOption>
            ))}
            {!imageKnown && image && <NativeSelectOption value={image.product_id}>{image.product_id} (not in the catalog)</NativeSelectOption>}
          </NativeSelect>
        </div>
        {image && (
          <div className="flex flex-col gap-1">
            <label htmlFor={`${uid}-build`} className="text-xs font-medium">
              Default build
            </label>
            <NativeSelect
              id={`${uid}-build`}
              size="sm"
              className="min-w-32 font-mono"
              value={image.tag}
              onChange={(e) => onImage({ product_id: image.product_id, tag: e.target.value })}
            >
              {mine.map((b) => (
                <NativeSelectOption key={b.tag} value={b.tag}>
                  {b.tag}
                </NativeSelectOption>
              ))}
              {!buildKnown && <NativeSelectOption value={image.tag}>{image.tag} (not in the catalog)</NativeSelectOption>}
            </NativeSelect>
          </div>
        )}
        {image && (
          <Link
            to={catalogEditHref(image.product_id, 'builds')}
            target="_blank"
            className="inline-flex h-8 items-center gap-1 text-sm text-primary hover:underline"
          >
            Builds in the Catalog <ExternalLinkIcon className="size-3.5" aria-hidden />
          </Link>
        )}
      </div>
      {!all.isLoading && builds.length === 0 && (
        <p className="text-xs text-text-muted">
          No image builds in the catalog yet. Add them on an image's Builds tab in the Catalog.
        </p>
      )}

      {image && instances.length > 0 && (
        <div className="flex flex-wrap items-end gap-3">
          {instances.map(({ instance, idx }) => {
            const name = instance.display_name || instance.instance_id
            const own = instance.build_tag ?? ''
            return (
              <div key={idx} className="flex flex-col gap-1">
                <label htmlFor={`${uid}-i${idx}`} className="text-xs font-medium">
                  Build ({name})
                </label>
                <NativeSelect
                  id={`${uid}-i${idx}`}
                  size="sm"
                  className="min-w-40 font-mono"
                  value={own}
                  onChange={(e) => onInstanceBuild(idx, e.target.value || null)}
                >
                  <NativeSelectOption value="">Default ({image.tag})</NativeSelectOption>
                  {mine
                    .filter((b) => b.tag !== image.tag)
                    .map((b) => (
                      <NativeSelectOption key={b.tag} value={b.tag}>
                        {b.tag}
                      </NativeSelectOption>
                    ))}
                  {own && own !== image.tag && !mine.some((b) => b.tag === own) && (
                    <NativeSelectOption value={own}>{own} (not in the catalog)</NativeSelectOption>
                  )}
                </NativeSelect>
              </div>
            )
          })}
        </div>
      )}

      {chosen && <BuildContents build={chosen} />}
    </section>
  )
}

/** The default build's contents, from the base or added, as the backend lists them. */
function BuildContents({ build }: { build: CatalogBuild }) {
  return (
    <div className="space-y-2 rounded-lg border bg-surface-muted p-3">
      <p className="text-xs font-medium">
        Inside <span className="font-mono">{build.reference}</span>
      </p>
      {build.chain_problem && <p className="text-xs text-warning">{build.chain_problem}</p>}
      {build.contents.length === 0 ? (
        <p className="text-xs text-text-muted">Nothing recorded inside this build yet.</p>
      ) : (
        <Table aria-label={`Inside ${build.reference}`}>
          <TableHeader>
            <TableRow>
              <TableHead>Product</TableHead>
              <TableHead>Version</TableHead>
              <TableHead>From</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {build.contents.map((c, n) => (
              <TableRow key={n}>
                <TableCell>
                  {c.product_name}
                  {c.distro && <span className="ml-1 text-xs text-text-muted">distro</span>}
                </TableCell>
                <TableCell className="font-mono text-xs tabular-nums">{c.version ?? 'No version'}</TableCell>
                <TableCell className="text-xs text-text-muted">
                  {c.origin === 'added' ? 'Added' : <span className="font-mono">{c.from_build}</span>}
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      )}
    </div>
  )
}
