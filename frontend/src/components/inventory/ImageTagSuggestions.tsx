import { CheckIcon } from 'lucide-react'
import { useEffect, useState } from 'react'

import { readFromImage, useImageContents } from '@/api/queries'
import type {
  ConfigProposal,
  ContentProposal,
  DistroProposal,
  ImageContentsProposal,
  ImageRead,
  SoftwareInstallation,
} from '@/api/types'
import { CellTip } from '@/components/page/CellTip'
import { TOOLTIPS } from '@/components/report/tooltips'
import { Button } from '@/components/ui/button'
import { cn } from '@/lib/utils'

import { ProvenanceBadge } from './HelmDiscoveryDialog'
import { freeId, newInstallation } from './installation'

const key = (p: ContentProposal) => `${p.name}:${p.version}`

/**
 * D-70: under a base image's "Inside", the contents its tag names (`postgres:15.20-trixie` →
 * PostgreSQL 15.20, Debian 13), read by the backend for known official images only. Nothing is
 * added until the user ticks a suggestion and adds it; added rows carry the provenance "Image
 * tag", and ticking a version that differs from the recorded one replaces it.
 */
export function ImageTagSuggestions({
  imageProductId,
  repository = null,
  tag,
  inside,
  takenIds,
  onChange,
  versionVariables,
  digest = null,
  onPin,
  onDigest,
  otherDigests = [],
  missingDistro = false,
}: {
  imageProductId: string
  /** The draft's typed repository; the saved product's is used when absent. */
  repository?: string | null
  tag: string
  inside: SoftwareInstallation[]
  takenIds: string[]
  onChange: (rows: SoftwareInstallation[]) => void
  /** D-84: the draft's build-step variable per content (the saved product's when absent). */
  versionVariables?: Record<string, string>
  /** D-84: set the build's tag to the more precise one the backend suggests. */
  onPin?: (tag: string) => void
  /** D-85: the draft build's recorded digest (a distro read from another digest is a note). */
  digest?: string | null
  /** D-86: offers Read from image (an external build); records the digest read. */
  onDigest?: (digest: string) => void
  /** D-86: the digests other copies of this tag record; a read one of them holds is not taken. */
  otherDigests?: string[]
  /** D-85: the build has contents and none marked as the distro (the pin hint shows unless a
   * reading offers the distro). */
  missingDistro?: boolean
}) {
  const [debounced, setDebounced] = useState(tag)
  useEffect(() => {
    const t = setTimeout(() => setDebounced(tag), 400)
    return () => clearTimeout(t)
  }, [tag])
  const body = {
    product_id: imageProductId,
    repository,
    tag: debounced,
    contents: inside.map((c) => ({
      installation_id: c.installation_id,
      product_id: c.product_id,
      recorded_version: c.recorded_version,
      is_os_layer: c.is_os_layer,
    })),
    ...(versionVariables ? { version_variables: versionVariables } : {}),
    ...(digest ? { digest } : {}),
  }
  const query = useImageContents(body)
  const [ticked, setTicked] = useState<string[]>([])
  // D-86: Read from image's result, kept for the tag it read (nothing is stored).
  const [readNow, setReadNow] = useState<{ tag: string; data: ImageContentsProposal } | null>(null)
  const [reading, setReading] = useState(false)
  const [readFailed, setReadFailed] = useState<string | null>(null)
  const latest = readNow && readNow.tag === debounced.trim() ? readNow.data : null
  // A failed read keeps the stored reading's suggestions; its message shows in place.
  const now = latest?.image_read?.digest ? latest : null
  const read = async () => {
    setReading(true)
    setReadFailed(null)
    try {
      const got = await readFromImage({ ...body, tag: tag.trim() })
      setReadNow({ tag: tag.trim(), data: got })
      const d = got.image_read?.digest
      if (d && !digest && onDigest && !otherDigests.includes(d.toLowerCase())) onDigest(d)
    } catch {
      setReadFailed('The read did not complete. Try again.')
    } finally {
      setReading(false)
    }
  }
  const data = query.data
  if (!debounced.trim())
    return missingDistro ? (
      <p role="status" className="text-xs text-warning">
        No content is marked as the distro. Pin the distro, such as -slim-bookworm, and mark it here.
      </p>
    ) : null
  const readBar = onDigest ? (
    <ReadFromImage
      tag={debounced.trim()}
      reading={reading}
      result={latest?.image_read ?? null}
      failed={readFailed}
      digest={digest}
      taken={otherDigests}
      onRead={read}
      onDigest={onDigest}
    />
  ) : null
  const shown = now ?? data
  // The pin hint is for a tag that can name its distro; a reading that offers one says it.
  const hint =
    missingDistro && !shown?.distro ? (
      <p role="status" className="text-xs text-warning">
        No content is marked as the distro. Pin the distro, such as -slim-bookworm, and mark it here.
      </p>
    ) : null
  const fromImage = (
    <>
      {hint}
      {readBar}
      {(now ?? data) && (
        <ImageReadSuggestions
          key={now ? 'now' : 'stored'}
          data={(now ?? data) as ImageContentsProposal}
          inside={inside}
          takenIds={takenIds}
          onChange={onChange}
          onPin={onPin}
        />
      )}
    </>
  )
  if (!data) return fromImage
  if (!data.known || (data.proposals.length === 0 && data.notes.length === 0)) return fromImage
  const open = data.proposals.filter((p) => p.state === 'new' || p.state === 'differs')
  const chosen = open.filter((p) => ticked.includes(key(p)))

  const add = () => {
    let rows = [...inside]
    const ids = [...takenIds, ...inside.map((c) => c.installation_id)]
    for (const p of chosen) {
      const pid = p.product_id as string
      if (p.distro) rows = rows.map((r) => (r.is_os_layer ? { ...r, is_os_layer: false } : r))
      if (p.state === 'differs' && p.existing_installation_id) {
        rows = rows.map((r) =>
          r.installation_id === p.existing_installation_id
            ? { ...r, recorded_version: p.version, provenance: 'image-tag', is_os_layer: r.is_os_layer || p.distro }
            : r,
        )
      } else {
        const id = freeId(pid, ids)
        ids.push(id)
        rows.push({ ...newInstallation(pid), installation_id: id, recorded_version: p.version, provenance: 'image-tag', is_os_layer: p.distro })
      }
    }
    setTicked([])
    onChange(rows)
  }

  return (
    <>
    <div role="group" aria-label={`Suggested from the tag ${data.tag}`} className="space-y-2 rounded-lg border bg-surface-muted p-3">
      <div className="flex flex-wrap items-center gap-2">
        <h5 className="text-xs font-semibold">Suggested from the tag</h5>
        <ProvenanceBadge provenance="image-tag" />
      </div>
      {data.proposals.length > 0 && (
        <ul className="space-y-1 text-sm">
          {data.proposals.map((p) => {
            const what = `${p.product_name ?? p.name} ${p.version}${p.distro ? ' as the distro' : ''}`
            return (
              <li key={key(p)} className="flex flex-wrap items-center gap-x-3 gap-y-1">
                {p.state === 'new' || p.state === 'differs' ? (
                  <label className="inline-flex items-center gap-2">
                    <input
                      type="checkbox"
                      aria-label={`Add ${what}`}
                      checked={ticked.includes(key(p))}
                      onChange={(e) =>
                        setTicked((t) => (e.target.checked ? [...t, key(p)] : t.filter((k) => k !== key(p))))
                      }
                    />
                    <span>
                      {p.product_name ?? p.name} <span className="font-mono text-xs tabular-nums">{p.version}</span>
                    </span>
                  </label>
                ) : (
                  // Muted only when already inside; a product to add to the catalog still needs action.
                  <span className={cn('inline-flex items-center gap-2', p.state === 'inside' && 'text-text-muted')}>
                    {p.state === 'inside' ? <CheckIcon className="size-4" aria-hidden /> : <span className="size-4" />}
                    <span>
                      {p.product_name ?? p.name} <span className="font-mono text-xs tabular-nums">{p.version}</span>
                    </span>
                  </span>
                )}
                {p.distro && <span className="rounded border px-1 text-[11px] text-text-muted">Distro</span>}
                <span className="text-xs text-text-muted">{p.reason}</span>
                {p.state === 'inside' && <span className="text-xs text-text-muted">Already inside</span>}
                {p.state === 'differs' && (
                  <span className="text-xs text-warning">
                    Recorded <span className="font-mono tabular-nums">{p.existing_version ?? 'no version'}</span>; adding replaces it
                  </span>
                )}
                {p.state === 'not_in_catalog' && <NotInCatalog name={p.name} os={p.distro} />}
              </li>
            )
          })}
        </ul>
      )}
      {data.notes.map((n) => (
        <p key={n} className="text-xs text-text-muted">
          {n}
        </p>
      ))}
      {open.length > 0 && (
        <div className="flex flex-wrap items-center gap-3">
          <Button size="sm" variant="outline" disabled={chosen.length === 0} onClick={add}>
            {chosen.length > 1 ? `Add ${chosen.length} ticked` : 'Add ticked'}
          </Button>
          <span className="text-xs text-text-muted">Read from the tag only; check what the image really holds.</span>
        </div>
      )}
    </div>
    {fromImage}
    </>
  )
}

