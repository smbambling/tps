import { ExternalLinkIcon, FileCodeIcon, PlusIcon, Trash2Icon } from 'lucide-react'
import { useId, useState } from 'react'
import { Link } from 'react-router'

import { useImageBuilds, useProducts } from '@/api/queries'
import { imageShortName, NEW_OPTION } from '@/components/catalog/builds'
import { useNewBuild } from '@/components/catalog/useNewBuild'
import type { CatalogBuild, ServiceInstance, SetContainer } from '@/api/types'
import { ComposeDialog } from '@/components/inventory/ComposeDialog'
import { SetSection } from '@/components/inventory/SetSection'
import { composeInto, firstContainer } from '@/components/inventory/setRows'
import { TOOLTIPS } from '@/components/report/tooltips'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { NativeSelect, NativeSelectOptGroup, NativeSelectOption } from '@/components/ui/native-select'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { buildFromValue, buildLabel, buildValue, findBuild, refOf } from '@/lib/buildRefs'
import { catalogEditHref } from '@/lib/routes'

/**
 * D-74: the containers a software set runs, each a name and a catalog build (nothing but the
 * name is typed): the image, its default build and, per instance, its own build when it runs
 * another one. Each default build's contents are the backend's (`GET /images/builds`).
 * Plain draft editing: renaming a container keeps the instances' own builds for it, another
 * image (or removing the container) drops them, since they are tags of the old image.
 */
