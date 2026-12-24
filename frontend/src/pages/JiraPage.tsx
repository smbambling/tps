import { useQueryClient } from '@tanstack/react-query'
import { PlusIcon, Trash2Icon, UploadIcon } from 'lucide-react'
import { useState } from 'react'
import { toast } from 'sonner'

import { ApiError, BlockedError, ConflictError } from '@/api/client'
import {
  keys,
  previewDrivers,
  previewJiraImport,
  saveDrivers,
  useJiraDrivers,
  useJiraImport,
  useJiraImports,
  useJiraStatus,
} from '@/api/queries'
import type { ChangePreview, JiraDrivers, JiraImportReport, JiraUpload, UnattributedTicket, UnknownDriver } from '@/api/types'
import { ConflictBanner, ErrorNote, ReviewPanel } from '@/components/inventory/editFlow'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { cn } from '@/lib/utils'

const when = (iso: string) => new Date(iso).toLocaleString([], { dateStyle: 'medium', timeStyle: 'short' })
const REASON = { no_components: 'No component', no_matching_component: 'No matching component' }

export function JiraPage() {
  const status = useJiraStatus()
  const drivers = useJiraDrivers()
  return (
    <div className="max-w-5xl space-y-6">
      <div>
        <h2 className="text-base font-semibold">Jira</h2>
        <p className="text-xs text-muted-foreground">
          Upload a CSV export (docs/JIRA.md). Tickets are upserted by issue key, so overlapping exports never double-count.
          {status.data && ` ${status.data.ticket_count} tickets stored.`}
        </p>
      </div>
      <ImportSection />
      {status.data && <StoredTickets unattributed={status.data.unattributed} />}
      {drivers.data && (
        <DriversEditor key={drivers.data.revision} saved={drivers.data} unknown={status.data?.unknown_drivers ?? []} />
      )}
      <ImportHistory />
    </div>
  )
}

function ImportSection() {
  const [upload, setUpload] = useState<JiraUpload | null>(null)
  const [report, setReport] = useState<JiraImportReport | null>(null)
  const [error, setError] = useState<ApiError | null>(null)
  const [busy, setBusy] = useState(false)
  const run = useJiraImport()

  const choose = async (file: File | undefined) => {
    setReport(null)
    setError(null)
    if (!file) return setUpload(null)
    const next = { filename: file.name, content: await file.text() }
    setUpload(next)
    setBusy(true)
    try {
      setReport(await previewJiraImport(next))
    } catch (e) {
      setError(e instanceof ApiError ? e : new ApiError(0, String(e)))
    } finally {
      setBusy(false)
    }
  }

  const canImport = !!report && report.file_errors.length === 0 && report.ticket_count > 0

  return (
    <section aria-label="Import CSV" className="space-y-3 rounded-lg border p-3">
      <div className="flex flex-wrap items-center gap-3">
        <h3 className="text-sm font-semibold">Import CSV</h3>
        <Input
          type="file"
          accept=".csv,text/csv"
          aria-label="Jira CSV export"
          className="h-8 w-80"
          onChange={(e) => void choose(e.target.files?.[0])}
        />
        <Button
          size="sm"
          disabled={!canImport || run.isPending}
          onClick={() =>
            upload &&
            run.mutate(upload, {
              onSuccess: (r) => {
                toast.success(`Imported ${r.report.ticket_count} tickets`)
                setReport(null)
                setUpload(null)
              },
            })
          }
        >
          <UploadIcon /> {run.isPending ? 'Importing…' : 'Import'}
        </Button>
        {busy && <span className="text-xs text-muted-foreground">Reading…</span>}
      </div>
      <ErrorNote error={error ?? (run.error instanceof ApiError ? run.error : null)} />
      {report && <ImportReport report={report} />}
    </section>
  )
}

function ImportReport({ report }: { report: JiraImportReport }) {
  return (
    <div className="space-y-3" aria-label="Import preview">
      {report.file_errors.length > 0 && (
        <ul role="alert" className="space-y-1 text-sm text-destructive">
          {report.file_errors.map((e) => (
            <li key={e}>{e}</li>
          ))}
        </ul>
      )}
      <p className="text-sm tabular-nums">
        {report.filename}: {report.row_count} rows → {report.ticket_count} tickets · {report.new_count} new ·{' '}
        {report.updated_count} updated · {report.unchanged_count} unchanged
      </p>
      {report.issues.length > 0 && (
        <ul aria-label="Row warnings" className="max-h-40 space-y-0.5 overflow-y-auto text-xs">
          {report.issues.map((i, n) => (
            <li key={n} className={i.severity === 'error' ? 'text-destructive' : 'text-amber-800'}>
              {i.row > 0 ? `Row ${i.row}` : 'File'}
              {i.key ? ` (${i.key})` : ''}: {i.message}
            </li>
          ))}
        </ul>
      )}
      {report.unknown_drivers.length > 0 && <UnknownDrivers items={report.unknown_drivers} />}
      {report.unattributed.length > 0 && (
        <UnattributedTable items={report.unattributed} caption="Rows TPS can't attribute (imported, but counted nowhere)" />
      )}
    </div>
  )
}

function UnknownDrivers({ items }: { items: UnknownDriver[] }) {
  return (
    <p className="text-xs text-amber-800">
      Drivers not in the list (imported anyway):{' '}
      {items.map((d) => `${d.value} (${d.ticket_count})`).join(', ')}
    </p>
  )
}

