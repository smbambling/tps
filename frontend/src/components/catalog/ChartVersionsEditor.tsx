import { ExternalLinkIcon, PlusIcon, SearchIcon, Trash2Icon } from 'lucide-react'
import { useId, useState } from 'react'
import { Link } from 'react-router'

import { ApiError } from '@/api/client'
import { chartVersionImages, useImageBuilds, useProducts } from '@/api/queries'
import type {
  BuildRef,
  ChartVersion,
  ChartVersionImage,
  ChartVersionImages,
  SoftwareProduct,
  SoftwareProductDraft,
  SuggestedChartImage,
} from '@/api/types'
import { ProvenanceBadge } from '@/components/inventory/HelmDiscoveryDialog'
import { CellTip } from '@/components/page/CellTip'
import { Button } from '@/components/ui/button'
import { Checkbox } from '@/components/ui/checkbox'
import { Input } from '@/components/ui/input'
import { NativeSelect, NativeSelectOptGroup, NativeSelectOption } from '@/components/ui/native-select'
import { buildFromValue, buildLabel, buildValue, findBuild, refOf } from '@/lib/buildRefs'
import { catalogEditHref } from '@/lib/routes'

import { BLANK_VERSION, NEW_OPTION } from './builds'
import { useNewBuild } from './useNewBuild'

/**
 * D-76 (M62): a Helm chart product's Versions tab, one bordered group per version. Each
 * version names the image builds it deploys by default (catalog builds only, D-75), shared by
 * every service running it. The preview checks the rules (a known build, a name once, a
 * version once); this only edits the draft.
 */
export function ChartVersionsEditor({
  chart,
  onChange,
}: {
  chart: SoftwareProductDraft
  onChange: (versions: ChartVersion[]) => void
}) {
  const versions = chart.chart_versions ?? []
  const custom = chart.image_source === 'custom'
  const set = (idx: number, next: ChartVersion | null) =>
    onChange(next ? versions.map((v, i) => (i === idx ? next : v)) : versions.filter((_, i) => i !== idx))
  return (
    <section aria-label="Versions" className="max-w-4xl space-y-3">
      <div className="space-y-1">
        <h2 className="text-sm font-semibold">Versions</h2>
        <p className="text-xs text-text-muted">
          {custom
            ? 'Each version your team releases, such as 1.0.4, and the image builds it deploys. The newest version here is the one services are compared with.'
            : 'Each version in use and the image builds it deploys by default. Read the chart to fill them in; services pick a version and may run their own builds.'}
        </p>
      </div>
      {versions.length === 0 && (
        <p className="text-sm text-text-muted">No version yet. Add the version a service runs.</p>
      )}
      {versions.map((v, idx) => (
        <ChartVersionGroup
          key={idx}
          chart={chart}
          version={v}
          onChange={(next) => set(idx, next)}
          onRemove={() => set(idx, null)}
        />
      ))}
      <Button size="sm" variant="outline" onClick={() => onChange([...versions, { ...BLANK_VERSION }])}>
        <PlusIcon /> Add version
      </Button>
    </section>
  )
}

