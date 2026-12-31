import { FileCodeIcon, PlusIcon, Trash2Icon } from 'lucide-react'
import { useId, useState } from 'react'
import { Link } from 'react-router'

import { useImageBuilds, useProducts } from '@/api/queries'
import type {
  BuildRef,
  BuildSoftware,
  ImageBuild,
  ImageSource,
  SoftwareInstallation,
} from '@/api/types'
import { DockerfileDialog } from '@/components/inventory/DockerfileDialog'
import { ProvenanceBadge } from '@/components/inventory/HelmDiscoveryDialog'
import { ImageTagSuggestions } from '@/components/inventory/ImageTagSuggestions'
import { newInstallation } from '@/components/inventory/installation'
import { ProductOptions } from '@/components/inventory/ProductOptions'
import { Advanced } from '@/components/page/Advanced'
import { CellTip } from '@/components/page/CellTip'
import { ColumnHeader, CopyButton } from '@/components/report/badges'
import { helpHref, helpTitle, TOOLTIPS } from '@/components/report/tooltips'
import { Button } from '@/components/ui/button'
import { Checkbox } from '@/components/ui/checkbox'
import { Input } from '@/components/ui/input'
import { NativeSelect, NativeSelectOptGroup, NativeSelectOption } from '@/components/ui/native-select'

import { buildFromValue, buildValue, findBuild, refOf } from '@/lib/buildRefs'

import { BLANK_BUILD, fromDockerfile } from './builds'

const refValue = (r: BuildRef | null) => (r ? `${r.product_id}|${buildValue(r)}` : '')
const parseRef = (v: string): BuildRef | null => {
  const at = v.indexOf('|')
  return at > 0 ? buildFromValue(v.slice(0, at), v.slice(at + 1)) : null
}

/**
 * D-73: an image product's builds, one per tag. An external build records what it contains
 * (D-70's "Suggested from the tag" fills most of it in); a custom build names its base build,
 * the software the team adds, its build stages and an optional build date. The base's contents
 * come from the base build (shown from the backend, never copied). The preview checks the
 * rules (a known base, no loop, one distro); this only edits the draft.
 */
export function BuildsEditor({
  productId,
  repository = null,
  imageName,
  source,
  builds,
  onChange,
  versionVariables = {},
  onVersionVariablesChange,
}: {
  productId: string
  /** The draft's Image field, so the tag's suggestions work before the first save. */
  repository?: string | null
  /** The short name builds are shown with (`python`, `arin-irrd4`). */
  imageName: string
  source: ImageSource
  builds: ImageBuild[]
  onChange: (v: ImageBuild[]) => void
  /** D-84: the build-step variable per content product (external images). */
  versionVariables?: Record<string, string>
  onVersionVariablesChange?: (v: Record<string, string>) => void
}) {
  const custom = source === 'custom'
  const set = (idx: number, next: ImageBuild | null) =>
    onChange(next ? builds.map((b, i) => (i === idx ? next : b)) : builds.filter((_, i) => i !== idx))
  return (
    <section aria-label="Builds" className="max-w-4xl space-y-3">
      <div className="space-y-1">
        <h2 className="text-sm font-semibold">Builds</h2>
        <p className="text-xs text-text-muted">
          {custom
            ? 'Each tag your team builds, such as 2026.12.1: its base build, the software you add and any build stages. The base build’s contents come with it.'
            : 'Each tag in use, such as 3.12.16-slim, and what it contains. Defined once here and shared by every service and custom build that uses it.'}
        </p>
      </div>
      {builds.length === 0 && (
        <p className="text-sm text-text-muted">
          {custom ? 'No build yet. Add the tag your team runs.' : 'No build yet. Add a tag in use.'}
        </p>
      )}
      {builds.map((b, idx) => (
        <BuildGroup
          key={idx}
          productId={productId}
          repository={repository}
          imageName={imageName}
          custom={custom}
          build={b}
          others={builds.filter((_, i) => i !== idx)}
          onChange={(next) => set(idx, next)}
          versionVariables={versionVariables}
        />
      ))}
      <Button size="sm" variant="outline" onClick={() => onChange([...builds, { ...BLANK_BUILD }])}>
        <PlusIcon /> Add build
      </Button>
      {!custom && onVersionVariablesChange && (
        <VersionVariables builds={builds} value={versionVariables} onChange={onVersionVariablesChange} />
      )}
    </section>
  )
}

