import { PlusIcon, SearchCheckIcon, Trash2Icon } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'

import { checkSource, useEndoflifeSearch, useEvidenceProviders, useLabels } from '@/api/queries'
import type { LifecycleStatus, ManualLifecycleEntry, SoftwareProductDraft, SourceCheck, SourceKind } from '@/api/types'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { NativeSelect, NativeSelectOption } from '@/components/ui/native-select'
import { splitSource } from '@/lib/sources'

import { Field } from './fields'

/**
 * Where one kind of fact comes from (D-25, D-30): one select of providers with the chosen
 * one's plain description, the key it needs (endoflife.date looked up by name), and a
 * source check that runs by itself once the source is complete.
 */
export function SourcePicker({
  title,
  kind,
  draft,
  value,
  onChange,
  onFills,
}: {
  title: string
  kind: SourceKind
  draft: SoftwareProductDraft
  value: string | null
  onChange: (v: string | null) => void
  /** D-35: fields the checked source provides (Artifact Hub's chart repository and name). */
  onFills?: (fills: SourceCheck['fills']) => void
}) {
  // D-35: only the providers this package type uses (backend provider specs).
  const providers = (useEvidenceProviders().data ?? []).filter(
    (p) => p.kinds.includes(kind) && (p.package_types ?? []).includes(draft.package_type),
  )
  const [provider, key] = splitSource(value)
  const spec = providers.find((p) => p.provider === provider)
  const compose = (p: string, k: string) => {
    if (!p) return onChange(null)
    const s = providers.find((x) => x.provider === p)
    onChange(s && !s.takes_key ? p : `${p}:${k}`)
  }
  const selectId = `source-${kind}`
  const complete = !!spec && (!spec.takes_key || key.length > 0)
  return (
    <fieldset className="space-y-3 rounded-lg border bg-surface p-4" aria-label={title}>
      <legend className="sr-only">{title}</legend>
      <div className="grid gap-1 sm:grid-cols-[minmax(0,16rem)_1fr] sm:items-start sm:gap-x-4">
        <label htmlFor={selectId} className="text-sm font-medium sm:col-span-2">
          {title}
        </label>
        <NativeSelect
          id={selectId}
          size="sm"
          aria-label={`${title} source`}
          value={spec ? provider : ''}
          onChange={(e) => compose(e.target.value, '')}
        >
          <NativeSelectOption value="">Not tracked</NativeSelectOption>
          {providers.map((p) => (
            <NativeSelectOption key={p.provider} value={p.provider}>
              {p.provider === 'endoflife' ? `${p.label} (preferred)` : p.label}
            </NativeSelectOption>
          ))}
        </NativeSelect>
        <p className="text-xs text-text-muted sm:pt-1.5">
          {spec ? spec.description : 'TPS shows Unknown until a source is set.'}
        </p>
      </div>
      {provider && !spec && providers.length > 0 && (
        <p className="text-xs text-error">Unknown provider “{provider}”. Choose one above.</p>
      )}
      {spec?.provider === 'endoflife' && (
        <EndoflifeKey label={`${title}: ${spec.key_label}`} value={key} onChange={(k) => compose(provider, k)} />
      )}
      {spec && spec.takes_key && spec.provider !== 'endoflife' && (
        <Field label={spec.key_label || 'Key'}>
          {(id) => (
            <Input
              id={id}
              aria-label={`${title}: ${spec.key_label}`}
              className="h-8 max-w-sm font-mono text-xs"
              placeholder={spec.key_hint}
              value={key}
              onChange={(e) => compose(provider, e.target.value.trim())}
            />
          )}
        </Field>
      )}
      {complete && <CheckSource draft={draft} kind={kind} source={value ?? ''} onFills={onFills} />}
    </fieldset>
  )
}

