import { FileCodeIcon, PlusIcon, Trash2Icon } from 'lucide-react'
import { useId, useState } from 'react'

import { useLabels, useProducts } from '@/api/queries'
import type { BaseImageRef, BaseImageRole, DockerfileReference, SoftwareInstallation } from '@/api/types'
import { Advanced } from '@/components/page/Advanced'
import { TOOLTIPS } from '@/components/report/tooltips'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { NativeSelect, NativeSelectOption } from '@/components/ui/native-select'

import { DockerfileDialog } from './DockerfileDialog'
import { ImageTagSuggestions } from './ImageTagSuggestions'
import { freeId, isDefaultId, newInstallation, splitImage } from './installation'
import { InstallationsEditor } from './InstallationsEditor'

const ROLES: BaseImageRole[] = ['final', 'build']

/** Each reference row followed by its contents, then the tools (the stored order). */
function join(
  refs: SoftwareInstallation[],
  contents: (id: string) => SoftwareInstallation[],
  tools: SoftwareInstallation[],
): SoftwareInstallation[] {
  return [...refs.flatMap((r) => [r, ...contents(r.installation_id)]), ...tools]
}

/**
 * D-65: Base images on an image platform. D-68: with `variant="service"`, the container images
 * a service's software set runs: the same model with one role (final) and no stage name. Each reference (`python:3.12.16-slim`) has a role,
 * an optional stage name, registry and digest, and owns the products inside it; one content
 * may be marked as its distro. The preview checks the rules (one final stage, an image
 * product, no orphans); this only edits the draft.
 */