/** One version's fields: Version, Release date, its images; also New chart version…'s editor. */
export function ChartVersionGroup({
  chart,
  version,
  onChange,
  onRemove,
}: {
  chart: SoftwareProductDraft
  version: ChartVersion
  onChange: (next: ChartVersion) => void
  /** Leave out for New chart version… (nothing to remove). */
  onRemove?: () => void
}) {
  const uid = `cv${useId().replace(/:/g, '')}`
  const products = useProducts()
  const newBuild = useNewBuild()
  const custom = chart.image_source === 'custom'
  const images = (products.data ?? []).filter((p) => p.package_type === 'image')
  const shown = `${chart.display_name || 'chart'}${version.version ? ` ${version.version}` : ''}`
  const patch = (p: Partial<ChartVersion>) => onChange({ ...version, ...p })
  const setImage = (n: number, next: ChartVersionImage | null) =>
    patch({
      images: next ? version.images.map((x, i) => (i === n ? next : x)) : version.images.filter((_, i) => i !== n),
    })
  const addImage = () => {
    const first = images.find((p) => (p.builds?.length ?? 0) > 0)
    const tag = first?.builds?.[0]?.tag
    if (!first || !tag) return
    patch({ images: [...version.images, { name: '', build: { product_id: first.product_id, tag }, subchart: null }] })
  }
  /** Ticked suggestions replace the image of that name, or are added. */
  const addSuggested = (picked: ChartVersionImage[]) => {
    const next = [...version.images]
    for (const p of picked) {
      const at = next.findIndex((x) => x.name === p.name)
      if (at >= 0) next[at] = { ...next[at], build: p.build, subchart: p.subchart ?? next[at].subchart }
      else next.push(p)
    }
    patch({ images: next })
  }
  const anyBuild = images.some((p) => (p.builds?.length ?? 0) > 0)

  return (
    <div role="group" aria-label={`Version ${shown}`} className="space-y-3 rounded-lg border bg-surface p-4">
      <div className="flex flex-wrap items-end gap-3">
        <div className="flex flex-col gap-1">
          <label htmlFor={`${uid}-version`} className="text-xs font-medium">
            Version
          </label>
          <Input
            id={`${uid}-version`}
            className="h-8 w-40 font-mono text-xs"
            placeholder={custom ? '1.0.4' : '96.10.0'}
            value={version.version}
            onChange={(e) => patch({ version: e.target.value })}
          />
        </div>
        <div className="flex flex-col gap-1">
          <label htmlFor={`${uid}-date`} className="text-xs font-medium">
            Release date
          </label>
          <Input
            id={`${uid}-date`}
            type="date"
            className="h-8 w-40 font-mono text-xs"
            value={version.release_date ?? ''}
            onChange={(e) => patch({ release_date: e.target.value || null })}
          />
        </div>
        {onRemove && (
          <Button
            size="icon-sm"
            variant="ghost"
            className="ml-auto"
            aria-label={`Remove version ${shown}`}
            title="Remove this version"
            onClick={onRemove}
          >
            <Trash2Icon />
          </Button>
        )}
      </div>
      {custom && (
        <p className="text-xs text-text-muted">The release date orders versions that have no version number.</p>
      )}

      <div className="space-y-2">
        <h3 className="text-xs font-semibold">Images</h3>
        {version.images.length === 0 ? (
          <p className="text-sm text-text-muted">No image yet, such as the nginx build the chart deploys.</p>
        ) : (
          <table aria-label={`Images of ${shown}`} className="w-full table-fixed text-sm">
            <thead className="text-left text-xs text-text-muted">
              <tr>
                <th className="w-[24%] py-1 font-medium">Name</th>
                <th className="w-[30%] py-1 font-medium">Image</th>
                <th className="w-[22%] py-1 font-medium">Build</th>
                <th className="py-1 font-medium">From</th>
                <th className="w-10 py-1">
                  <span className="sr-only">Remove</span>
                </th>
              </tr>
            </thead>
            <tbody>
              {version.images.map((img, n) => (
                <ImageRow
                  key={n}
                  image={img}
                  images={images}
                  onChange={(next) => setImage(n, next)}
                  onNewBuild={(productId, tag) =>
                    newBuild.open(productId, (b) => setImage(n, { ...img, build: b }), tag)
                  }
                />
              ))}
            </tbody>
          </table>
        )}
        <Button size="sm" variant="outline" onClick={addImage} disabled={!anyBuild}>
          <PlusIcon /> Add image
        </Button>
        {products.isSuccess && !anyBuild && (
          <p className="text-xs text-text-muted">
            No image build in the catalog yet. Add the image on a Container image product's Builds tab first.
          </p>
        )}
      </div>

      {!custom && (
        <SuggestedFromChart
          chart={chart}
          version={version}
          images={images}
          onAdd={addSuggested}
          onNewBuild={(s) =>
            s.product_id &&
            newBuild.open(
              s.product_id,
              (b) => addSuggested([{ name: s.name, build: b, subchart: s.subchart }]),
              s.tag ?? undefined,
            )
          }
        />
      )}
      {newBuild.dialog}
    </div>
  )
}