/**
 * D-70, D-85, D-86: one way to say a suggested product is missing from the catalog, in every
 * suggestion box: "Not in the catalog. Add Alpine Linux to the catalog as an operating
 * system, then read again." The link opens the new product in a new tab, its name filled and
 * its sources searched; a distro opens with Operating system ticked (`os=1`). `readAgain`:
 * the suggestion comes from a reading, which is not redone on its own.
 */
export function NotInCatalog({ name, os = false, readAgain = false }: { name: string; os?: boolean; readAgain?: boolean }) {
  const href = `/catalog/new?name=${encodeURIComponent(name)}&find=1${os ? '&os=1' : ''}`
  return (
    <span className="text-xs">
      <span className="text-text-muted">Not in the catalog. </span>
      <a href={href} target="_blank" rel="noreferrer" className="underline">
        Add {name} to the catalog{os ? ' as an operating system' : ''}
      </a>
      {readAgain && <span className="text-text-muted">, then read again</span>}
      <span className="text-text-muted">.</span>
    </span>
  )
}

const configKey = (p: ConfigProposal) => `${p.existing_installation_id ?? p.product_id ?? p.variable}:${p.version}`

/**
 * D-86: Read from image on an external build: reads the tag now (its current digest, then its
 * build steps) through the backend, which stores nothing; the result fills the box below. The
 * digest read is recorded on a build with none, and offered for one with another digest.
 */
