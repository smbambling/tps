import { useQueryClient } from '@tanstack/react-query'
import { ArrowDownIcon, ArrowUpIcon, PlusIcon, Trash2Icon } from 'lucide-react'
import { useCallback, useMemo, useState } from 'react'

import {
  invalidateAfterWrite,
  keys,
  previewEnvironments,
  previewReplaceEnvironment,
  saveEnvironments,
  saveReplaceEnvironment,
} from '@/api/queries'
import type { EnvironmentUse, Environments } from '@/api/types'
import { ConflictBanner, ErrorNote, ReviewPanel } from '@/components/inventory/editFlow'
import { useSaveFlow } from '@/components/inventory/useEditFlow'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { NativeSelect, NativeSelectOption } from '@/components/ui/native-select'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'

/**
 * The Environments list (D-43): instances pick one value from it. Saved with the D-4 save
 * flow; "In use" lists every value instances use, and Replace with… moves them all.
 */
export function EnvironmentsEditor({ saved }: { saved: Environments }) {
  const qc = useQueryClient()
  const [values, setValues] = useState(saved.values)
  // service_revisions: a capitalisation-only change renames the value on its instances too.
  const body = useMemo(
    () => ({ base_revision: saved.revision, values, service_revisions: saved.service_revisions }),
    [saved.revision, saved.service_revisions, values],
  )
  const dirty = JSON.stringify(values) !== JSON.stringify(saved.values)
  const flow = useSaveFlow({
    requestKey: JSON.stringify(body),
    preview: useCallback(() => previewEnvironments(body), [body]),
    commit: useCallback(() => saveEnvironments(body), [body]),
    onSaved: useCallback(async () => {
      await invalidateAfterWrite(qc)
    }, [qc]),
  })
  const move = (n: number, by: number) => {
    const next = [...values]
    ;[next[n], next[n + by]] = [next[n + by], next[n]]
    setValues(next)
  }

  return (
    <section id="environments" aria-label="Environments" className="space-y-3">
      <div className="flex items-center justify-between gap-3">
        <div>
          <h2 className="text-base font-semibold">Environments</h2>
          <p className="text-xs text-text-muted">
            Each instance picks one environment from this list, so the same environment is never spelled two ways.
          </p>
        </div>
        <Button size="sm" disabled={!dirty || flow.busy || flow.blocked || flow.conflict} onClick={() => void flow.save()}>
          {flow.busy ? 'Saving…' : flow.confirming ? 'Confirm save' : 'Save'}
        </Button>
      </div>
      {flow.conflict && <ConflictBanner onReload={() => void qc.invalidateQueries({ queryKey: keys.inventory })} />}
      <ErrorNote error={flow.error} />
      <ul className="grid grid-cols-2 gap-2 md:grid-cols-3">
        {values.map((v, n) => (
          <li key={n} className="flex items-center gap-1">
            <Input
              aria-label={`Environment ${n + 1}`}
              className="h-7 text-sm"
              value={v}
              onChange={(e) => setValues(values.map((x, i) => (i === n ? e.target.value : x)))}
            />
            <Button size="icon" variant="ghost" aria-label={`Move ${v || 'environment'} up`} disabled={n === 0} onClick={() => move(n, -1)}>
              <ArrowUpIcon />
            </Button>
            <Button
              size="icon"
              variant="ghost"
              aria-label={`Move ${v || 'environment'} down`}
              disabled={n === values.length - 1}
              onClick={() => move(n, 1)}
            >
              <ArrowDownIcon />
            </Button>
            <Button size="icon" variant="ghost" aria-label={`Remove ${v || 'environment'}`} onClick={() => setValues(values.filter((_, i) => i !== n))}>
              <Trash2Icon />
            </Button>
          </li>
        ))}
      </ul>
      <Button size="sm" variant="ghost" onClick={() => setValues([...values, ''])}>
        <PlusIcon /> Add environment
      </Button>
      {flow.preview && <ReviewPanel preview={flow.preview} onClose={flow.reset} />}

      {saved.in_use.length > 0 && (
        <div className="space-y-2">
          <h3 className="text-sm font-semibold">In use</h3>
          <p className="text-xs text-text-muted">
            Values instances use now. Replace with… moves every instance to a value on the list in one save; Add to
            list keeps a value that isn't on it. Changing only a value's capitals renames it on its instances too.
          </p>
          <Table aria-label="Environments in use">
            <TableHeader>
              <TableRow>
                <TableHead>Value</TableHead>
                <TableHead>Instances</TableHead>
                <TableHead className="w-96" />
              </TableRow>
            </TableHeader>
            <TableBody>
              {saved.in_use.map((u) => (
                <UseRow
                  key={u.value}
                  use={u}
                  saved={saved}
                  onAdd={values.includes(u.value) ? undefined : () => setValues([...values, u.value])}
                />
              ))}
            </TableBody>
          </Table>
        </div>
      )}
    </section>
  )
}