function ImageRow({
  image,
  images,
  onChange,
  onNewBuild,
}: {
  image: ChartVersionImage
  images: SoftwareProduct[]
  onChange: (next: ChartVersionImage | null) => void
  onNewBuild: (productId: string, tag?: string) => void
}) {
  const product = images.find((p) => p.product_id === image.build.product_id)
  // D-86: every build of the image, a copy of a repeated tag by its digest.
  const mine = (useImageBuilds().data ?? []).filter((b) => b.product_id === image.build.product_id)
  const picked = findBuild(mine, image.build)
  const label = image.name || 'this image'
  const withBuilds = images.filter((p) => (p.builds?.length ?? 0) > 0)
  const noBuilds = images.filter((p) => (p.builds?.length ?? 0) === 0)
  const build = (ref: BuildRef) => onChange({ ...image, build: ref })
  return (
    <tr className="border-t">
      <td className="py-1.5 pr-2">
        <Input
          aria-label={`Name of image ${label}`}
          className="h-8 w-full font-mono text-xs"
          placeholder="nginx"
          value={image.name}
          onChange={(e) => onChange({ ...image, name: e.target.value })}
        />
      </td>
      <td className="py-1.5 pr-2">
        <NativeSelect
          size="sm"
          className="w-full"
          aria-label={`Image of ${label}`}
          value={image.build.product_id}
          onChange={(e) => {
            const pid = e.target.value
            const first = images.find((p) => p.product_id === pid)?.builds?.[0]?.tag
            // D-76: an image with no build yet opens New build… instead of being picked.
            if (!first) onNewBuild(pid)
            else build({ product_id: pid, tag: first })
          }}
        >
          {!product && (
            <NativeSelectOption value={image.build.product_id}>
              {image.build.product_id} (not in the catalog)
            </NativeSelectOption>
          )}
          {withBuilds.map((p) => (
            <NativeSelectOption key={p.product_id} value={p.product_id}>
              {p.display_name}
            </NativeSelectOption>
          ))}
          {noBuilds.length > 0 && (
            <NativeSelectOptGroup label="No builds yet">
              {noBuilds.map((p) => (
                <NativeSelectOption key={p.product_id} value={p.product_id}>
                  {p.display_name} (no builds yet)
                </NativeSelectOption>
              ))}
            </NativeSelectOptGroup>
          )}
        </NativeSelect>
      </td>
      <td className="py-1.5 pr-2">
        <NativeSelect
          size="sm"
          className="w-full font-mono text-xs"
          aria-label={`Build of ${label}`}
          value={picked ? buildValue(refOf(picked)) : buildValue(image.build)}
          onChange={(e) =>
            e.target.value === NEW_OPTION
              ? onNewBuild(image.build.product_id)
              : build(buildFromValue(image.build.product_id, e.target.value))
          }
        >
          {!picked && (
            <NativeSelectOption value={buildValue(image.build)}>{image.build.tag} (not in the catalog)</NativeSelectOption>
          )}
          {mine.map((b) => (
            <NativeSelectOption key={buildValue(refOf(b))} value={buildValue(refOf(b))}>
              {buildLabel(b)}
            </NativeSelectOption>
          ))}
          {product && <NativeSelectOption value={NEW_OPTION}>New build…</NativeSelectOption>}
        </NativeSelect>
      </td>
      <td className="truncate py-1.5 pr-2 text-xs text-text-muted">
        {image.subchart ? <CellTip text={`From subchart ${image.subchart}`}>from subchart {image.subchart}</CellTip> : null}
      </td>
      <td className="py-1.5">
        <Button
          size="icon-sm"
          variant="ghost"
          aria-label={`Remove image ${label}`}
          title="Remove this image"
          onClick={() => onChange(null)}
        >
          <Trash2Icon />
        </Button>
      </td>
    </tr>
  )
}

const day = (iso: string) => iso.slice(0, 10)

/**
 * D-76 (M62): an external chart version's images from Discover's read of the chart archive
 * and Artifact Hub's declared images, matched by the backend to catalog builds. Each ready row
 * has its own checkbox and provenance badge; images with no such build are listed apart with
 * New build…, those with no catalog image with a link to add it.
 */