function ReadFromImage({
  tag,
  reading,
  result,
  failed,
  digest,
  taken,
  onRead,
  onDigest,
}: {
  tag: string
  reading: boolean
  result: ImageRead | null
  failed: string | null
  digest: string | null
  taken: string[]
  onRead: () => void
  onDigest: (digest: string) => void
}) {
  const read = result?.digest ?? null
  // D-86: the tag's current digest already on another copy: this copy is an older one.
  const elsewhere = read !== null && taken.includes(read.toLowerCase())
  const other = read !== null && !elsewhere && !!digest && digest.trim().toLowerCase() !== read.toLowerCase()
  return (
    <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs">
      <CellTip inline text={TOOLTIPS.readFromImage.text} help={TOOLTIPS.readFromImage.help}>
        <Button size="sm" variant="outline" disabled={reading} onClick={onRead}>
          {reading ? 'Reading…' : 'Read from image'}
        </Button>
      </CellTip>
      {result?.message && (
        <span role="status" className="text-warning">
          {result.message}
        </span>
      )}
      {failed && (
        <span role="status" className="text-warning">
          {failed}
        </span>
      )}
      {read && !result?.message && (
        <span role="status" className="text-text-muted">
          Read {tag} from {result?.provider_name ?? 'the registry'}: digest{' '}
          <CellTip inline text={read}>
            <span className="font-mono">{read.slice(0, 19)}…</span>
          </CellTip>
          {!other && !elsewhere && digest ? ', the one recorded' : ''}
        </span>
      )}
      {read && elsewhere && (
        <span role="status" className="text-warning">
          This is {tag}&apos;s current digest, already on another copy: give this copy the digest it runs.
        </span>
      )}
      {read && other && (
        <span className="inline-flex flex-wrap items-center gap-2">
          <span className="text-warning">This build records another digest.</span>
          <Button size="sm" variant="outline" onClick={() => onDigest(read)}>
            Record this digest
          </Button>
        </span>
      )}
    </div>
  )
}

/**
 * D-84: what an overwritten tag ships, as its build steps state it (`ARG BIND9_VERSION=9.18.50`),
 * read on Refresh evidence; ticking sets the content's version with the provenance "Image build
 * steps". And D-84's pin: a more precise tag listed in the tag's line. Nothing changes until saved.
 */
