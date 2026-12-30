import { InfoIcon } from 'lucide-react'
import { useState } from 'react'

import { readCompose, useImageBuilds } from '@/api/queries'
import type { ComposeRead, ComposeService, SetContainer } from '@/api/types'
import { CellTip } from '@/components/page/CellTip'
import { FilePicker } from '@/components/page/FilePicker'
import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { NativeSelect, NativeSelectOption } from '@/components/ui/native-select'
import { Textarea } from '@/components/ui/textarea'
import { Tooltip, TooltipContent, TooltipTrigger } from '@/components/ui/tooltip'
import { catalogEditHref } from '@/lib/routes'

const MAX_BYTES = 256 * 1024
const shown = (s: ComposeService) =>
  s.image ? `${s.pull_name ?? s.image}${s.tag ? `:${s.tag}` : ''}${s.digest ? `@${s.digest.slice(0, 19)}…` : ''}` : ''
/** A picked custom build, `product_id|tag`, for a service built here. */
const split = (v: string) => {
  const [product_id, tag] = v.split('|')
  return { product_id, tag }
}

/**
 * D-74 (M60): "Read a compose file" in a software set's Containers. The pasted or uploaded
 * text goes to the backend, which reads the services, their images after `${VAR}` defaults
 * and matches them to the catalog and the draft (nothing is pulled, built or run, the text is
 * not kept). Only ticked services change the draft's containers; a service built here is
 * tickable once its custom build is picked.
 */