/** endoflife.date product, looked up by name (typing "postgres" finds postgresql). */
function EndoflifeKey({ label, value, onChange }: { label: string; value: string; onChange: (v: string) => void }) {
  const [query, setQuery] = useState(value)
  const [open, setOpen] = useState(false)
  const search = useEndoflifeSearch(open ? query : '')
  const matches = search.data ?? []
  return (
    <div className="relative space-y-1">
      <Field label="endoflife.date product" hint={value ? `Uses endoflife.date/${value}` : 'Type a name to search.'}>
        {(id) => (
          <Input
            id={id}
            aria-label={label}
            role="combobox"
            aria-expanded={open && matches.length > 0}
            aria-controls={`${id}-list`}
            className="h-8"
            placeholder="Search endoflife.date, e.g. postgres"
            value={query}
            onFocus={() => setOpen(true)}
            onBlur={() => setTimeout(() => setOpen(false), 150)}
            onChange={(e) => {
              setQuery(e.target.value)
              setOpen(true)
              onChange(e.target.value.trim())
            }}
          />
        )}
      </Field>
      {open && query.trim().length >= 2 && (
        <ul
          role="listbox"
          aria-label="endoflife.date products"
          className="absolute z-20 w-full rounded-md border bg-popover p-1 text-sm shadow-md"
        >
          {search.isError ? (
            <li className="px-2 py-1 text-xs text-text-muted">
              endoflife.date can't be reached right now; type the product name exactly.
            </li>
          ) : search.isFetching && matches.length === 0 ? (
            <li className="px-2 py-1 text-xs text-text-muted">Searching</li>
          ) : matches.length === 0 ? (
            <li className="px-2 py-1 text-xs text-text-muted">
              Not listed on endoflife.date. Choose GitHub/GitLab releases or Manual dates instead.
            </li>
          ) : (
            matches.map((m) => (
              <li key={m.name} role="option" aria-selected={m.name === value}>
                <button
                  type="button"
                  className="flex w-full justify-between gap-2 rounded px-2 py-1 text-left hover:bg-surface-muted"
                  onMouseDown={(e) => e.preventDefault()}
                  onClick={() => {
                    setQuery(m.name)
                    onChange(m.name)
                    setOpen(false)
                  }}
                >
                  <span>{m.label}</span>
                  <span className="font-mono text-xs text-text-muted">{m.name}</span>
                </button>
              </li>
            ))
          )}
        </ul>
      )}
    </div>
  )
}

/**
 * Fetches the source and shows what it returns; nothing is stored. Runs by itself once
 * the source stops changing (D-30); "Check again" re-runs it.
 */
function CheckSource({
  draft,
  kind,
  source,
  onFills,
}: {
  draft: SoftwareProductDraft
  kind: SourceKind
  source: string
  onFills?: (fills: SourceCheck['fills']) => void
}) {
  const [result, setResult] = useState<SourceCheck | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const latest = useRef(draft)
  useEffect(() => {
    latest.current = draft
  })
  const run = async () => {
    const draft = latest.current
    setBusy(true)
    setError(null)
    try {
      const checked = await checkSource(draft, kind)
      setResult(checked)
      if (checked.ok && checked.fills && Object.keys(checked.fills).length > 0) onFills?.(checked.fills)
    } catch (e) {
      setResult(null)
      setError(e instanceof Error ? e.message : String(e))
    } finally {
      setBusy(false)
    }
  }
  const runRef = useRef(run)
  useEffect(() => {
    runRef.current = run
  })
  // Only the source itself triggers a check; other edits don't.
  useEffect(() => {
    const t = setTimeout(() => void runRef.current(), 600)
    return () => clearTimeout(t)
  }, [source])
  return (
    <div className="space-y-1">
      <Button size="sm" variant="outline" disabled={busy} onClick={() => void run()}>
        <SearchCheckIcon /> {busy ? 'Checking' : result || error ? 'Check again' : 'Check source'}
      </Button>
      {error && (
        <p role="alert" className="text-xs text-error">
          {error}
        </p>
      )}
      {result && (
        <div role="status" aria-label={`Check ${kind} source`} className="rounded-md border px-2 py-1.5 text-xs">
          {!result.ok ? (
            <p className="text-error">{result.message}</p>
          ) : kind === 'lifecycle' ? (
            <>
              <p>
                Found {result.line_count} version line{result.line_count === 1 ? '' : 's'}
                {result.line_count > result.lines.length && `; the first ${result.lines.length}:`}
              </p>
              <ul className="mt-1 grid grid-cols-[max-content_1fr] gap-x-3 tabular-nums">
                {result.lines.map((l) => (
                  <li key={l.version_line} className="contents">
                    <span className="font-mono">{l.version_line}</span>
                    <span className="text-text-muted">
                      {l.support_end_date ? `support ends ${l.support_end_date}` : 'no end date'}
                      {l.extended_end_date && `, extended ${l.extended_end_date}`}
                    </span>
                  </li>
                ))}
              </ul>
            </>
          ) : (
            <>
              <p>
                Found {result.release_count} release{result.release_count === 1 ? '' : 's'}
                {result.newest_releases.length > 0 && (
                  <>
                    ; newest: <span className="font-mono">{result.newest_releases.join(', ')}</span>
                  </>
                )}
              </p>
              {result.message && <p className="mt-1 text-warning">{result.message}</p>}
            </>
          )}
        </div>
      )}
    </div>
  )
}