function SuggestedFromChart({
  chart,
  version,
  images,
  onAdd,
  onNewBuild,
}: {
  chart: SoftwareProductDraft
  version: ChartVersion
  images: SoftwareProduct[]
  onAdd: (picked: ChartVersionImage[]) => void
  onNewBuild: (s: SuggestedChartImage) => void
}) {
  const [found, setFound] = useState<ChartVersionImages | null>(null)
  const [ticked, setTicked] = useState<Record<string, boolean>>({})
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const want = version.version.trim()
  const name = (pid: string | null) => images.find((p) => p.product_id === pid)?.display_name ?? pid ?? ''

  const read = async (again = false) => {
    setBusy(true)
    setError(null)
    try {
      const r = await chartVersionImages({ product: chart, version: want, read_again: again })
      setFound(r)
      setTicked(Object.fromEntries(r.suggestions.map((s) => [s.suggestion_id, s.selected])))
    } catch (e) {
      setError(e instanceof ApiError ? e.message : String(e))
    } finally {
      setBusy(false)
    }
  }
  // Shown for the version it was read for only.
  const result = found && found.version === want ? found : null
  const rows = result?.suggestions.filter((s) => s.status === 'ready' || s.status === 'recorded') ?? []
  const noBuild = result?.suggestions.filter((s) => s.status === 'build-not-in-catalog') ?? []
  const others = result?.suggestions.filter((s) => ['no-image', 'ambiguous', 'no-tag'].includes(s.status)) ?? []
  const picked = rows.filter((s) => s.status === 'ready' && ticked[s.suggestion_id] && s.product_id && s.tag)

  return (
    <div
      role="group"
      aria-label={`Suggested from the chart ${want}`}
      className="space-y-2 rounded-lg border bg-surface-muted p-3"
    >
      <div className="flex flex-wrap items-center gap-3">
        <h4 className="text-xs font-semibold">Suggested from the chart</h4>
        <Button size="sm" variant="outline" disabled={!want || busy} onClick={() => void read()}>
          <SearchIcon /> {busy ? 'Reading…' : result ? 'Read again' : 'Read the chart'}
        </Button>
        {!want && <span className="text-xs text-text-muted">Type the version first.</span>}
      </div>
      {!result && !error && want && (
        <p className="text-xs text-text-muted">
          Reads the exact chart archive's default values and Artifact Hub's declared images for {want}. Templates are
          never rendered and no cluster is contacted.
        </p>
      )}
      {error && (
        <p role="alert" className="text-xs text-error">
          {error}
        </p>
      )}
      {result && (
        <>
          <p className="text-xs text-text-muted">
            {result.read
              ? `Read from ${result.read.source}${result.read.kept ? ` (kept copy from ${day(result.read.read_at)})` : ''}.`
              : result.read_note}
            {result.read && result.read_note ? ` ${result.read_note}` : ''}
            {result.artifacthub_note ? ` ${result.artifacthub_note}` : ''}
            {result.artifacthub_url && (
              <>
                {' '}
                <a href={result.artifacthub_url} target="_blank" rel="noreferrer" className="text-primary hover:underline">
                  Artifact Hub page
                </a>
              </>
            )}
          </p>
          {result.suggestions.length === 0 && (
            <p className="text-xs text-text-muted">Nothing names an image for {want}.</p>
          )}
          {rows.length > 0 && (
            <table aria-label={`Suggested images for ${want}`} className="w-full table-fixed text-sm">
              <thead className="text-left text-xs text-text-muted">
                <tr>
                  <th className="w-8 py-1">
                    <span className="sr-only">Add</span>
                  </th>
                  <th className="w-[26%] py-1 font-medium">Name</th>
                  <th className="w-[26%] py-1 font-medium">Image</th>
                  <th className="w-[20%] py-1 font-medium">Build</th>
                  <th className="py-1 font-medium">From</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((s) => {
                  const recorded = s.status === 'recorded'
                  return (
                    <tr key={s.suggestion_id} className={recorded ? 'border-t text-text-muted' : 'border-t'}>
                      <td className="py-1">
                        {!recorded && (
                          <Checkbox
                            aria-label={`Add ${s.name} ${s.tag}`}
                            checked={!!ticked[s.suggestion_id]}
                            onCheckedChange={(c) => setTicked((t) => ({ ...t, [s.suggestion_id]: c === true }))}
                          />
                        )}
                      </td>
                      <td className="truncate py-1 pr-2 font-mono text-xs">
                        <CellTip text={[s.path ?? s.repository, s.note].filter(Boolean).join('. ')}>
                          {s.name}
                          {s.subchart && <span className="text-text-muted"> from subchart {s.subchart}</span>}
                        </CellTip>
                      </td>
                      <td className="truncate py-1 pr-2 text-xs">
                        <CellTip text={s.repository}>{name(s.product_id)}</CellTip>
                      </td>
                      <td className="truncate py-1 pr-2 font-mono text-xs tabular-nums">
                        {s.tag}
                        {recorded && <span className="ml-1 font-sans">already recorded</span>}
                      </td>
                      <td className="py-1">
                        <span className="inline-flex items-center gap-1">
                          <ProvenanceBadge provenance={s.provenance} />
                          {s.source === 'artifacthub' && (
                            <span className="rounded border px-1 text-[11px] text-text-muted">Artifact Hub</span>
                          )}
                        </span>
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          )}
          {rows.some((s) => s.status === 'ready') && (
            <Button
              size="sm"
              disabled={picked.length === 0}
              onClick={() => {
                onAdd(
                  picked.map((s) => ({
                    name: s.name,
                    build: { product_id: s.product_id as string, tag: s.tag as string },
                    subchart: s.subchart,
                  })),
                )
                setTicked((t) => Object.fromEntries(Object.keys(t).map((k) => [k, false])))
              }}
            >
              Add ticked
            </Button>
          )}
          {noBuild.length > 0 && (
            <div role="group" aria-label="Images with no such build in the catalog" className="space-y-1">
              <h5 className="text-xs font-medium">No such build in the catalog yet</h5>
              <ul className="space-y-1 text-sm">
                {noBuild.map((s) => (
                  <li key={s.suggestion_id} className="flex flex-wrap items-center gap-2">
                    <span className="font-mono text-xs">{s.name}</span>
                    <span className="text-xs text-text-muted">
                      {s.tag} is not a build of {name(s.product_id)}
                    </span>
                    <Button size="sm" variant="outline" onClick={() => onNewBuild(s)}>
                      New build…
                    </Button>
                  </li>
                ))}
              </ul>
            </div>
          )}
          {others.length > 0 && (
            <div role="group" aria-label="Images not matched to the catalog" className="space-y-1">
              <h5 className="text-xs font-medium">Not matched to a catalog image</h5>
              <ul className="space-y-1 text-sm">
                {others.map((s) => (
                  <li key={s.suggestion_id} className="flex flex-wrap items-center gap-2">
                    <span className="font-mono text-xs">{s.tag ? `${s.repository}:${s.tag}` : s.repository}</span>
                    {s.status === 'no-image' ? (
                      <Link
                        to={`/catalog/new?type=image&image=${encodeURIComponent(s.repository)}`}
                        target="_blank"
                        className="inline-flex items-center gap-1 text-xs text-primary hover:underline"
                      >
                        Add its image in the Catalog <ExternalLinkIcon className="size-3.5" aria-hidden />
                      </Link>
                    ) : (
                      <span className="text-xs text-text-muted">
                        {s.status === 'no-tag' ? 'The chart names no tag; type the build.' : s.note}
                      </span>
                    )}
                    {s.status === 'no-tag' && s.product_id && (
                      <Link
                        to={catalogEditHref(s.product_id, 'builds')}
                        target="_blank"
                        className="inline-flex items-center gap-1 text-xs text-primary hover:underline"
                      >
                        Builds of {name(s.product_id)} <ExternalLinkIcon className="size-3.5" aria-hidden />
                      </Link>
                    )}
                  </li>
                ))}
              </ul>
            </div>
          )}
        </>
      )}
    </div>
  )
}
