import { InfoIcon } from 'lucide-react'
import { useState } from 'react'

import { readDockerfile } from '@/api/queries'
import type { DockerfileRead, DockerfileReference, DockerfileRequest } from '@/api/types'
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
import { Textarea } from '@/components/ui/textarea'
import { Tooltip, TooltipContent, TooltipTrigger } from '@/components/ui/tooltip'

const MAX_BYTES = 256 * 1024
const tickable = (r: DockerfileReference) => r.state === 'new' || r.state === 'differs'
const shown = (r: DockerfileReference) =>
  r.kind === 'image' ? `${r.pull_name ?? r.reference}${r.tag ? `:${r.tag}` : ''}${r.digest ? `@${r.digest.slice(0, 19)}…` : ''}` : (r.reference ?? '')

/**
 * D-71: "Read a Dockerfile" on a custom build (D-73: final FROM → base build, others → build stages). The pasted or uploaded text
 * goes to the backend, which reads the FROM lines, stage names and ARG defaults (nothing is
 * built or pulled, the text is not kept) and lists each reference; only ticked ones are added.
 */
export function DockerfileDialog({
  open,
  onOpenChange,
  draft,
  hasOtherFinal,
  onAdd,
}: {
  open: boolean
  onOpenChange: (v: boolean) => void
  draft: DockerfileRequest['base_images']
  /** A final stage in the draft that no listed reference stands for. */
  hasOtherFinal: (refs: DockerfileReference[]) => boolean
  onAdd: (refs: DockerfileReference[]) => void
}) {
  const [text, setText] = useState('')
  const [file, setFile] = useState<File | null>(null)
  const [found, setFound] = useState<DockerfileRead | null>(null)
  const [ticked, setTicked] = useState<number[]>([])
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  const choose = async (f: File | null) => {
    setFile(f)
    setError(null)
    if (!f) return
    if (f.size > MAX_BYTES) {
      setError(`${f.name} is over 256 KB; TPS reads Dockerfiles up to that size.`)
      return
    }
    setText(await f.text())
    setFound(null)
  }
  const read = async () => {
    setBusy(true)
    setError(null)
    try {
      setFound(await readDockerfile({ text, base_images: draft }))
      setTicked([])
    } catch (e) {
      setError(e instanceof Error ? e.message : 'The Dockerfile could not be read.')
    } finally {
      setBusy(false)
    }
  }
  const chosen = (found?.references ?? []).filter((r) => ticked.includes(r.stage_index))
  const add = () => {
    onAdd(chosen)
    onOpenChange(false)
    setFound(null)
    setTicked([])
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-4xl">
        <DialogHeader>
          <DialogTitle>Read a Dockerfile</DialogTitle>
          <DialogDescription>
            Reads the FROM lines, stage names and ARG defaults. Nothing is built or pulled, and the text is not kept.
            Tick the base images to add.
          </DialogDescription>
        </DialogHeader>
        <div className="space-y-3">
          <FilePicker
            label="Dockerfile"
            file={file}
            onChange={(f) => void choose(f)}
            chooseLabel="Choose Dockerfile"
            hint="or drop it here, or paste it below"
            disabled={busy}
          />
          <label className="block space-y-1">
            <span className="block text-xs font-medium">Dockerfile text</span>
            <Textarea
              className="max-h-48 min-h-24 font-mono text-xs"
              placeholder={'FROM golang:1.23-alpine3.20 AS builder\n…\nFROM alpine:3.20'}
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
            <section aria-label="Base images in the Dockerfile" className="max-h-[45vh] space-y-2 overflow-y-auto">
              {found.notes.map((n) => (
                <p key={n} className="text-xs text-warning">
                  {n}
                </p>
              ))}
              {found.references.length > 0 && (
                <table className="w-full table-fixed text-sm">
                  <thead className="text-left text-xs text-text-muted">
                    <tr>
                      <th className="w-10 py-1 font-medium">
                        <span className="sr-only">Add</span>
                      </th>
                      <th className="w-14 py-1 font-medium">Line</th>
                      <th className="py-1 font-medium">Image</th>
                      <th className="w-24 py-1 font-medium">Stage</th>
                      <th className="w-16 py-1 font-medium">Role</th>
                      <th className="w-[36%] py-1 font-medium">Status</th>
                    </tr>
                  </thead>
                  <tbody>
                    {found.references.map((r) => (
                      <tr key={r.stage_index} className="border-t align-top">
                        <td className="py-1.5">
                          {tickable(r) && (
                            <input
                              type="checkbox"
                              aria-label={`Add ${shown(r)}${r.stage_name ? ` (stage ${r.stage_name})` : ''}`}
                              checked={ticked.includes(r.stage_index)}
                              onChange={(e) =>
                                setTicked((t) =>
                                  e.target.checked ? [...t, r.stage_index] : t.filter((i) => i !== r.stage_index),
                                )
                              }
                            />
                          )}
                        </td>
                        <td className="py-1.5 font-mono text-xs tabular-nums">{r.line}</td>
                        <td className="py-1.5 pr-2 font-mono text-xs">
                          <CellTip text={`${r.written}${r.registry ? ` (through the mirror ${r.registry})` : ''}`}>
                            {shown(r) || r.written}
                          </CellTip>
                        </td>
                        <td className="py-1.5 pr-2 font-mono text-xs">
                          {r.stage_name && <CellTip text={r.stage_name}>{r.stage_name}</CellTip>}
                        </td>
                        <td className="py-1.5 text-xs">{r.role === 'final' ? 'Final' : r.role === 'build' ? 'Build' : ''}</td>
                        <td className="py-1.5 text-xs">
                          <Status r={r} />
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
              {chosen.length > 0 && hasOtherFinal(chosen) && (
                <p className="text-xs text-warning">
                  The draft already has a final stage. The preview will ask for exactly one: set the other to Build.
                </p>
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

function Status({ r }: { r: DockerfileReference }) {
  const text =
    r.state === 'not_in_catalog'
      ? 'Not in the catalog.'
      : r.state === 'inside'
        ? 'Already a base image'
        : r.state === 'differs'
          ? `In the draft as ${r.existing_tag || 'no tag'}; adding updates it`
          : r.state === 'new'
            ? `New, ${r.product_name ?? ''}`
            : r.kind === 'scratch'
              ? 'No image'
              : r.kind === 'stage'
                ? 'Earlier stage'
                : "Can't read"
  return (
    <span className="flex min-w-0 items-center gap-1.5">
      <span className={`min-w-0 truncate ${r.state === 'differs' ? 'text-warning' : 'text-text-muted'}`}>{text}</span>
      {r.state === 'not_in_catalog' && r.repository && (
        <a
          href={`/catalog/new?type=image&image=${encodeURIComponent(r.pull_name ?? r.repository)}`}
          target="_blank"
          rel="noreferrer"
          aria-label={`Add ${r.pull_name ?? r.repository} in the Catalog`}
          className="shrink-0 underline"
        >
          Add it
        </a>
      )}
      {r.note && (
        <Tooltip>
          <TooltipTrigger
            render={<span tabIndex={0} />}
            aria-label={r.note}
            className="inline-flex shrink-0 cursor-help text-text-muted"
          >
            <InfoIcon className="size-3.5" />
          </TooltipTrigger>
          <TooltipContent className="max-w-sm">{r.note}</TooltipContent>
        </Tooltip>
      )}
    </span>
  )
}