function UnattributedTable({ items, caption }: { items: UnattributedTicket[]; caption: string }) {
  return (
    <div className="space-y-1">
      <h4 className="text-xs font-medium">
        {caption} · <span className="tabular-nums">{items.length}</span>
      </h4>
      <div className="max-h-64 overflow-y-auto">
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>Key</TableHead>
              <TableHead>Components</TableHead>
              <TableHead>Reason</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {items.map((u) => (
              <TableRow key={u.key}>
                <TableCell className="font-mono text-xs">{u.key}</TableCell>
                <TableCell className="font-mono text-xs">{u.components.join(', ') || '—'}</TableCell>
                <TableCell className="text-xs">{REASON[u.reason]}</TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </div>
    </div>
  )
}

function StoredTickets({ unattributed }: { unattributed: UnattributedTicket[] }) {
  if (unattributed.length === 0) return null
  return (
    <section aria-label="Unattributed tickets" className="rounded-lg border p-3">
      <UnattributedTable
        items={unattributed}
        caption="Stored tickets no service or platform component matches today"
      />
    </section>
  )
}

function DriversEditor({ saved, unknown }: { saved: JiraDrivers; unknown: UnknownDriver[] }) {
  const qc = useQueryClient()
  const [values, setValues] = useState(saved.values)
  const [preview, setPreview] = useState<{ key: string; value: ChangePreview } | null>(null)
  const [conflict, setConflict] = useState(false)
  const [error, setError] = useState<ApiError | null>(null)
  const [busy, setBusy] = useState(false)
  const body = { base_revision: saved.revision, values }
  const key = JSON.stringify(body)
  const current = preview?.key === key ? preview.value : null
  const blocked = current?.impacts.some((i) => i.severity === 'blocking') ?? false
  const dirty = JSON.stringify(values) !== JSON.stringify(saved.values)
  const missing = unknown.filter((u) => !values.some((v) => v.toLowerCase() === u.value.toLowerCase()))

  const handle = (e: unknown) => {
    if (e instanceof ConflictError) setConflict(true)
    else if (e instanceof BlockedError) setPreview({ key, value: e.preview })
    else setError(e instanceof ApiError ? e : new ApiError(0, String(e)))
  }
  const act = async (fn: () => Promise<void>) => {
    setError(null)
    setBusy(true)
    try {
      await fn()
    } catch (e) {
      handle(e)
    } finally {
      setBusy(false)
    }
  }

  return (
    <section aria-label="Drivers" className="space-y-3 rounded-lg border p-3">
      <div className="flex items-center justify-between gap-3">
        <div>
          <h3 className="text-sm font-semibold">Drivers</h3>
          <p className="text-xs text-muted-foreground">
            Match the options of “Operations Portfolio Drivers” in Jira. Unknown values are imported and flagged, never rejected.
          </p>
        </div>
        <div className="flex gap-2">
          <Button size="sm" variant="outline" disabled={busy || !dirty} onClick={() => act(async () => setPreview({ key, value: await previewDrivers(body) }))}>
            Review changes
          </Button>
          <Button
            size="sm"
            disabled={busy || !current || blocked}
            onClick={() =>
              act(async () => {
                await saveDrivers(body)
                setPreview(null)
                toast.success('Saved')
                await qc.invalidateQueries({ queryKey: keys.jira })
              })
            }
          >
            Save
          </Button>
        </div>
      </div>
      {conflict && <ConflictBanner onReload={() => void qc.invalidateQueries({ queryKey: keys.jira })} />}
      <ErrorNote error={error} />
      <ul className="grid grid-cols-2 gap-2 md:grid-cols-3">
        {values.map((v, n) => (
          <li key={n} className="flex items-center gap-1">
            <Input
              aria-label={`Driver ${n + 1}`}
              className="h-7 text-sm"
              value={v}
              onChange={(e) => setValues(values.map((x, i) => (i === n ? e.target.value : x)))}
            />
            <Button size="icon" variant="ghost" aria-label={`Remove ${v || 'driver'}`} onClick={() => setValues(values.filter((_, i) => i !== n))}>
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
          <Button
            key={u.value}
            size="sm"
            variant="outline"
            className={cn('border-amber-400 text-amber-800')}
            onClick={() => setValues([...values, u.value])}
            title={`${u.ticket_count} stored tickets use this value`}
          >
            <PlusIcon /> {u.value} ({u.ticket_count})
          </Button>
        ))}
      </div>
      {current && <ReviewPanel preview={current} />}
    </section>
  )
}

function ImportHistory() {
  const imports = useJiraImports()
  if (!imports.data?.length) return null
  return (
    <section aria-label="Import history" className="space-y-1">
      <h3 className="text-sm font-semibold">Recent imports</h3>
      <Table>
        <TableHeader>
          <TableRow>
            <TableHead>When</TableHead>
            <TableHead>File</TableHead>
            <TableHead className="text-right">Tickets</TableHead>
            <TableHead className="text-right">New</TableHead>
            <TableHead className="text-right">Updated</TableHead>
            <TableHead className="text-right">Unattributed</TableHead>
            <TableHead>By</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {imports.data.map((i) => (
            <TableRow key={i.import_id}>
              <TableCell className="text-xs tabular-nums">{when(i.imported_at)}</TableCell>
              <TableCell className="text-xs">{i.report.filename}</TableCell>
              <TableCell className="text-right text-xs tabular-nums">{i.report.ticket_count}</TableCell>
              <TableCell className="text-right text-xs tabular-nums">{i.report.new_count}</TableCell>
              <TableCell className="text-right text-xs tabular-nums">{i.report.updated_count}</TableCell>
              <TableCell className="text-right text-xs tabular-nums">{i.report.unattributed.length}</TableCell>
              <TableCell className="text-xs">{i.created_by}</TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </section>
  )
}
