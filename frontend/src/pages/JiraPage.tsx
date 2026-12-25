import { UploadIcon } from 'lucide-react'
import { useState } from 'react'
import { Link } from 'react-router'
import { toast } from 'sonner'

import { ApiError } from '@/api/client'
import { previewJiraImport, useJiraImport, useJiraImports, useJiraStatus } from '@/api/queries'
import type { JiraImportReport, JiraUpload, UnattributedTicket, UnknownDriver } from '@/api/types'
import { ErrorNote } from '@/components/inventory/editFlow'
import { PageHeader } from '@/components/page/Page'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { formatDateTime } from '@/lib/format'

const REASON = { no_components: 'No component', no_matching_component: 'No matching component' }

export function JiraPage() {
  const status = useJiraStatus()
  return (
    <div className="max-w-5xl space-y-6">
      <PageHeader
        title="Jira import"
        description={
          <>
            Upload a CSV export of completed tickets. Importing the same ticket again updates it, so overlapping exports
            never double-count.{status.data && ` ${status.data.ticket_count} tickets stored.`}
          </>
        }
      />
      <ImportSection />
      {status.data && <StoredTickets unattributed={status.data.unattributed} />}
      {(status.data?.unknown_drivers.length ?? 0) > 0 && (
        <p className="text-sm text-warning">
          Stored tickets use drivers that aren't in the list:{' '}
          {status.data!.unknown_drivers.map((d) => `${d.value} (${d.ticket_count})`).join(', ')}.{' '}
          <Link to="/settings" className="underline underline-offset-4">
            Manage drivers in Settings
          </Link>
        </p>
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
        {busy && <span className="text-xs text-text-muted">Reading…</span>}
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
        <ul role="alert" className="space-y-1 text-sm text-error">
          {report.file_errors.map((e) => (
            <li key={e}>{e}</li>
          ))}
        </ul>
      )}
      <p className="text-sm tabular-nums">
        {report.filename}: {report.row_count} rows → {report.ticket_count} tickets: {report.new_count} new,{" "}
        {report.updated_count} updated, {report.unchanged_count} unchanged
      </p>
      {report.issues.length > 0 && (
        <ul aria-label="Row warnings" className="max-h-40 space-y-0.5 overflow-y-auto text-xs">
          {report.issues.map((i, n) => (
            <li key={n} className={i.severity === 'error' ? 'text-error' : 'text-warning'}>
              {i.row > 0 ? `Row ${i.row}` : 'File'}
              {i.key ? ` (${i.key})` : ''}: {i.message}
            </li>
          ))}
        </ul>
      )}
      {report.unknown_drivers.length > 0 && <UnknownDrivers items={report.unknown_drivers} />}
      {report.unattributed.length > 0 && (
        <UnattributedTable
          items={report.unattributed}
          caption="Rows TPS can't attribute (imported, but counted nowhere)"
        />
      )}
    </div>
  )
}

function UnknownDrivers({ items }: { items: UnknownDriver[] }) {
  return (
    <p className="text-xs text-warning">
      Drivers not in the list (imported anyway): {items.map((d) => `${d.value} (${d.ticket_count})`).join(', ')}
    </p>
  )
}

function UnattributedTable({ items, caption }: { items: UnattributedTicket[]; caption: string }) {
  return (
    <div className="space-y-1">
      <h4 className="text-xs font-medium">
        {caption} <span className="font-mono text-text-muted">{items.length}</span>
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
      <UnattributedTable items={unattributed} caption="Stored tickets no service or platform component matches today" />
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
              <TableCell className="text-xs tabular-nums">{formatDateTime(i.imported_at)}</TableCell>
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