function ImageReadSuggestions({
  data,
  inside,
  takenIds,
  onChange,
  onPin,
}: {
  data: ImageContentsProposal
  inside: SoftwareInstallation[]
  takenIds: string[]
  onChange: (rows: SoftwareInstallation[]) => void
  onPin?: (tag: string) => void
}) {
  const [ticked, setTicked] = useState<string[]>([])
  const [distroTicked, setDistroTicked] = useState(false)
  const read = data.read_from_image ?? []
  const pin = data.pin ?? null
  const distro = data.distro ?? null
  const note = data.distro_note ?? null
  if (read.length === 0 && !pin && !distro && !note) return null
  const open = read.filter((p) => p.state === 'differs' || p.state === 'new')
  const chosen = open.filter((p) => ticked.includes(configKey(p)))
  const distroOpen = distro !== null && (distro.state === 'new' || distro.state === 'differs')
  const add = () => {
    const byRow = new Map(chosen.map((p) => [p.existing_installation_id, p]))
    setTicked([])
    let rows = inside.map((r) => {
      const p = byRow.get(r.installation_id)
      return p ? { ...r, recorded_version: p.version, provenance: 'image-config' as const } : r
    })
    // D-86: a catalog product the build steps name that is not inside yet is added.
    const ids = [...takenIds, ...rows.map((r) => r.installation_id)]
    for (const p of chosen) {
      if (p.state !== 'new' || !p.product_id) continue
      const id = freeId(p.product_id, ids)
      ids.push(id)
      rows.push({ ...newInstallation(p.product_id), installation_id: id, recorded_version: p.version, provenance: 'image-config' })
    }
    if (distro && distroOpen && distroTicked) rows = withDistro(rows, distro)
    setDistroTicked(false)
    onChange(rows)
  }
  const count = chosen.length + (distroOpen && distroTicked ? 1 : 0)
  return (
    <div role="group" aria-label={`Read from the image ${data.tag}`} className="space-y-2 rounded-lg border bg-surface-muted p-3">
      <div className="flex flex-wrap items-center gap-2">
        <h5 className="text-xs font-semibold">Read from the image</h5>
        {(read.length > 0 || distro) && <ProvenanceBadge provenance="image-config" />}
      </div>
      {distro && (
        <DistroRow distro={distro} ticked={distroTicked} onTick={setDistroTicked} />
      )}
      {note && (
        <p className="text-xs text-warning">
          <CellTip inline text={data.distro_note_hover ? `${note} ${data.distro_note_hover}.` : note} help={TOOLTIPS.distroNote.help}>
            <span>{note}</span>
          </CellTip>
        </p>
      )}
      {read.length > 0 && (
        <ul className="space-y-1 text-sm">
          {read.map((p) => {
            const what = `${p.product_name} ${p.version} (${p.variable})`
            return (
              <li key={configKey(p)} className="flex flex-wrap items-center gap-x-3 gap-y-1">
                {p.state === 'differs' || p.state === 'new' ? (
                  <label className="inline-flex items-center gap-2">
                    <input
                      type="checkbox"
                      aria-label={`${p.state === 'new' ? 'Add' : 'Set'} ${what}`}
                      checked={ticked.includes(configKey(p))}
                      onChange={(e) =>
                        setTicked((t) => (e.target.checked ? [...t, configKey(p)] : t.filter((k) => k !== configKey(p))))
                      }
                    />
                    <span>
                      {p.product_name} <span className="font-mono text-xs tabular-nums">{p.version}</span>{' '}
                      <span className="font-mono text-xs text-text-muted">({p.variable})</span>
                    </span>
                  </label>
                ) : p.state === 'not_in_catalog' ? (
                  // Like a distro not in the catalog: not muted, it still needs action.
                  <span className="inline-flex items-center gap-2">
                    <span className="size-4" aria-hidden />
                    <span>
                      {p.product_name} <span className="font-mono text-xs tabular-nums">{p.version}</span>{' '}
                      <span className="font-mono text-xs text-text-muted">({p.variable})</span>
                    </span>
                  </span>
                ) : (
                  <span className="inline-flex items-center gap-2 text-text-muted">
                    <CheckIcon className="size-4" aria-hidden />
                    <span>
                      {p.product_name} <span className="font-mono text-xs tabular-nums">{p.version}</span>
                    </span>
                  </span>
                )}
                <span className="text-xs text-text-muted">{p.reason}</span>
                {p.state === 'inside' && <span className="text-xs text-text-muted">Already recorded</span>}
                {/* D-86 (5, revised): a variable no catalog product matches: add it there first, then read again. */}
                {p.state === 'not_in_catalog' && <NotInCatalog name={p.product_name} readAgain />}
                {p.state === 'new' && <span className="text-xs text-text-muted">Not inside yet; ticking adds it</span>}
                {p.state === 'differs' && (
                  <span className={p.newer ? 'text-xs text-warning' : 'text-xs text-text-muted'}>
                    Recorded <span className="font-mono tabular-nums">{p.existing_version ?? 'no version'}</span>; ticking
                    replaces it
                  </span>
                )}
              </li>
            )
          })}
        </ul>
      )}
      {(open.length > 0 || distroOpen) && (
        <div className="flex flex-wrap items-center gap-3">
          <Button size="sm" variant="outline" disabled={count === 0} onClick={add}>
            {count > 1 ? `Set ${count} ticked` : 'Set ticked'}
          </Button>
          {open.length > 0 && (
            <span className="text-xs text-text-muted">The tag is overwritten on each release; its build steps name the version.</span>
          )}
        </div>
      )}
      {pin && (
        <div className="flex flex-wrap items-center gap-3 text-sm">
          <span>
            Pin <span className="font-mono text-xs">{pin.tag}</span>
          </span>
          <span className="text-xs text-text-muted">{pin.reason}</span>
          {onPin && (
            <Button size="sm" variant="outline" onClick={() => onPin(pin.tag)}>
              Use {pin.tag}
            </Button>
          )}
        </div>
      )}
    </div>
  )
}