export function ComposeDialog({
  open,
  onOpenChange,
  draft,
  onAdd,
}: {
  open: boolean
  onOpenChange: (v: boolean) => void
  draft: SetContainer[]
  onAdd: (containers: SetContainer[]) => void
}) {
  const builds = useImageBuilds().data ?? []
  const custom = builds.filter((b) => b.source === 'custom')
  const imageName = (pid: string) => builds.find((b) => b.product_id === pid)?.image_name ?? pid
  const [text, setText] = useState('')
  const [file, setFile] = useState<File | null>(null)
  const [found, setFound] = useState<ComposeRead | null>(null)
  const [ticked, setTicked] = useState<string[]>([])
  const [picked, setPicked] = useState<Record<string, string>>({})
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  /** The container a row adds or updates, or null when it can't be ticked. */
  const container = (s: ComposeService): SetContainer | null => {
    if (s.state === 'new' || s.state === 'differs') {
      return s.product_id && s.tag ? { name: s.name, image: { product_id: s.product_id, tag: s.tag } } : null
    }
    if (s.state !== 'built_here' || !picked[s.name]) return null
    const image = split(picked[s.name])
    const same = s.existing?.product_id === image.product_id && s.existing.tag === image.tag
    return same ? null : { name: s.name, image }
  }

  const choose = async (f: File | null) => {
    setFile(f)
    setError(null)
    if (!f) return
    if (f.size > MAX_BYTES) {
      setError(`${f.name} is over 256 KB; TPS reads compose files up to that size.`)
      return
    }
    setText(await f.text())
    setFound(null)
  }
  const read = async () => {
    setBusy(true)
    setError(null)
    try {
      setFound(await readCompose({ text, containers: draft }))
      setTicked([])
      setPicked({})
    } catch (e) {
      setError(e instanceof Error ? e.message : 'The compose file could not be read.')
    } finally {
      setBusy(false)
    }
  }
  const chosen = (found?.services ?? [])
    .filter((s) => ticked.includes(s.name))
    .map(container)
    .filter((c): c is SetContainer => c !== null)
  const add = () => {
    onAdd(chosen)
    onOpenChange(false)
    setFound(null)
    setTicked([])
    setPicked({})
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-4xl">
        <DialogHeader>
          <DialogTitle>Read a compose file</DialogTitle>
          <DialogDescription>
            Reads each service's image, with ${'{'}VAR:-default{'}'} defaults (no .env file). Nothing is pulled, built or run,
            and the text is not kept. Tick the containers to add.
          </DialogDescription>
        </DialogHeader>
        <div className="space-y-3">
          <FilePicker
            label="Compose file"
            accept=".yml,.yaml"
            file={file}
            onChange={(f) => void choose(f)}
            chooseLabel="Choose compose file"
            hint="or drop it here, or paste it below"
            disabled={busy}
          />
          <label className="block space-y-1">
            <span className="block text-xs font-medium">Compose file text</span>
            <Textarea
              className="max-h-48 min-h-24 font-mono text-xs"
              placeholder={'services:\n  irrd:\n    image: arin-irrd4:2026.12.1\n  postgres:\n    image: postgres:14.3-bullseye'}
              value={text}
              onChange={(e) => {
                setText(e.target.value)
                setFound(null)
              }}
            />
          </label>
          <Button size="sm" disabled={busy || !text.trim()} aria-disabled={busy || !text.trim()} onClick={() => void read()}>
            {busy ? 'Reading…' : 'Read'}
          </Button>
          {error && (
            <p role="alert" className="text-sm text-error">
              {error}
            </p>
          )}
          {found && (
            <section aria-label="Containers in the compose file" className="max-h-[45vh] space-y-2 overflow-y-auto">
              {found.notes.map((n) => (
                <p key={n} className="text-xs text-warning">
                  {n}
                </p>
              ))}
              {found.services.length > 0 && (
                <table className="w-full table-fixed text-sm">
                  <thead className="text-left text-xs text-text-muted">
                    <tr>
                      <th className="w-10 py-1 font-medium">
                        <span className="sr-only">Add</span>
                      </th>
                      <th className="w-28 py-1 font-medium">Service</th>
                      <th className="py-1 font-medium">Image</th>
                      <th className="w-40 py-1 font-medium">Build</th>
                      <th className="w-[34%] py-1 font-medium">Status</th>
                    </tr>
                  </thead>
                  <tbody>
                    {found.services.map((s) => {
                      const c = container(s)
                      return (
                        <tr key={s.name} className="border-t align-top">
                          <td className="py-1.5">
                            {c && (
                              <input
                                type="checkbox"
                                aria-label={`Add ${s.name}`}
                                checked={ticked.includes(s.name)}
                                onChange={(e) =>
                                  setTicked((t) => (e.target.checked ? [...t, s.name] : t.filter((n) => n !== s.name)))
                                }
                              />
                            )}
                          </td>
                          <td className="py-1.5 pr-2 font-mono text-xs">
                            <CellTip text={s.name}>{s.name}</CellTip>
                          </td>
                          <td className="py-1.5 pr-2 font-mono text-xs">
                            {s.written && (
                              <CellTip text={`${s.written}${s.registry ? ` (through the mirror ${s.registry})` : ''}`}>
                                {shown(s) || s.written}
                              </CellTip>
                            )}
                          </td>
                          <td className="py-1.5 pr-2 font-mono text-xs">
                            {s.state === 'built_here' ? (
                              <NativeSelect
                                size="sm"
                                className="w-full font-mono"
                                aria-label={`Custom build of ${s.name}`}
                                value={picked[s.name] ?? ''}
                                onChange={(e) => {
                                  const v = e.target.value
                                  setPicked((p) => ({ ...p, [s.name]: v }))
                                  if (!v) setTicked((t) => t.filter((n) => n !== s.name))
                                }}
                              >
                                <NativeSelectOption value="">Pick a custom build</NativeSelectOption>
                                {custom.map((b) => (
                                  <NativeSelectOption key={`${b.product_id}|${b.tag}`} value={`${b.product_id}|${b.tag}`}>
                                    {b.reference}
                                  </NativeSelectOption>
                                ))}
                              </NativeSelect>
                            ) : (
                              s.product_id && s.tag && <CellTip text={s.tag}>{s.tag}</CellTip>
                            )}
                          </td>
                          <td className="py-1.5 text-xs">
                            <Status s={s} imageName={imageName} hasCustom={custom.length > 0} />
                          </td>
                        </tr>
                      )
                    })}
                  </tbody>
                </table>
              )}
            </section>
          )}
        </div>
        <DialogFooter>
          <Button variant="outline" onClick={() => onOpenChange(false)}>
            Cancel
          </Button>
          <Button disabled={chosen.length === 0} aria-disabled={chosen.length === 0} onClick={add}>
            {chosen.length > 1 ? `Add ${chosen.length} ticked` : 'Add ticked'}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}

function Status({
  s,
  imageName,
  hasCustom,
}: {
  s: ComposeService
  imageName: (pid: string) => string
  hasCustom: boolean
}) {
  const had = s.existing ? `${imageName(s.existing.product_id)}:${s.existing.tag}` : null
  const text =
    s.state === 'new'
      ? `New, ${s.product_name ?? ''}`
      : s.state === 'inside'
        ? 'Already a container'
        : s.state === 'differs'
          ? `In the draft as ${had}; adding updates it`
          : s.state === 'not_in_catalog'
            ? 'Not in the catalog.'
            : s.state === 'tag_not_build'
              ? 'Not a build yet.'
              : s.state === 'built_here'
                ? hasCustom
                  ? had
                    ? `Built here; in the draft as ${had}`
                    : 'Built here; pick its custom build'
                  : 'Built here; no custom builds in the catalog'
                : "Can't read"
  return (
    <span className="flex min-w-0 items-center gap-1.5">
      <span className={`min-w-0 truncate ${s.state === 'differs' ? 'text-warning' : 'text-text-muted'}`}>{text}</span>
      {s.state === 'not_in_catalog' && s.repository && (
        <a
          href={`/catalog/new?type=image&image=${encodeURIComponent(s.pull_name ?? s.repository)}`}
          target="_blank"
          rel="noreferrer"
          aria-label={`Add ${s.pull_name ?? s.repository} in the Catalog`}
          className="shrink-0 underline"
        >
          Add it
        </a>
      )}
      {s.state === 'tag_not_build' && s.product_id && (
        <a
          href={catalogEditHref(s.product_id, 'builds')}
          target="_blank"
          rel="noreferrer"
          aria-label={`Add the build ${s.tag ?? ''} of ${s.product_name ?? s.product_id} in the Catalog`}
          className="shrink-0 underline"
        >
          Add the build
        </a>
      )}
      {s.note && (
        <Tooltip>
          <TooltipTrigger
            render={<span tabIndex={0} />}
            aria-label={s.note}
            className="inline-flex shrink-0 cursor-help text-text-muted"
          >
            <InfoIcon className="size-3.5" />
          </TooltipTrigger>
          <TooltipContent className="max-w-sm">{s.note}</TooltipContent>
        </Tooltip>
      )}
    </span>
  )
}
