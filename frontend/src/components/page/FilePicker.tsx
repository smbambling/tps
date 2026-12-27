import { FileTextIcon, UploadIcon, XIcon } from 'lucide-react'
import { useRef, useState } from 'react'

import { Button } from '@/components/ui/button'
import { cn } from '@/lib/utils'

/**
 * A file picker: a drop zone with a "Choose file" button, the chosen file's name and a
 * Clear button. The native input stays in the DOM (visually hidden) with an accessible name.
 */
export function FilePicker({
  label,
  accept,
  file,
  onChange,
  hint,
  disabled,
  chooseLabel = 'Choose CSV file',
}: {
  /** Accessible name of the file input. */
  label: string
  accept?: string
  file: File | null
  onChange: (file: File | null) => void
  hint?: string
  disabled?: boolean
  /** The choose button's text (default "Choose CSV file"). */
  chooseLabel?: string
}) {
  const input = useRef<HTMLInputElement>(null)
  const [over, setOver] = useState(false)
  const choose = (f: File | null | undefined) => {
    onChange(f ?? null)
    if (input.current) input.current.value = ''
  }
  return (
    <div
      onDragOver={(e) => {
        e.preventDefault()
        setOver(true)
      }}
      onDragLeave={() => setOver(false)}
      onDrop={(e) => {
        e.preventDefault()
        setOver(false)
        if (!disabled) choose(e.dataTransfer.files?.[0])
      }}
      className={cn(
        'flex min-h-16 flex-wrap items-center gap-3 rounded-lg border border-dashed border-border-strong bg-surface px-4 py-3 transition-colors',
        over && 'border-primary bg-primary-subtle',
      )}
    >
      <input
        ref={input}
        type="file"
        accept={accept}
        aria-label={label}
        disabled={disabled}
        className="sr-only"
        onChange={(e) => choose(e.target.files?.[0])}
      />
      {file ? (
        <>
          <FileTextIcon aria-hidden className="size-4 text-text-muted" />
          <span className="font-mono text-[13px]">{file.name}</span>
          <Button size="sm" variant="ghost" onClick={() => choose(null)} aria-label={`Clear ${file.name}`} disabled={disabled}>
            <XIcon /> Clear
          </Button>
          <Button size="sm" variant="outline" onClick={() => input.current?.click()} disabled={disabled}>
            Choose another file
          </Button>
        </>
      ) : (
        <>
          <Button size="sm" variant="outline" onClick={() => input.current?.click()} disabled={disabled}>
            <UploadIcon /> {chooseLabel}
          </Button>
          <span className="text-sm text-text-muted">{hint ?? 'or drop it here'}</span>
        </>
      )}
    </div>
  )
}

/**
 * Several files in one drop zone (D-50: one Jira export per quarter): the chosen files as a
 * list, each with Remove, and a button to add more. Choosing a file with a name already in
 * the list replaces it.
 */
export function FilesPicker({
  label,
  accept,
  files,
  onChange,
  disabled,
  chooseLabel = 'Choose CSV files',
}: {
  label: string
  accept?: string
  files: File[]
  onChange: (files: File[]) => void
  disabled?: boolean
  chooseLabel?: string
}) {
  const input = useRef<HTMLInputElement>(null)
  const [over, setOver] = useState(false)
  const add = (list: FileList | null | undefined) => {
    const added = Array.from(list ?? [])
    if (added.length) onChange([...files.filter((f) => !added.some((a) => a.name === f.name)), ...added])
    if (input.current) input.current.value = ''
  }
  return (
    <div
      onDragOver={(e) => {
        e.preventDefault()
        setOver(true)
      }}
      onDragLeave={() => setOver(false)}
      onDrop={(e) => {
        e.preventDefault()
        setOver(false)
        if (!disabled) add(e.dataTransfer.files)
      }}
      className={cn(
        'flex min-h-16 flex-col gap-2 rounded-lg border border-dashed border-border-strong bg-surface px-4 py-3 transition-colors',
        over && 'border-primary bg-primary-subtle',
      )}
    >
      <input
        ref={input}
        type="file"
        multiple
        accept={accept}
        aria-label={label}
        disabled={disabled}
        className="sr-only"
        onChange={(e) => add(e.target.files)}
      />
      {files.length > 0 && (
        <ul aria-label="Chosen files" className="flex flex-col gap-1">
          {files.map((f) => (
            <li key={f.name} className="flex items-center gap-2">
              <FileTextIcon aria-hidden className="size-4 text-text-muted" />
              <span className="min-w-0 truncate font-mono text-[13px]">{f.name}</span>
              <Button
                size="sm"
                variant="ghost"
                onClick={() => onChange(files.filter((x) => x !== f))}
                aria-label={`Remove ${f.name}`}
                disabled={disabled}
              >
                <XIcon /> Remove
              </Button>
            </li>
          ))}
        </ul>
      )}
      <div className="flex flex-wrap items-center gap-3">
        <Button size="sm" variant="outline" onClick={() => input.current?.click()} disabled={disabled}>
          <UploadIcon /> {files.length ? 'Add files' : chooseLabel}
        </Button>
        <span className="text-sm text-text-muted">or drop them here</span>
      </div>
    </div>
  )
}