export function SetContainers({
  containers,
  instances,
  onChange,
}: {
  containers: SetContainer[]
  instances: { instance: ServiceInstance; idx: number }[]
  /** The set's containers and, for the instances that changed, their own builds. */
  onChange: (containers: SetContainer[], builds: Map<number, Record<string, string>>) => void
}) {
  const uid = `sc${useId().replace(/:/g, '')}`
  const [composeOpen, setComposeOpen] = useState(false)
  const all = useImageBuilds()
  const builds = all.data ?? []
  const images = [...new Map(builds.map((b) => [b.product_id, b])).values()]
  const buildsOf = (pid: string) => builds.filter((b) => b.product_id === pid)
  const imageName = (pid: string) => images.find((b) => b.product_id === pid)?.image_name ?? pid
  // D-76 (M62): images with no build yet are offered to open New build….
  const products = useProducts()
  const noBuilds = (products.data ?? []).filter(
    (p) => p.package_type === 'image' && !images.some((b) => b.product_id === p.product_id),
  )
  const newBuild = useNewBuild()

  /** Apply `next` containers; `rename` / `drop` rewrite the instances' own builds. */
  const commit = (next: SetContainer[], edit?: { from: string; to?: string }) => {
    const changed = new Map<number, Record<string, string>>()
    if (edit) {
      for (const { instance, idx } of instances) {
        const own = instance.container_builds ?? {}
        if (!(edit.from in own)) continue
        const { [edit.from]: tag, ...rest } = own
        changed.set(idx, edit.to ? { ...rest, [edit.to]: tag } : rest)
      }
    }
    onChange(next, changed)
  }
  const set = (n: number, patch: Partial<SetContainer>) =>
    containers.map((c, i) => (i === n ? { ...c, ...patch } : c))

  /** D-74 (M60): ticked compose services (`composeInto`). */
  const fromCompose = (read: SetContainer[]) => {
    const r = composeInto(containers, instances, read)
    onChange(r.containers, r.builds)
  }

  const add = () => {
    const c = firstContainer(builds)
    if (c) commit([...containers, c])
  }
  // D-77: Builds per instance and the contents stay folded, open when an instance runs its own build.
  const ownCount = instances.filter(({ instance }) =>
    containers.some((c) => instance.container_builds?.[c.name]),
  ).length
  const [perInstance, setPerInstance] = useState(ownCount > 0)
  const [inside, setInside] = useState<Set<number>>(() => new Set())
  const toggleInside = (n: number) =>
    setInside((s) => {
      const next = new Set(s)
      if (next.has(n)) next.delete(n)
      else next.add(n)
      return next
    })

  return (
    <SetSection
      title="Containers"
      count={containers.length}
      hint="Each container runs a build of a catalog image; its contents come with it."
      tip={TOOLTIPS.serviceBuild}
      actions={
        <>
          <Button type="button" variant="ghost" size="sm" onClick={() => setComposeOpen(true)}>
            <FileCodeIcon /> Read a compose file…
          </Button>
          <Button
            type="button"
            variant="outline"
            size="sm"
            onClick={add}
            disabled={all.isLoading || builds.length === 0}
          >
            <PlusIcon /> Add container
          </Button>
        </>
      }
    >
      {containers.length === 0 && builds.length > 0 && <p className="text-sm text-text-muted">No containers yet.</p>}

      {containers.length > 0 && (
        <Table aria-label="Containers" className="table-fixed">
          <TableHeader>
            <TableRow>
              <TableHead className="w-[30%]">Name</TableHead>
              <TableHead className="w-[35%]">Image</TableHead>
              <TableHead>Default build</TableHead>
              <TableHead className="w-10">
                <span className="sr-only">Remove</span>
              </TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {containers.map((c, n) => {
              const mine = buildsOf(c.image.product_id)
              const picked = findBuild(mine, c.image)
              const imageKnown = images.some((b) => b.product_id === c.image.product_id)
              return (
                <TableRow key={n}>
                  <TableCell>
                    <Input
                      aria-label={`Container ${n + 1} name`}
                      className="h-7 font-mono text-xs"
                      value={c.name}
                      onChange={(e) => commit(set(n, { name: e.target.value }), { from: c.name, to: e.target.value })}
                    />
                  </TableCell>
                  <TableCell>
                    <NativeSelect
                      size="sm"
                      className="w-full"
                      aria-label={`Image of ${c.name || `container ${n + 1}`}`}
                      value={c.image.product_id}
                      disabled={all.isLoading}
                      onChange={(e) => {
                        const pid = e.target.value
                        const first = buildsOf(pid)[0]
                        if (!first) {
                          newBuild.open(pid, (b) => commit(set(n, { image: b }), { from: c.name }))
                          return
                        }
                        commit(set(n, { image: refOf(first) }), { from: c.name })
                      }}
                    >
                      {images.map((b) => (
                        <NativeSelectOption key={b.product_id} value={b.product_id}>
                          {b.image_name} ({b.source === 'custom' ? 'custom' : 'external'})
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
                      {!imageKnown && (
                        <NativeSelectOption value={c.image.product_id}>
                          {c.image.product_id} (not in the catalog)
                        </NativeSelectOption>
                      )}
                    </NativeSelect>
                  </TableCell>
                  <TableCell>
                    <span className="flex items-center gap-2">
                      <NativeSelect
                        size="sm"
                        className="min-w-28 font-mono"
                        aria-label={`Default build of ${c.name || `container ${n + 1}`}`}
                        value={picked ? buildValue(refOf(picked)) : buildValue(c.image)}
                        onChange={(e) =>
                          e.target.value === NEW_OPTION
                            ? newBuild.open(c.image.product_id, (b) => commit(set(n, { image: b })))
                            : commit(set(n, { image: buildFromValue(c.image.product_id, e.target.value) }))
                        }
                      >
                        {mine.map((b) => (
                          <NativeSelectOption key={buildValue(refOf(b))} value={buildValue(refOf(b))}>
                            {buildLabel(b)}
                          </NativeSelectOption>
                        ))}
                        {!picked && (
                          <NativeSelectOption value={buildValue(c.image)}>{c.image.tag} (not in the catalog)</NativeSelectOption>
                        )}
                        {imageKnown && <NativeSelectOption value={NEW_OPTION}>New build…</NativeSelectOption>}
                      </NativeSelect>
                      <Link
                        to={catalogEditHref(c.image.product_id, 'builds')}
                        target="_blank"
                        className="inline-flex shrink-0 items-center gap-1 text-xs text-primary hover:underline"
                        aria-label={`Builds of ${imageName(c.image.product_id)} in the Catalog`}
                      >
                        Builds <ExternalLinkIcon className="size-3.5" aria-hidden />
                      </Link>
                    </span>
                  </TableCell>
                  <TableCell className="text-right">
                    <Button
                      size="icon-sm"
                      variant="ghost"
                      aria-label={`Remove container ${c.name || n + 1}`}
                      title={`Remove container ${c.name || n + 1}`}
                      onClick={() =>
                        commit(
                          containers.filter((_, i) => i !== n),
                          { from: c.name },
                        )
                      }
                    >
                      <Trash2Icon />
                    </Button>
                  </TableCell>
                </TableRow>
              )
            })}
          </TableBody>
        </Table>
      )}

      {!all.isLoading && builds.length === 0 ? (
        <div className="space-y-2">
          <p className="text-xs text-text-muted">
            No image builds in the catalog yet. Add them on an image's Builds tab in the Catalog
            {noBuilds.length > 0 ? ', or here:' : '.'}
          </p>
          {noBuilds.length > 0 && (
            <div className="flex flex-wrap gap-2">
              {noBuilds.map((p) => (
                <Button
                  key={p.product_id}
                  type="button"
                  size="sm"
                  variant="outline"
                  onClick={() =>
                    newBuild.open(p.product_id, (b) =>
                      commit([...containers, { name: imageShortName(p), image: b }]),
                    )
                  }
                >
                  {p.display_name} (no builds yet): New build…
                </Button>
              ))}
            </div>
          )}
        </div>
      ) : null}
      {newBuild.dialog}
      <ComposeDialog open={composeOpen} onOpenChange={setComposeOpen} draft={containers} onAdd={fromCompose} />

      {containers.length > 0 && (
        <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-text-muted">
          {instances.length > 0 && <span>{runsLine(instances.length, ownCount, containers.length)}</span>}
          {instances.length > 0 && (
            <button
              type="button"
              aria-expanded={perInstance}
              className="text-primary hover:underline"
              onClick={() => setPerInstance((o) => !o)}
            >
              {perInstance ? 'Hide builds per instance' : 'Pick a build per instance'}
            </button>
          )}
          {containers.map((c, n) => {
            const chosen = findBuild(buildsOf(c.image.product_id), c.image)
            return chosen ? (
              <button
                key={n}
                type="button"
                aria-expanded={inside.has(n)}
                className="text-primary hover:underline"
                onClick={() => toggleInside(n)}
              >
                {inside.has(n) ? 'Hide' : 'Show'} what is inside <span className="font-mono">{chosen.reference}</span>
              </button>
            ) : null
          })}
        </div>
      )}

      {perInstance && containers.length > 0 && instances.length > 0 && (
        <InstanceBuilds
          uid={uid}
          containers={containers}
          instances={instances}
          buildsOf={buildsOf}
          onNewBuild={(idx, c) =>
            newBuild.open(c.image.product_id, (b) => {
              const inst = instances.find((u) => u.idx === idx)?.instance
              onChange(containers, new Map([[idx, { ...(inst?.container_builds ?? {}), [c.name]: buildValue(b) }]]))
            })
          }
          onBuild={(idx, name, tag) => {
            const inst = instances.find((u) => u.idx === idx)?.instance
            const { [name]: _drop, ...rest } = inst?.container_builds ?? {}
            onChange(containers, new Map([[idx, tag ? { ...rest, [name]: tag } : rest]]))
          }}
        />
      )}

      {containers.map((c, n) => {
        const chosen = findBuild(buildsOf(c.image.product_id), c.image)
        return chosen && inside.has(n) ? <BuildContents key={n} container={c.name} build={chosen} /> : null
      })}
    </SetSection>
  )
}

/** "Both instances run the default build." or "1 of 2 instances runs its own build." */
function runsLine(total: number, own: number, containers: number): string {
  if (own === 0) {
    const who = total === 1 ? 'The instance runs' : total === 2 ? 'Both instances run' : `All ${total} instances run`
    return `${who} the default build${containers > 1 ? 's' : ''}.`
  }
  return own === 1 ? `1 of ${total} instances runs its own build.` : `${own} of ${total} instances run their own builds.`
}

/** One Build select per instance per container: "Default (tag)" first, the image's other tags. */
function InstanceBuilds({
  uid,
  containers,
  instances,
  buildsOf,
  onBuild,
  onNewBuild,
}: {
  uid: string
  containers: SetContainer[]
  instances: { instance: ServiceInstance; idx: number }[]
  buildsOf: (pid: string) => CatalogBuild[]
  onBuild: (idx: number, container: string, tag: string | null) => void
  onNewBuild: (idx: number, container: SetContainer) => void
}) {
  return (
    <Table aria-label="Builds per instance" className="table-fixed">
      <TableHeader>
        <TableRow>
          <TableHead className="w-[30%]">Instance</TableHead>
          {containers.map((c, n) => (
            <TableHead key={n} className="truncate font-mono" title={c.name}>
              {c.name || `Container ${n + 1}`}
            </TableHead>
          ))}
        </TableRow>
      </TableHeader>
      <TableBody>
        {instances.map(({ instance, idx }) => {
          const name = instance.display_name || instance.instance_id
          return (
            <TableRow key={idx}>
              <TableCell className="truncate" title={name}>
                {name}
              </TableCell>
              {containers.map((c, n) => {
                const own = instance.container_builds?.[c.name] ?? ''
                const mine = buildsOf(c.image.product_id)
                const fallback = findBuild(mine, c.image)
                const ownBuild = own ? findBuild(mine, buildFromValue(c.image.product_id, own)) : undefined
                return (
                  <TableCell key={n}>
                    <NativeSelect
                      id={`${uid}-i${idx}-c${n}`}
                      size="sm"
                      className="w-full font-mono"
                      aria-label={`Build of ${c.name || `container ${n + 1}`} (${name})`}
                      value={own ? (ownBuild ? (ownBuild === fallback ? '' : buildValue(refOf(ownBuild))) : own) : ''}
                      onChange={(e) =>
                        e.target.value === NEW_OPTION
                          ? onNewBuild(idx, c)
                          : onBuild(idx, c.name, e.target.value || null)
                      }
                    >
                      <NativeSelectOption value="">Default ({fallback ? buildLabel(fallback) : c.image.tag})</NativeSelectOption>
                      {mine
                        .filter((b) => b !== fallback)
                        .map((b) => (
                          <NativeSelectOption key={buildValue(refOf(b))} value={buildValue(refOf(b))}>
                            {buildLabel(b)}
                          </NativeSelectOption>
                        ))}
                      {own && !ownBuild && (
                        <NativeSelectOption value={own}>{own} (not in the catalog)</NativeSelectOption>
                      )}
                      <NativeSelectOption value={NEW_OPTION}>New build…</NativeSelectOption>
                    </NativeSelect>
                  </TableCell>
                )
              })}
            </TableRow>
          )
        })}
      </TableBody>
    </Table>
  )
}

/** A container's default build's contents, from the base or added, as the backend lists them. */
function BuildContents({ container, build }: { container: string; build: CatalogBuild }) {
  return (
    <div className="space-y-2 rounded-lg border bg-surface-muted p-3">
      <p className="text-xs font-medium">
        <span className="font-mono">{container}</span>: inside <span className="font-mono">{build.reference}</span>
      </p>
      {build.chain_problem && <p className="text-xs text-warning">{build.chain_problem}</p>}
      {build.contents.length === 0 ? (
        <p className="text-xs text-text-muted">Nothing recorded inside this build yet.</p>
      ) : (
        <Table aria-label={`Inside ${build.reference} (${container})`}>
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
