import { useQueryClient } from '@tanstack/react-query'
import { PlusIcon, Trash2Icon } from 'lucide-react'
import { useCallback, useMemo, useState } from 'react'

import { keys, previewDrivers, saveDrivers } from '@/api/queries'
import type { JiraDrivers, UnknownDriver } from '@/api/types'
import { ConflictBanner, ErrorNote, ReviewPanel } from '@/components/inventory/editFlow'
import { useSaveFlow } from '@/components/inventory/useEditFlow'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Tooltip, TooltipContent, TooltipTrigger } from '@/components/ui/tooltip'
import { cn } from '@/lib/utils'

/** The Jira Drivers list (D-26, O-5): values are data, saved with the D-4 save flow. */
export function DriversEditor({ saved, unknown }: { saved: JiraDrivers; unknown: UnknownDriver[] }) {
  const qc = useQueryClient()
  const [values, setValues] = useState(saved.values)
  const body = useMemo(() => ({ base_revision: saved.revision, values }), [saved.revision, values])
  const dirty = JSON.stringify(values) !== JSON.stringify(saved.values)
  const missing = unknown.filter((u) => !values.some((v) => v.toLowerCase() === u.value.toLowerCase()))
  const flow = useSaveFlow({
    requestKey: JSON.stringify(body),
    preview: useCallback(() => previewDrivers(body), [body]),
    commit: useCallback(() => saveDrivers(body), [body]),
    onSaved: useCallback(() => qc.invalidateQueries({ queryKey: keys.jira }), [qc]),
  })

  return (
    <section id="jira-drivers" aria-label="Jira drivers" className="space-y-3">
      <div className="flex items-center justify-between gap-3">
        <div>
          <h2 className="text-base font-semibold">Jira drivers</h2>
          <p className="text-xs text-text-muted">
            Match the options of “Operations Portfolio Drivers” in Jira. Unknown values are imported and flagged, never
            rejected.
          </p>
        </div>
        <Button
          size="sm"
          disabled={!dirty || flow.busy || flow.blocked || flow.conflict}
          onClick={() => void flow.save()}
        >
          {flow.busy ? 'Saving…' : flow.confirming ? 'Confirm save' : 'Save'}
        </Button>
      </div>
      {flow.conflict && <ConflictBanner onReload={() => void qc.invalidateQueries({ queryKey: keys.jira })} />}
      <ErrorNote error={flow.error} />
      <ul className="grid grid-cols-[repeat(auto-fill,minmax(12rem,1fr))] gap-2">
        {values.map((v, n) => (
          <li key={n} className="flex items-center gap-1">
            <Input
              aria-label={`Driver ${n + 1}`}
              className="h-7 text-sm"
              value={v}
              onChange={(e) => setValues(values.map((x, i) => (i === n ? e.target.value : x)))}
            />
            <Button
              size="icon"
              variant="ghost"
              aria-label={`Remove ${v || 'driver'}`}
              onClick={() => setValues(values.filter((_, i) => i !== n))}
            >
              <Trash2Icon />
            </Button>
          </li>
        ))}
      </ul>
      <div className="flex flex-wrap items-center gap-2">
        <Button size="sm" variant="ghost" onClick={() => setValues([...values, ''])}>
          <PlusIcon /> Add value
        </Button>
        {missing.map((u) => (
          <Tooltip key={u.value}>
            <TooltipTrigger
              render={
                <Button
                  size="sm"
                  variant="outline"
                  className={cn('border-warning text-warning')}
                  onClick={() => setValues([...values, u.value])}
                />
              }
            >
              <PlusIcon /> {u.value} ({u.ticket_count})
            </TooltipTrigger>
            <TooltipContent>{`${u.ticket_count} stored tickets use this value`}</TooltipContent>
          </Tooltip>
        ))}
      </div>
      {flow.preview && <ReviewPanel preview={flow.preview} onClose={flow.reset} />}
    </section>
  )
}