/**
 * D-84: the build-step variable that names each content's version (`BIND9_VERSION`), for an
 * overwritten tag such as bind9's `9.18`. Empty: TPS matches `<NAME>_VERSION` with the product's
 * name; the backend does the matching and the preview warns on a name it can't read.
 */
function VersionVariables({
  builds,
  value,
  onChange,
}: {
  builds: ImageBuild[]
  value: Record<string, string>
  onChange: (v: Record<string, string>) => void
}) {
  const products = useProducts()
  const ids = [...new Set([...builds.flatMap((b) => b.contents.map((c) => c.product_id)), ...Object.keys(value)])].filter(
    Boolean,
  )
  if (ids.length === 0) return null
  const name = (pid: string) => products.data?.find((p) => p.product_id === pid)?.display_name ?? pid
  const set = (pid: string, v: string) => {
    const next = { ...value }
    if (v.trim()) next[pid] = v
    else delete next[pid]
    onChange(next)
  }
  return (
    <Advanced title="Version variables" defaultOpen={Object.keys(value).length > 0}>
      <div className="space-y-2">
        <p className="text-xs text-text-muted">
          When a tag is overwritten on each release, such as 9.18, TPS reads the version from the image’s build steps.
          Name the variable only when the guess from the product’s name is wrong.
        </p>
        <table aria-label="Version variables" className="text-sm">
          <thead className="text-left text-xs text-text-muted">
            <tr>
              <th className="py-1 pr-4 font-medium">Product</th>
              <th className="py-1 font-medium">
                <ColumnHeader tip={TOOLTIPS.versionVariable}>Variable</ColumnHeader>
              </th>
            </tr>
          </thead>
          <tbody>
            {ids.map((pid) => (
              <tr key={pid} className="border-t">
                <td className="py-1.5 pr-4">{name(pid)}</td>
                <td className="py-1.5">
                  <Input
                    aria-label={`Version variable of ${name(pid)}`}
                    className="h-8 w-56 font-mono text-xs"
                    placeholder="NAME_VERSION"
                    value={value[pid] ?? ''}
                    onChange={(e) => set(pid, e.target.value)}
                  />
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Advanced>
  )
}

/** One build's fields; also the New build… dialog's editor (D-76, M62), not removable there. */
export function BuildGroup({
  productId,
  repository,
  imageName,
  custom,
  build,
  others,
  onChange,
  removable = true,
  versionVariables,
}: {
  productId: string
  repository: string | null
  imageName: string
  custom: boolean
  build: ImageBuild
  others: ImageBuild[]
  onChange: (next: ImageBuild | null) => void
  removable?: boolean
  versionVariables?: Record<string, string>
}) {
  const uid = `b${useId().replace(/:/g, '')}`
  // D-86: a tag recorded more than once is several builds, each told apart by its digest.
  const repeated = !!build.tag.trim() && others.some((o) => o.tag.trim() === build.tag.trim())
  const short = build.digest ? ` @ ${build.digest.slice(0, 19)}…` : ''
  const shown = `${imageName || 'image'}${build.tag ? `:${build.tag}` : ''}${repeated ? short : ''}`
  const patch = (p: Partial<ImageBuild>) => onChange({ ...build, ...p })
  const [reading, setReading] = useState(false)

  return (
    <div role="group" aria-label={`Build ${shown}`} className="space-y-3 rounded-lg border bg-surface p-4">
      <div className="flex flex-wrap items-end gap-3">
        <div className="flex flex-col gap-1">
          <label htmlFor={`${uid}-tag`} className="text-xs font-medium">
            Tag
          </label>
          <Input
            id={`${uid}-tag`}
            className="h-8 w-56 font-mono text-xs"
            placeholder={custom ? '2026.12.1' : '3.12.16-slim'}
            value={build.tag}
            onChange={(e) => patch({ tag: e.target.value })}
          />
        </div>
        {custom && (
          <div className="flex flex-col gap-1">
            <label htmlFor={`${uid}-date`} className="text-xs font-medium">
              Build date
            </label>
            <Input
              id={`${uid}-date`}
              type="date"
              className="h-8 w-40 font-mono text-xs"
              value={build.build_date ?? ''}
              onChange={(e) => patch({ build_date: e.target.value || null })}
            />
          </div>
        )}
        {removable && (
          <Button
            size="icon-sm"
            variant="ghost"
            className="ml-auto"
            aria-label={`Remove build ${shown}`}
            title="Remove this build"
            onClick={() => onChange(null)}
          >
            <Trash2Icon />
          </Button>
        )}
      </div>
      {custom && (
        <p className="text-xs text-text-muted">
          The build date orders a rebuild of one version and tags with no version, such as latest.
        </p>
      )}

      {custom ? (
        <CustomFields
          uid={uid}
          productId={productId}
          shown={shown}
          build={build}
          others={others}
          patch={patch}
          onRead={() => setReading(true)}
        />
      ) : (
        <div className="space-y-2">
          <h3 className="text-xs font-semibold">Inside {shown}</h3>
          <TagSuggestions
            productId={productId}
            repository={repository}
            build={build}
            patch={patch}
            versionVariables={versionVariables}
            otherDigests={others
              .filter((o) => o.tag.trim() === build.tag.trim() && o.digest)
              .map((o) => (o.digest as string).trim().toLowerCase())}
          />
          <SoftwareRows
            label={`Contents of ${shown}`}
            rows={build.contents}
            onChange={(contents) => patch({ contents })}
            distro
            addLabel="Add content"
            emptyText="Nothing recorded inside yet, such as the distro and the runtime."
          />
        </div>
      )}

      {repeated ? (
        <div className="flex flex-col gap-1">
          <label htmlFor={`${uid}-digest`} className="text-xs font-medium">
            <CellTip inline text={TOOLTIPS.buildCopy.text} help={TOOLTIPS.buildCopy.help}>
              Digest (required: {build.tag.trim()} is recorded more than once)
            </CellTip>
          </label>
          <Input
            id={`${uid}-digest`}
            className="h-8 w-96 max-w-full font-mono text-xs"
            placeholder="sha256:…"
            aria-invalid={!build.digest}
            value={build.digest ?? ''}
            onChange={(e) => patch({ digest: e.target.value || null })}
          />
          {!build.digest && (
            <>
              <p role="status" className="text-xs text-warning">
                Give each copy of {build.tag.trim()} its digest{custom ? '' : ', or use Read from image for the current one'}.
              </p>
              <HostCommands reference={`${commandImage(repository, imageName)}:${build.tag.trim()}`} />
            </>
          )}
        </div>
      ) : (
        <Advanced title="Digest" defaultOpen={!!build.digest}>
          <div className="flex flex-col gap-1">
            <label htmlFor={`${uid}-digest`} className="text-xs font-medium">
              Digest
            </label>
            <Input
              id={`${uid}-digest`}
              className="h-8 w-96 max-w-full font-mono text-xs"
              placeholder="sha256:…"
              value={build.digest ?? ''}
              onChange={(e) => patch({ digest: e.target.value || null })}
            />
          </div>
        </Advanced>
      )}

      {custom && (
        <DockerfileDialog
          open={reading}
          onOpenChange={setReading}
          draft={[
            ...(build.base_build
              ? [{ installation_id: 'base', product_id: build.base_build.product_id, tag: build.base_build.tag, role: 'final' as const, stage_name: null }]
              : []),
            ...build.build_stages.map((s, i) => ({
              installation_id: `stage-${i}`,
              product_id: s.build.product_id,
              tag: s.build.tag,
              role: 'build' as const,
              stage_name: s.stage_name,
            })),
          ]}
          hasOtherFinal={() => false}
          onAdd={(picked) => patch(fromDockerfile(build, picked))}
        />
      )}
    </div>
  )
}

function CustomFields({
  uid,
  productId,
  shown,
  build,
  others,
  patch,
  onRead,
}: {
  uid: string
  productId: string
  shown: string
  build: ImageBuild
  others: ImageBuild[]
  patch: (p: Partial<ImageBuild>) => void
  onRead: () => void
}) {
  const catalog = useImageBuilds()
  const base = build.base_build
  const saved = catalog.data?.find((c) => base && c.product_id === base.product_id && c.tag === base.tag)
  const fromBase = saved?.contents ?? []
  return (
    <>
      <div className="space-y-2">
        <div className="flex flex-wrap items-end gap-3">
          <div className="flex flex-col gap-1">
            <label htmlFor={`${uid}-base`} className="text-xs font-medium">
              Base build
            </label>
            <BuildPicker
              id={`${uid}-base`}
              value={base}
              productId={productId}
              others={others}
              onChange={(base_build) => patch({ base_build })}
              emptyLabel="No base (FROM scratch)"
            />
          </div>
          <Button size="sm" variant="outline" onClick={onRead}>
            <FileCodeIcon /> Read a Dockerfile…
          </Button>
        </div>
        {base && (
          <div role="group" aria-label={`From the base ${base.tag}`} className="space-y-1 rounded-lg border bg-surface-muted p-3">
            <h4 className="text-xs font-semibold">From the base</h4>
            {saved?.chain_problem && <p className="text-xs text-warning">{saved.chain_problem}</p>}
            {!saved && (
              <p className="text-xs text-text-muted">
                {catalog.isSuccess
                  ? 'This build is not saved in the catalog yet; its contents show once it is.'
                  : 'Loading the base build’s contents…'}
              </p>
            )}
            {saved && fromBase.length === 0 && !saved.chain_problem && (
              <p className="text-xs text-text-muted">The base build records no contents yet.</p>
            )}
            {fromBase.length > 0 && (
              <ul className="space-y-0.5 text-sm">
                {fromBase.map((c, i) => (
                  <li key={i} className="flex flex-wrap items-center gap-x-2">
                    <span>{c.product_name}</span>
                    <span className="font-mono text-xs tabular-nums">{c.version ?? 'no version'}</span>
                    {c.distro && <span className="rounded border px-1 text-[11px] text-text-muted">Distro</span>}
                    <span className="text-xs text-text-muted">from {c.from_build}</span>
                  </li>
                ))}
              </ul>
            )}
          </div>
        )}
      </div>

      <div className="space-y-2">
        <h3 className="text-xs font-semibold">Added software</h3>
        <SoftwareRows
          label={`Software added in ${shown}`}
          rows={build.added_software}
          onChange={(added_software) => patch({ added_software })}
          addLabel="Add software"
          emptyText="Nothing added yet, such as the application your team installs."
        />
      </div>

      <div className="space-y-2">
        <h3 className="text-xs font-semibold">Build stages</h3>
        <p className="text-xs text-text-muted">
          Images the build compiles in (FROM … AS builder). They don’t ship, but their findings still count.
        </p>
        {build.build_stages.length === 0 && <p className="text-sm text-text-muted">No build stage.</p>}
        {build.build_stages.map((s, i) => (
          <div key={i} className="flex flex-wrap items-end gap-3">
            <div className="flex flex-col gap-1">
              <label htmlFor={`${uid}-stage-${i}`} className="text-xs font-medium">
                Stage build
              </label>
              <BuildPicker
                id={`${uid}-stage-${i}`}
                value={s.build}
                productId={productId}
                others={others}
                onChange={(ref) =>
                  patch({
                    build_stages: ref
                      ? build.build_stages.map((x, j) => (j === i ? { ...x, build: ref } : x))
                      : build.build_stages.filter((_, j) => j !== i),
                  })
                }
              />
            </div>
            <div className="flex flex-col gap-1">
              <label htmlFor={`${uid}-stage-${i}-name`} className="text-xs font-medium">
                Stage name
              </label>
              <Input
                id={`${uid}-stage-${i}-name`}
                className="h-8 w-36 font-mono text-xs"
                placeholder="builder"
                value={s.stage_name ?? ''}
                onChange={(e) =>
                  patch({
                    build_stages: build.build_stages.map((x, j) => (j === i ? { ...x, stage_name: e.target.value || null } : x)),
                  })
                }
              />
            </div>
            <Button
              size="icon-sm"
              variant="ghost"
              aria-label={`Remove build stage ${s.stage_name ?? s.build.tag}`}
              title="Remove this build stage"
              onClick={() => patch({ build_stages: build.build_stages.filter((_, j) => j !== i) })}
            >
              <Trash2Icon />
            </Button>
          </div>
        ))}
        <Button
          size="sm"
          variant="outline"
          disabled={!catalog.data?.length}
          onClick={() => {
            const first = catalog.data?.[0]
            if (first)
              patch({
                build_stages: [...build.build_stages, { build: { product_id: first.product_id, tag: first.tag }, stage_name: null }],
              })
          }}
        >
          <PlusIcon /> Add build stage
        </Button>
      </div>
    </>
  )
}

/** Every catalog build, grouped by image; this draft's own other builds first. */
function BuildPicker({
  id,
  value,
  productId,
  others,
  onChange,
  emptyLabel,
}: {
  id: string
  value: BuildRef | null
  productId: string
  others: ImageBuild[]
  onChange: (v: BuildRef | null) => void
  emptyLabel?: string
}) {
  const catalog = useImageBuilds()
  const saved = (catalog.data ?? []).filter((c) => c.product_id !== productId)
  const own = others.filter((b) => b.tag.trim())
  const groups = new Map<string, { name: string; tags: { value: string; label: string }[] }>()
  for (const c of saved) {
    const g = groups.get(c.product_id) ?? { name: c.image_name, tags: [] }
    g.tags.push({ value: refValue(refOf(c)), label: c.reference })
    groups.set(c.product_id, g)
  }
  const found = value ? findBuild(saved, value) : undefined
  const known = !value || !!found || (value.product_id === productId && own.some((b) => b.tag === value.tag))
  return (
    <NativeSelect
      id={id}
      size="sm"
      value={found ? refValue(refOf(found)) : refValue(value)}
      onChange={(e) => onChange(parseRef(e.target.value))}
    >
      {emptyLabel ? <NativeSelectOption value="">{emptyLabel}</NativeSelectOption> : null}
      {!known && value && (
        <NativeSelectOption value={refValue(value)}>
          {value.product_id}:{value.tag} (not in the catalog)
        </NativeSelectOption>
      )}
      {own.length > 0 && (
        <NativeSelectOptGroup label="This image">
          {own.map((b) => (
            <NativeSelectOption key={b.tag} value={refValue({ product_id: productId, tag: b.tag })}>
              {b.tag}
            </NativeSelectOption>
          ))}
        </NativeSelectOptGroup>
      )}
      {[...groups.entries()].map(([pid, g]) => (
        <NativeSelectOptGroup key={pid} label={g.name}>
          {g.tags.map((t) => (
            <NativeSelectOption key={t.value} value={t.value}>
              {t.label}
            </NativeSelectOption>
          ))}
        </NativeSelectOptGroup>
      ))}
    </NativeSelect>
  )
}

/** D-70 on an external build: the tag's suggestions, through the base image box's rows. */
function TagSuggestions({
  productId,
  repository,
  build,
  patch,
  versionVariables,
  otherDigests,
}: {
  productId: string
  repository: string | null
  build: ImageBuild
  patch: (p: Partial<ImageBuild>) => void
  versionVariables?: Record<string, string>
  otherDigests: string[]
}) {
  const inside: SoftwareInstallation[] = build.contents.map((c, i) => ({
    ...newInstallation(c.product_id),
    installation_id: `c${i}`,
    recorded_version: c.version,
    provenance: c.provenance as SoftwareInstallation['provenance'],
    is_os_layer: c.distro,
  }))
  return (
    <ImageTagSuggestions
      imageProductId={productId}
      repository={repository}
      tag={build.tag}
      inside={inside}
      takenIds={[]}
      versionVariables={versionVariables}
      digest={build.digest ?? null}
      onPin={(tag) => patch({ tag })}
      onDigest={(digest) => patch({ digest })}
      otherDigests={otherDigests}
      missingDistro={build.contents.length > 0 && !build.contents.some((c) => c.distro)}
      onChange={(rows) =>
        patch({
          contents: rows.map((r) => ({
            product_id: r.product_id,
            version: r.recorded_version,
            distro: r.is_os_layer,
            provenance: r.provenance,
          })),
        })
      }
    />
  )
}

/** D-86: the image as the hint commands name it (`internetsystemsconsortium/bind9`): Docker's
 * own short form for Docker Hub, the repository in full elsewhere. */
function commandImage(repository: string | null, imageName: string) {
  const repo = (repository ?? '').trim()
  if (!repo) return imageName || 'image'
  return repo.replace(/^docker\.io\/(library\/)?/, '')
}

/** D-86: where an older copy's digest and contents can be read: commands to run on a host
 * that runs it (TPS shows them and runs nothing); each is copied as written. */
function HostCommands({ reference }: { reference: string }) {
  const digest = `--format '{{index .RepoDigests 0}}'`
  const items: [string, string][] = [
    ['Docker host, the digest', `docker image inspect ${digest} ${reference}`],
    ['Compose, the digest', `docker image inspect ${digest} $(docker compose images -q <service>)`],
    ['Kubernetes, the digest', `kubectl get pod <pod> -n <namespace> -o jsonpath='{.status.containerStatuses[*].imageID}'`],
    ['What is inside: versions (ARG …_VERSION=) and the distro (alpine-minirootfs-3.24.1)', `docker history --no-trunc --format '{{.CreatedBy}}' ${reference}`],
  ]
  return (
    <Advanced title="Read it on a host that runs this copy">
      <div className="space-y-2">
        <p className="text-xs text-text-muted">
          Paste the output as it is: the digest is kept from it.{' '}
          <Link className="underline" to={helpHref('copies-from-a-host')}>
            {helpTitle('copies-from-a-host')}
          </Link>
        </p>
        <ul className="space-y-2">
          {items.map(([what, command]) => (
            <li key={what} className="space-y-1">
              <p className="text-xs">{what}</p>
              <div className="flex items-center gap-2">
                <code className="min-w-0 flex-1 truncate rounded-md border bg-surface-muted px-2 py-1 font-mono text-xs" title={command}>
                  {command}
                </code>
                <CopyButton value={command} label={`Copy: ${what}`} what="the command" />
              </div>
            </li>
          ))}
        </ul>
      </div>
    </Advanced>
  )
}

/** Product, Version and (an external build's) Distro per row. */
function SoftwareRows({
  label,
  rows,
  onChange,
  distro = false,
  addLabel,
  emptyText,
}: {
  label: string
  rows: BuildSoftware[]
  onChange: (v: BuildSoftware[]) => void
  distro?: boolean
  addLabel: string
  emptyText: string
}) {
  const products = useProducts()
  const software = (products.data ?? [])
    .filter((p) => p.package_type === 'software')
    .map((p) => ({ value: p.product_id, label: p.display_name, os: p.operating_system }))
  const set = (i: number, p: Partial<BuildSoftware>) => onChange(rows.map((r, j) => (j === i ? { ...r, ...p } : r)))
  const name = (pid: string) => software.find((s) => s.value === pid)?.label ?? pid
  return (
    <div className="space-y-2">
      {rows.length === 0 && <p className="text-sm text-text-muted">{emptyText}</p>}
      {rows.length > 0 && (
        <table aria-label={label} className="w-full text-sm">
          <thead className="text-left text-xs text-text-muted">
            <tr>
              <th className="py-1 font-medium">Product</th>
              <th className="py-1 font-medium">Version</th>
              {distro && (
                <th className="w-16 py-1 font-medium">
                  <ColumnHeader tip={TOOLTIPS.buildDistro}>Distro</ColumnHeader>
                </th>
              )}
              <th className="w-10 py-1">
                <span className="sr-only">Remove</span>
              </th>
            </tr>
          </thead>
          <tbody>
            {rows.map((r, i) => (
              <tr key={i} className="border-t">
                <td className="py-1.5 pr-2">
                  <NativeSelect
                    size="sm"
                    aria-label="Product"
                    value={r.product_id}
                    onChange={(e) => set(i, { product_id: e.target.value })}
                  >
                    {!r.product_id && (
                      <NativeSelectOption value="" disabled>
                        Choose a product
                      </NativeSelectOption>
                    )}
                    {r.product_id && !software.some((s) => s.value === r.product_id) && (
                      <NativeSelectOption value={r.product_id}>{r.product_id}</NativeSelectOption>
                    )}
                    <ProductOptions options={software} osFirst={distro} />
                  </NativeSelect>
                </td>
                <td className="py-1.5 pr-2">
                  <div className="flex items-center gap-2">
                    <Input
                      aria-label={`Version of ${name(r.product_id)}`}
                      className="h-8 w-32 font-mono text-xs"
                      value={r.version ?? ''}
                      onChange={(e) => set(i, { version: e.target.value || null, provenance: 'manual' })}
                    />
                    {r.provenance !== 'manual' && <ProvenanceBadge provenance={r.provenance} />}
                  </div>
                </td>
                {distro && (
                  <td className="py-1.5">
                    <Checkbox
                      aria-label={`${name(r.product_id)} is the distro`}
                      checked={r.distro}
                      onCheckedChange={(c) =>
                        onChange(rows.map((x, j) => ({ ...x, distro: j === i ? c === true : c === true ? false : x.distro })))
                      }
                    />
                  </td>
                )}
                <td className="py-1.5">
                  <Button
                    size="icon-sm"
                    variant="ghost"
                    aria-label={`Remove ${name(r.product_id) || 'this row'}`}
                    title="Remove"
                    onClick={() => onChange(rows.filter((_, j) => j !== i))}
                  >
                    <Trash2Icon />
                  </Button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      <Button
        size="sm"
        variant="outline"
        onClick={() => onChange([...rows, { product_id: software[0]?.value ?? '', version: null, distro: false, provenance: 'manual' }])}
      >
        <PlusIcon /> {addLabel}
      </Button>
    </div>
  )
}