export function BaseImagesEditor({
  installations,
  onChange,
  pathPrefix,
  showIds,
  variant = 'platform',
}: {
  installations: SoftwareInstallation[]
  onChange: (v: SoftwareInstallation[]) => void
  pathPrefix: string
  showIds: boolean
  variant?: 'platform' | 'service'
}) {
  const uid = `bi${useId().replace(/:/g, '')}`
  const service = variant === 'service'
  const noun = service ? 'Container image' : 'Base image'
  const nounLower = service ? 'container image' : 'base image'
  const products = useProducts()
  const { label } = useLabels()
  const images = (products.data ?? []).filter((p) => p.package_type === 'image')
  const { refs, contents, tools } = splitImage(installations)
  const ids = installations.map((i) => i.installation_id)

  const setRef = (idx: number, next: SoftwareInstallation | null) => {
    const old = refs[idx]
    const nextRefs = next ? refs.map((r, i) => (i === idx ? next : r)) : refs.filter((_, i) => i !== idx)
    const renamed = next && next.installation_id !== old.installation_id
    onChange(
      join(
        nextRefs,
        (id) =>
          id === next?.installation_id && renamed
            ? contents(old.installation_id).map((c) => ({ ...c, owner_image_installation_id: id }))
            : contents(id),
        tools,
      ),
    )
  }
  const setBase = (idx: number, patch: Partial<BaseImageRef>) =>
    setRef(idx, { ...refs[idx], base_image: { ...(refs[idx].base_image as BaseImageRef), ...patch } })
  const setContents = (id: string, rows: SoftwareInstallation[]) =>
    onChange(
      join(
        refs,
        (rid) => (rid === id ? rows.map((c) => ({ ...c, owner_image_installation_id: id })) : contents(rid)),
        tools,
      ),
    )
  const add = () => {
    const pid = images[0]?.product_id ?? ''
    const role: BaseImageRole = !service && refs.some((r) => r.base_image?.role === 'final') ? 'build' : 'final'
    const ref: SoftwareInstallation = {
      ...newInstallation(pid, ids),
      base_image: { tag: '', registry: null, digest: null, role, stage_name: null },
    }
    onChange(join([...refs, ref], contents, tools))
  }

  // D-71: base images ticked in the Dockerfile dialog; a differing one updates its draft row.
  const [reading, setReading] = useState(false)
  const draftRefs = refs.map((r) => ({
    installation_id: r.installation_id,
    product_id: r.product_id,
    tag: r.base_image?.tag ?? '',
    role: r.base_image?.role ?? 'final',
    stage_name: r.base_image?.stage_name ?? null,
  }))
  const otherFinal = (picked: DockerfileReference[]) =>
    picked.some((p) => p.role === 'final') &&
    refs.some(
      (r) => r.base_image?.role === 'final' && !picked.some((p) => p.existing_installation_id === r.installation_id),
    )
  const fromDockerfile = (picked: DockerfileReference[]) => {
    const taken = [...ids]
    const ref = (p: DockerfileReference): BaseImageRef => ({
      tag: p.tag ?? '',
      registry: p.registry,
      digest: p.digest,
      role: p.role ?? 'build',
      stage_name: p.stage_name,
    })
    let next = refs.map((r) => {
      const p = picked.find((x) => x.state === 'differs' && x.existing_installation_id === r.installation_id)
      return p ? { ...r, product_id: p.product_id as string, base_image: ref(p) } : r
    })
    for (const p of picked.filter((x) => x.state === 'new')) {
      const row = { ...newInstallation(p.product_id as string, taken), base_image: ref(p) }
      taken.push(row.installation_id)
      next = [...next, row]
    }
    onChange(join(next, contents, tools))
  }

  return (
    <section aria-label={`${noun}s`} className="space-y-3">
      <div className="space-y-1">
        <h3 className="text-sm font-semibold">{noun}s</h3>
        <p className="text-xs text-text-muted">
          {service
            ? "A container these instances run, such as postgres:16.4-bookworm. The image has no support dates of its own: record the products inside it, such as PostgreSQL and its distro. They count as this software set's software."
            : 'The images this one is built from, one per stage. A base image has no support dates of its own: record the products inside it, such as Python and its distro, and each keeps its own.'}
        </p>
      </div>
      {refs.length === 0 && (
        <p className="text-sm text-text-muted">{service ? 'No container image.' : "No base image yet. Add the final stage's."}</p>
      )}
      {refs.map((ref, idx) => {
        const b = ref.base_image as BaseImageRef
        const inside = contents(ref.installation_id)
        const name = images.find((p) => p.product_id === ref.product_id)?.display_name ?? ref.product_id
        const shown = `${name || noun}${b.tag ? `:${b.tag}` : ''}`
        return (
          <div
            key={idx}
            role="group"
            aria-label={`${noun} ${shown}`}
            className="space-y-3 rounded-lg border bg-surface p-4"
          >
            <div className="flex flex-wrap items-end gap-3">
              <div className="flex flex-col gap-1">
                <label htmlFor={`${uid}-${idx}-image`} className="text-xs font-medium">
                  Image
                </label>
                <NativeSelect
                  id={`${uid}-${idx}-image`}
                  size="sm"
                  value={ref.product_id}
                  onChange={(e) => {
                    const pid = e.target.value
                    const others = ids.filter((i) => i !== ref.installation_id)
                    setRef(
                      idx,
                      isDefaultId(ref.installation_id, ref.product_id) || !ref.installation_id
                        ? { ...ref, product_id: pid, installation_id: freeId(pid, others) }
                        : { ...ref, product_id: pid },
                    )
                  }}
                >
                  {!ref.product_id && (
                    <NativeSelectOption value="" disabled>
                      Choose an image
                    </NativeSelectOption>
                  )}
                  {images.map((p) => (
                    <NativeSelectOption key={p.product_id} value={p.product_id}>
                      {p.image_repository ?? p.display_name}
                    </NativeSelectOption>
                  ))}
                </NativeSelect>
              </div>
              <div className="flex flex-col gap-1">
                <label htmlFor={`${uid}-${idx}-tag`} className="text-xs font-medium">
                  Tag
                </label>
                <Input
                  id={`${uid}-${idx}-tag`}
                  className="h-8 w-56 font-mono text-xs"
                  placeholder="3.12.16-slim-bookworm"
                  value={b.tag}
                  onChange={(e) => setBase(idx, { tag: e.target.value })}
                />
              </div>
              {!service && (
                <>
                  <div className="flex flex-col gap-1">
                    <label htmlFor={`${uid}-${idx}-role`} className="text-xs font-medium">
                      Role
                    </label>
                    <NativeSelect
                      id={`${uid}-${idx}-role`}
                      size="sm"
                      value={b.role}
                      onChange={(e) => setBase(idx, { role: e.target.value as BaseImageRole })}
                    >
                      {ROLES.map((r) => (
                        <NativeSelectOption key={r} value={r}>
                          {label('BaseImageRole', r)}
                        </NativeSelectOption>
                      ))}
                    </NativeSelect>
                  </div>
                  <div className="flex flex-col gap-1">
                    <label htmlFor={`${uid}-${idx}-stage`} className="text-xs font-medium">
                      Stage name
                    </label>
                    <Input
                      id={`${uid}-${idx}-stage`}
                      className="h-8 w-36 font-mono text-xs"
                      placeholder="builder"
                      value={b.stage_name ?? ''}
                      onChange={(e) => setBase(idx, { stage_name: e.target.value || null })}
                    />
                  </div>
                </>
              )}
              {showIds && (
                <div className="flex flex-col gap-1">
                  <label htmlFor={`${uid}-${idx}-id`} className="text-xs font-medium">
                    Installation ID
                  </label>
                  <Input
                    id={`${uid}-${idx}-id`}
                    className="h-8 w-40 font-mono text-xs"
                    value={ref.installation_id}
                    onChange={(e) => setRef(idx, { ...ref, installation_id: e.target.value })}
                  />
                </div>
              )}
              <Button
                size="icon-sm"
                variant="ghost"
                className="ml-auto"
                aria-label={`Remove ${nounLower} ${shown} and its contents`}
                title={`Remove this ${nounLower} and its contents`}
                onClick={() => setRef(idx, null)}
              >
                <Trash2Icon />
              </Button>
            </div>
            <Advanced title="Registry and digest" defaultOpen={!!(b.registry || b.digest)}>
              <div className="flex flex-wrap gap-3">
                <div className="flex flex-col gap-1">
                  <label htmlFor={`${uid}-${idx}-registry`} className="text-xs font-medium">
                    Registry mirror
                  </label>
                  <Input
                    id={`${uid}-${idx}-registry`}
                    className="h-8 w-56 font-mono text-xs"
                    placeholder="harbor.example.com/library"
                    value={b.registry ?? ''}
                    onChange={(e) => setBase(idx, { registry: e.target.value || null })}
                  />
                </div>
                <div className="flex flex-col gap-1">
                  <label htmlFor={`${uid}-${idx}-digest`} className="text-xs font-medium">
                    Digest
                  </label>
                  <Input
                    id={`${uid}-${idx}-digest`}
                    className="h-8 w-96 max-w-full font-mono text-xs"
                    placeholder="sha256:…"
                    value={b.digest ?? ''}
                    onChange={(e) => setBase(idx, { digest: e.target.value || null })}
                  />
                </div>
              </div>
            </Advanced>
            <div className="space-y-2">
              <h4 className="text-xs font-semibold">Inside {shown}</h4>
              {!inside.some((c) => c.is_os_layer) && (
                <p role="status" className="text-xs text-warning">
                  No content is marked as the distro, so Missing data lists this image. Pin the distro, such as
                  -slim-bookworm, and add it here marked as the distro.
                </p>
              )}
              <ImageTagSuggestions
                imageProductId={ref.product_id}
                tag={b.tag}
                inside={inside}
                takenIds={ids.filter((i) => !inside.some((c) => c.installation_id === i))}
                onChange={(rows) => setContents(ref.installation_id, rows)}
              />
              <InstallationsEditor
                value={inside}
                onChange={(rows) => setContents(ref.installation_id, rows)}
                pathPrefix={pathPrefix}
                addLabel="Add content"
                emptyText="Nothing recorded inside yet, such as the distro and the runtime."
                showOsLayer
                osLayerLabel="Distro"
                osLayerTip={TOOLTIPS.distro}
                showIds={showIds}
                takenIds={ids.filter((i) => !inside.some((c) => c.installation_id === i))}
              />
            </div>
          </div>
        )
      })}
      <div className="flex flex-wrap items-center gap-3">
        <Button size="sm" variant="outline" onClick={add}>
          <PlusIcon /> Add {nounLower}
        </Button>
        {!service && (
          <Button size="sm" variant="outline" onClick={() => setReading(true)}>
            <FileCodeIcon /> Read a Dockerfile…
          </Button>
        )}
        <a href="/catalog/new?type=image" target="_blank" rel="noreferrer" className="text-sm underline">
          New container image in the Catalog
        </a>
        {products.isSuccess && images.length === 0 && (
          <span role="status" className="text-sm text-warning">
            The catalog has no container image yet; add one there (opens a new tab so this draft is kept).
          </span>
        )}
      </div>
      {!service && (
        <DockerfileDialog
          open={reading}
          onOpenChange={setReading}
          draft={draftRefs}
          hasOtherFinal={otherFinal}
          onAdd={fromDockerfile}
        />
      )}
    </section>
  )
}