const BLANK_ENTRY: ManualLifecycleEntry = {
  version_line: '',
  phase: null,
  maintenance_from: null,
  support_end_date: null,
  source_url: null,
  note: null,
}

/** Manual lifecycle evidence per version line; it wins over fetched evidence (D-25). */
export function ManualLifecycleTable({
  value,
  onChange,
  legend = 'Support dates per version line',
}: {
  value: ManualLifecycleEntry[]
  onChange: (v: ManualLifecycleEntry[]) => void
  legend?: string
}) {
  const { options } = useLabels()
  const phases = options('LifecycleStatus').filter((o) => o.value !== 'unknown')
  const set = (i: number, patch: Partial<ManualLifecycleEntry>) =>
    onChange(value.map((e, j) => (j === i ? { ...e, ...patch } : e)))
  const dateInput = 'h-8 rounded-lg border border-input bg-surface px-2 font-mono text-xs'
  return (
    <fieldset className="space-y-2">
      <legend className="text-sm font-medium">{legend}</legend>
      {value.length > 0 && (
        <table className="w-full text-sm">
          <thead className="text-xs text-text-muted">
            <tr className="text-left">
              <th className="font-normal">Version line</th>
              <th className="font-normal">Support status</th>
              <th className="font-normal">Maintenance from</th>
              <th className="font-normal">Support ends</th>
              <th className="font-normal">Source URL</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {value.map((e, i) => (
              <tr key={i}>
                <td className="pr-2">
                  <Input
                    aria-label="Version line"
                    className="h-8 w-24 font-mono text-xs"
                    value={e.version_line}
                    onChange={(ev) => set(i, { version_line: ev.target.value })}
                  />
                </td>
                <td className="pr-2">
                  <NativeSelect
                    aria-label="Support status"
                    size="sm"
                    value={e.phase ?? ''}
                    onChange={(ev) => set(i, { phase: (ev.target.value || null) as LifecycleStatus | null })}
                  >
                    <NativeSelectOption value="">Work out from dates</NativeSelectOption>
                    {phases.map((o) => (
                      <NativeSelectOption key={o.value} value={o.value}>
                        {o.label}
                      </NativeSelectOption>
                    ))}
                  </NativeSelect>
                </td>
                <td className="pr-2">
                  <input
                    type="date"
                    aria-label="Maintenance from"
                    className={dateInput}
                    value={e.maintenance_from ?? ''}
                    onChange={(ev) => set(i, { maintenance_from: ev.target.value || null })}
                  />
                </td>
                <td className="pr-2">
                  <input
                    type="date"
                    aria-label="Support ends"
                    className={dateInput}
                    value={e.support_end_date ?? ''}
                    onChange={(ev) => set(i, { support_end_date: ev.target.value || null })}
                  />
                </td>
                <td className="pr-2">
                  <Input
                    aria-label="Source URL"
                    className="h-8"
                    value={e.source_url ?? ''}
                    onChange={(ev) => set(i, { source_url: ev.target.value || null })}
                  />
                </td>
                <td>
                  <Button
                    size="icon-sm"
                    variant="ghost"
                    aria-label={`Remove line ${e.version_line || i + 1}`}
                    onClick={() => onChange(value.filter((_, j) => j !== i))}
                  >
                    <Trash2Icon />
                  </Button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      <Button size="sm" variant="outline" onClick={() => onChange([...value, BLANK_ENTRY])}>
        <PlusIcon /> Add version line
      </Button>
    </fieldset>
  )
}