function UseRow({ use, saved, onAdd }: { use: EnvironmentUse; saved: Environments; onAdd?: () => void }) {
  const qc = useQueryClient()
  const targets = saved.values.filter((v) => v !== use.value)
  const [to, setTo] = useState('')
  const body = useMemo(
    () => ({ from_value: use.value, to_value: to, service_revisions: saved.service_revisions }),
    [use.value, to, saved.service_revisions],
  )
  const flow = useSaveFlow({
    requestKey: JSON.stringify(body),
    preview: useCallback(() => previewReplaceEnvironment(body), [body]),
    commit: useCallback(() => saveReplaceEnvironment(body), [body]),
    onSaved: useCallback(async () => {
      await invalidateAfterWrite(qc)
    }, [qc]),
    savedToast: { title: `Replaced “${use.value}” with “${to}”` },
  })
  const names = use.instances.map((i) => `${i.service_name} ${i.instance_name}`).join(', ')
  return (
    <>
      <TableRow>
        <TableCell className="font-mono text-xs">
          {use.value}
          {!use.on_list && <span className="ml-2 font-sans text-warning">not on the list</span>}
        </TableCell>
        <TableCell className="max-w-64 truncate" title={names}>
          <span className="tabular-nums">{use.instances.length}</span>: {names}
        </TableCell>
        <TableCell className="text-right whitespace-nowrap">
          {onAdd && (
            <Button size="sm" variant="ghost" onClick={onAdd}>
              <PlusIcon /> Add to list
            </Button>
          )}
          {targets.length > 0 && (
            <span className="inline-flex items-center gap-1">
              <NativeSelect
                size="sm"
                aria-label={`Replace ${use.value} with`}
                value={to}
                onChange={(e) => {
                  setTo(e.target.value)
                  flow.reset()
                }}
              >
                <NativeSelectOption value="" disabled>
                  Replace with…
                </NativeSelectOption>
                {targets.map((v) => (
                  <NativeSelectOption key={v} value={v}>
                    {v}
                  </NativeSelectOption>
                ))}
              </NativeSelect>
              <Button
                size="sm"
                variant="outline"
                disabled={!to || flow.busy || flow.blocked || flow.conflict}
                onClick={() => void flow.save()}
              >
                {flow.busy ? 'Replacing…' : flow.confirming ? 'Confirm replace' : 'Replace'}
              </Button>
            </span>
          )}
        </TableCell>
      </TableRow>
      {(flow.preview || flow.error || flow.conflict) && (
        <TableRow>
          <TableCell colSpan={3} className="space-y-2">
            {flow.conflict && <ConflictBanner onReload={() => void invalidateAfterWrite(qc)} />}
            <ErrorNote error={flow.error} />
            {flow.preview && <ReviewPanel preview={flow.preview} onClose={flow.reset} />}
          </TableCell>
        </TableRow>
      )}
    </>
  )
}