/** D-85: the distro becomes the build's only distro: an existing row is marked and given the
 * version, otherwise a row is added; provenance `image-config` either way. */
function withDistro(rows: SoftwareInstallation[], d: DistroProposal): SoftwareInstallation[] {
  const pid = d.product_id as string
  const unmarked = rows.map((r) => (r.is_os_layer && r.installation_id !== d.existing_installation_id ? { ...r, is_os_layer: false } : r))
  if (d.existing_installation_id)
    return unmarked.map((r) =>
      r.installation_id === d.existing_installation_id
        ? { ...r, recorded_version: d.version, provenance: 'image-config', is_os_layer: true }
        : r,
    )
  const id = freeId(pid, rows.map((r) => r.installation_id))
  return [
    ...unmarked,
    { ...newInstallation(pid), installation_id: id, recorded_version: d.version, provenance: 'image-config', is_os_layer: true },
  ]
}

/** D-85: the distro the tag ships, with its source in the hover; "add it to the catalog" when
 * the distro product is missing. */
function DistroRow({ distro, ticked, onTick }: { distro: DistroProposal; ticked: boolean; onTick: (on: boolean) => void }) {
  const name = distro.product_name ?? distro.name
  const what = `${name} ${distro.version} as the distro`
  const open = distro.state === 'new' || distro.state === 'differs'
  return (
    <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-sm">
      {open ? (
        <label className="inline-flex items-center gap-2">
          <input type="checkbox" aria-label={`Set ${what}`} checked={ticked} onChange={(e) => onTick(e.target.checked)} />
          <span>
            {name} <span className="font-mono text-xs tabular-nums">{distro.version}</span>
          </span>
        </label>
      ) : (
        <span className="inline-flex items-center gap-2">
          <span className="size-4" />
          <span>
            {name} <span className="font-mono text-xs tabular-nums">{distro.version}</span>
          </span>
        </span>
      )}
      <span className="rounded border px-1 text-[11px] text-text-muted">Distro</span>
      <CellTip inline text={`${distro.hover}. ${TOOLTIPS.distroRead.text}`} help={TOOLTIPS.distroRead.help}>
        <span className="text-xs text-text-muted">{distro.reason}</span>
      </CellTip>
      {distro.state === 'differs' && (
        <span className="text-xs text-text-muted">
          Recorded <span className="font-mono tabular-nums">{distro.existing_version ?? 'no version'}</span>; ticking marks it
          as the distro
        </span>
      )}
      {distro.state === 'new' && <span className="text-xs text-text-muted">Not inside yet; ticking adds it as the distro</span>}
      {distro.state === 'not_in_catalog' && <NotInCatalog name={distro.name} os readAgain />}
    </div>
  )
}
