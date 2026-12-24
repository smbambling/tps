import { PlusIcon, Trash2Icon } from 'lucide-react'

import { useEvidenceProviders, useLabels } from '@/api/queries'
import type { LifecycleStatus, ManualLifecycleEntry, SourceKind } from '@/api/types'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { NativeSelect, NativeSelectOption } from '@/components/ui/native-select'

import { Field } from './fields'

/** Splits a stored `provider[:key]` reference for editing; the backend validates it. */
function split(ref: string | null): [string, string] {
  if (!ref) return ['', '']
  const i = ref.indexOf(':')
  return i < 0 ? [ref, ''] : [ref.slice(0, i), ref.slice(i + 1)]
}

export function SourceField({
  label,
  kind,
  value,
  onChange,
  className,
}: {
  label: string
  kind: SourceKind
  value: string | null
  onChange: (v: string | null) => void
  className?: string
}) {
  const providers = (useEvidenceProviders().data ?? []).filter((p) => p.kinds.includes(kind))
  const [provider, key] = split(value)
  const spec = providers.find((p) => p.provider === provider)
  const compose = (p: string, k: string) => {
    if (!p) return onChange(null)
    const s = providers.find((x) => x.provider === p)
    onChange(s && !s.takes_key ? p : `${p}:${k}`)
  }
  return (
    <Field label={label} className={className}>
      {(id) => (
        <div className="flex gap-2">
          <NativeSelect
            id={id}
            size="sm"
            className="w-48"
            value={provider}
            onChange={(e) => compose(e.target.value, key)}
          >
            <NativeSelectOption value="">None</NativeSelectOption>
            {providers.map((p) => (
              <NativeSelectOption key={p.provider} value={p.provider}>
                {p.label}
              </NativeSelectOption>
            ))}
            {provider && !spec && <NativeSelectOption value={provider}>{provider} (unknown)</NativeSelectOption>}
          </NativeSelect>
          {(spec?.takes_key ?? (provider !== '' && !spec)) && (
            <Input
              aria-label={`${label} key`}
              className="h-8 flex-1 font-mono text-xs"
              placeholder={spec?.key_hint}
              value={key}
              onChange={(e) => compose(provider, e.target.value.trim())}
            />
          )}
        </div>
      )}
    </Field>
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
}: {
  value: ManualLifecycleEntry[]
  onChange: (v: ManualLifecycleEntry[]) => void
}) {
  const { options } = useLabels()
  const phases = options('LifecycleStatus').filter((o) => o.value !== 'unknown')
  const set = (i: number, patch: Partial<ManualLifecycleEntry>) =>
    onChange(value.map((e, j) => (j === i ? { ...e, ...patch } : e)))
  const dateInput = 'h-8 rounded-lg border border-input bg-transparent px-2 text-sm tabular-nums'
  return (
    <fieldset className="space-y-2">
      <legend className="text-xs font-medium">Manual lifecycle evidence</legend>
      {value.length > 0 && (
        <table className="w-full text-sm">
          <thead className="text-xs text-muted-foreground">
            <tr className="text-left">
              <th className="font-normal">Version line</th>
              <th className="font-normal">Phase</th>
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
                    aria-label="Phase"
                    size="sm"
                    value={e.phase ?? ''}
                    onChange={(ev) => set(i, { phase: (ev.target.value || null) as LifecycleStatus | null })}
                  >
                    <NativeSelectOption value="">From dates</NativeSelectOption>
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
