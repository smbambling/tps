import { CopyIcon, UploadIcon } from 'lucide-react'
import { Fragment, useState, type ReactNode } from 'react'
import { Link } from 'react-router'
import { toast } from 'sonner'

import { ApiError } from '@/api/client'
import { previewJiraImport, useJiraGuide, useJiraImport, useJiraImports, useJiraStatus } from '@/api/queries'
import type {
  JiraComponentNeed,
  JiraFieldNeed,
  JiraFileReport,
  JiraGuide,
  JiraImportReport,
  JiraQuery,
  JiraSeen,
  JiraUploadBatch,
  UnattributedTicket,
  UnknownDriver,
} from '@/api/types'
import { ErrorNote } from '@/components/inventory/editFlow'
import { FilesPicker } from '@/components/page/FilePicker'
import { PageHeader } from '@/components/page/Page'
import { LoadFailed, SkeletonBlock } from '@/components/page/States'
import { Abbr } from '@/components/report/Abbr'
import { termHref } from '@/components/report/terms'
import { Button } from '@/components/ui/button'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { formatDateTime } from '@/lib/format'
import { MISSING_DATA, platformHref, serviceHref } from '@/lib/routes'

const REASON = { no_components: 'No component', no_matching_component: 'Component not in inventory' }

/**
 * Jira import (D-50), in task order: what Jira must have and the setup check, the checks to
 * run before exporting, the exports, then the upload. TPS never connects to Jira (O-1): every
 * query is built by the backend from TPS data, and the user runs it in Jira.
 */
export function JiraPage() {
  const status = useJiraStatus()
  const guide = useJiraGuide()
  return (
    <div className="max-w-5xl space-y-6">
      <PageHeader
        title="Jira import"
        description="Set Jira up the way TPS reads it, export completed tickets, then upload the files. Tickets already imported are updated, not counted twice."
      />
      {status.data && (
        <p className="text-sm text-text-muted">
          <span className="font-mono text-text tabular-nums">{status.data.ticket_count}</span> tickets stored.
        </p>
      )}
      {guide.isPending && <SkeletonBlock lines={6} />}
      {guide.error && <LoadFailed what="the Jira setup" error={guide.error} onRetry={() => void guide.refetch()} />}
      {guide.data && (
        <>
          <JiraSetup guide={guide.data} />
          <BeforeExport guide={guide.data} />
          <Export guide={guide.data} />
        </>
      )}
      <Step n={4} id="upload" title={<>Upload <Abbr id="csv" /> files</>} label="Upload CSV files">
        <ImportSection />
      </Step>
      {status.data && <StoredTickets unattributed={status.data.unattributed} />}
      <ImportHistory />
    </div>
  )
}

function Step({
  n,
  id,
  title,
  label,
  children,
}: {
  n: number
  id: string
  title: ReactNode
  label: string
  children: ReactNode
}) {
  return (
    <section aria-label={label} id={id} className="scroll-mt-6 space-y-4 rounded-lg border bg-surface p-4">
      <h2 className="flex items-baseline gap-2 text-base font-semibold">
        <span className="font-mono text-text-muted tabular-nums" aria-hidden>
          {n}
        </span>
        {title}
      </h2>
      {children}
    </section>
  )
}

const Mono = ({ children }: { children: ReactNode }) => <span className="font-mono text-[13px]">{children}</span>

function NoProjects() {
  return (
    <p className="text-sm text-text-muted">
      Add your Jira project keys to get the queries.{' '}
      <Link to="/settings#jira-projects" className="text-primary underline underline-offset-4">
        Set Jira projects in Settings
      </Link>
    </p>
  )
}

function QueryBlock({ query }: { query: JiraQuery }) {
  const copy = () =>
    navigator.clipboard.writeText(query.jql).then(
      () => toast.success('Copied'),
      () => toast.error("Couldn't copy the query"),
    )
  return (
    <div className="space-y-1">
      <div className="flex items-center justify-between gap-3">
        <h4 className="text-sm font-medium">{query.title}</h4>
        <Button size="sm" variant="outline" aria-label={`Copy query: ${query.title}`} onClick={() => void copy()}>
          <CopyIcon /> Copy query
        </Button>
      </div>
      <pre
        aria-label={`${query.title} query`}
        className="rounded-md border bg-surface-muted px-3 py-2 font-mono text-xs break-words whitespace-pre-wrap"
      >
        {query.jql}
      </pre>
    </div>
  )
}

function Queries({ queries, projects }: { queries: JiraQuery[]; projects: number }) {
  if (projects === 0) return <NoProjects />
  return (
    <div className="space-y-3">
      {queries.map((q) => (
        <QueryBlock key={q.query_id} query={q} />
      ))}
    </div>
  )
}

function Seen({ seen }: { seen: JiraSeen[] }) {
  if (seen.length === 0) return <span className="text-text-muted">Not yet</span>
  return (
    <span className="font-mono text-xs tabular-nums">
      {seen.map((s, i) => (
        <Fragment key={s.project}>
          {i > 0 && ', '}
          <span className="whitespace-nowrap">{s.project}</span>{' '}
          <span className="whitespace-nowrap">{s.last_seen ?? '(no date)'}</span>
        </Fragment>
      ))}
    </span>
  )
}

function NotSeen({ projects }: { projects: string[] }) {
  return projects.length ? (
    <span className="font-mono text-xs">{projects.join(', ')}</span>
  ) : (
    <span className="text-text-muted">None</span>
  )
}

function JiraSetup({ guide }: { guide: JiraGuide }) {
  const projects = guide.projects.map((p) => p.key)
  return (
    <Step n={1} id="setup" title="Jira setup" label="Jira setup">
      <p className="max-w-[72ch] text-sm">
        Jira needs one component per platform and service, named exactly as below, and the three fields with these names,
        types and values. Jira components are per project, so each component and each field context must cover every
        project{projects.length ? <> (<Mono>{projects.join(', ')}</Mono>)</> : null}. A ticket tagged with a service and
        its host platform's component counts for that instance.
      </p>
      <ComponentsTable components={guide.components} />
      <p className="text-xs text-text-muted">
        Seen in: the projects of imported tickets that carry the value, with the last resolved date. It shows use, not
        that the value exists in Jira.
      </p>
      <FieldsTable fields={guide.fields} />
      <div className="space-y-2">
        <h3 className="text-sm font-semibold">Setup check</h3>
        <p className="max-w-[72ch] text-sm text-text-muted">
          Run each query in the issue search (Advanced). Jira rejects a value that exists in no project and names it in
          the error: fix it in Jira, then run the query again until it runs without an error. A clean run means each name
          exists in at least one project; a gap in one project shows only under Not seen in.
        </p>
        <Queries queries={guide.setup_queries} projects={projects.length} />
      </div>
    </Step>
  )
}

function ComponentsTable({ components }: { components: JiraComponentNeed[] }) {
  if (components.length === 0) return <p className="text-sm text-text-muted">No platforms or services yet.</p>
  return (
    <div className="@container">
      <Table aria-label="Components" className="table-fixed">
        <TableHeader>
          <TableRow>
            <TableHead className="w-[28%] @max-xl:w-[30%]">Record</TableHead>
            <TableHead className="w-20 @max-xl:hidden">Kind</TableHead>
            <TableHead className="w-[22%] @max-xl:w-[24%]">Jira component</TableHead>
            <TableHead>Seen in</TableHead>
            <TableHead className="w-28 @max-xl:w-[20%]">Not seen in</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {components.map((c) => (
            <TableRow key={`${c.record_type}:${c.record_id}`}>
              <TableCell className="truncate">
                <Link
                  className="hover:underline"
                  to={c.record_type === 'platform' ? platformHref(c.record_id) : serviceHref(c.record_id)}
                >
                  {c.display_name}
                </Link>
              </TableCell>
              <TableCell className="text-xs capitalize @max-xl:hidden">{c.record_type}</TableCell>
              <TableCell className="truncate">
                {c.jira_component ? (
                  <Mono>{c.jira_component}</Mono>
                ) : (
                  <Link to={MISSING_DATA} className="text-xs text-primary underline underline-offset-4">
                    None, see Missing data
                  </Link>
                )}
              </TableCell>
              <TableCell className="py-2 text-xs whitespace-normal">{c.jira_component && <Seen seen={c.seen} />}</TableCell>
              <TableCell className="py-2 text-xs whitespace-normal">{c.jira_component && <NotSeen projects={c.not_seen_in} />}</TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
      <p className="mt-1 hidden text-xs text-text-muted @max-xl:block">Kind hidden to fit</p>
    </div>
  )
}

function FieldsTable({ fields }: { fields: JiraFieldNeed[] }) {
  return (
    <div className="space-y-3">
      <Table aria-label="Fields" className="table-fixed">
        <TableHeader>
          <TableRow>
            <TableHead className="w-[34%]">Field</TableHead>
            <TableHead className="w-[26%]">Type</TableHead>
            <TableHead>Values</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {fields.map((f) => (
            <TableRow key={f.field}>
              <TableCell className="truncate font-medium">{f.name}</TableCell>
              <TableCell className="truncate text-xs">{f.field_type}</TableCell>
              <TableCell className="truncate text-xs">
                {f.field === 'implementors' ? (
                  'People who worked on the ticket'
                ) : f.field === 'drivers' ? (
                  <>
                    {f.values.length} values, below.{' '}
                    <Link to="/settings#jira-drivers" className="text-primary underline underline-offset-4">
                      Edit in Settings
                    </Link>
                  </>
                ) : (
                  f.values.map((v) => v.value).join(', ')
                )}
              </TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
      {fields
        .filter((f) => f.field === 'drivers' && f.values.length > 0)
        .map((f) => (
          <Table key={f.field} aria-label={`${f.name} values`} className="table-fixed">
            <TableHeader>
              <TableRow>
                <TableHead className="w-[34%]">{f.name} value</TableHead>
                <TableHead>Seen in</TableHead>
                <TableHead className="w-28">Not seen in</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {f.values.map((v) => (
                <TableRow key={v.value}>
                  <TableCell className="truncate">{v.value}</TableCell>
                  <TableCell className="truncate text-xs">
                    <Seen seen={v.seen} />
                  </TableCell>
                  <TableCell className="truncate text-xs">
                    <NotSeen projects={v.not_seen_in} />
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        ))}
    </div>
  )
}

function BeforeExport({ guide }: { guide: JiraGuide }) {
  return (
    <Step n={2} id="before-export" title="Before you export" label="Before you export">
      <p className="max-w-[72ch] text-sm text-text-muted">
        Done tickets in the export window that TPS would miscount. Each query should return no tickets; fix any it
        returns in Jira. Run the setup check first: a component Jira doesn't have makes the last query fail.
      </p>
      <Queries queries={guide.quality_queries} projects={guide.projects.length} />
    </Step>
  )
}

function Export({ guide }: { guide: JiraGuide }) {
  return (
    <Step n={3} id="export" title="Export" label="Export">
      <p className="max-w-[72ch] text-sm text-text-muted">
        One query per calendar quarter of the 12 months Completed work by month counts, so each export stays under Data Center's
        default 1,000-row limit. If one hits the limit, split it at a month.
      </p>
      <ol className="max-w-[72ch] list-decimal space-y-1 pl-5 text-sm">
        <li>Run the query in the issue search, list view.</li>
        <li>
          Set the columns to <span className="font-medium">{guide.export_columns.join(', ')}</span>.
        </li>
        <li>
          Choose Export, then <Abbr id="csv" /> (Current fields). TPS doesn't need summaries or descriptions.
        </li>
        <li>Upload every file together below.</li>
      </ol>
      <Queries queries={guide.export_queries} projects={guide.projects.length} />
      <p className="text-xs text-text-muted">
        Queries are written in <Link to={termHref('jql')} className="underline underline-offset-4"><Abbr id="jql" /></Link>{' '}
        for the assessment date {guide.assessment_date}.
      </p>
    </Step>
  )
}

function ImportSection() {
  const [files, setFiles] = useState<File[]>([])
  const [upload, setUpload] = useState<JiraUploadBatch | null>(null)
  const [report, setReport] = useState<JiraImportReport | null>(null)
  const [error, setError] = useState<ApiError | null>(null)
  const [busy, setBusy] = useState(false)
  const run = useJiraImport()

  const choose = async (next: File[]) => {
    setFiles(next)
    setReport(null)
    setError(null)
    run.reset()
    if (next.length === 0) return setUpload(null)
    const body = { files: await Promise.all(next.map(async (f) => ({ filename: f.name, content: await f.text() }))) }
    setUpload(body)
    setBusy(true)
    try {
      setReport(await previewJiraImport(body))
    } catch (e) {
      setError(e instanceof ApiError ? e : new ApiError(0, String(e)))
    } finally {
      setBusy(false)
    }
  }

  const canImport = !!report && report.files.every((f) => f.file_errors.length === 0) && report.ticket_count > 0

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-start gap-3">
        <div className="min-w-80 flex-1">
          <FilesPicker
            label="Jira CSV exports"
            accept=".csv,text/csv"
            files={files}
            onChange={(f) => void choose(f)}
            disabled={run.isPending}
          />
        </div>
        <Button
          disabled={!canImport || run.isPending}
          className="mt-4"
          onClick={() =>
            upload &&
            run.mutate(upload, {
              onSuccess: (r) => {
                toast.success(`Imported ${r.report.ticket_count} tickets`)
                setReport(null)
                setUpload(null)
                setFiles([])
              },
            })
          }
        >
          <UploadIcon /> {run.isPending ? 'Importing…' : 'Import'}
        </Button>
      </div>
      {busy && <p className="text-xs text-text-muted">Checking the files…</p>}
      {files.length === 0 && !busy && (
        <p className="text-xs text-text-muted">
          Choose every export at once. You'll see what they contain before anything is imported.
        </p>
      )}
      <ErrorNote error={error ?? (run.error instanceof ApiError ? run.error : null)} />
      {report && <ImportReport report={report} />}
    </div>
  )
}

function FileReport({ file, several }: { file: JiraFileReport; several: boolean }) {
  return (
    <li className="space-y-1">
      {several && (
        <p className="text-sm">
          <Mono>{file.filename}</Mono>{' '}
          <span className="text-text-muted tabular-nums">
            {file.row_count} rows, {file.ticket_count} tickets
          </span>
        </p>
      )}
      {file.file_errors.length > 0 && (
        <ul role="alert" aria-label={`Errors in ${file.filename}`} className="space-y-1 text-sm text-error">
          {file.file_errors.map((e) => (
            <li key={e}>
              {several ? `${file.filename}: ` : ''}
              {e}
            </li>
          ))}
        </ul>
      )}
      {file.issues.length > 0 && (
        <ul aria-label={`Row warnings in ${file.filename}`} className="max-h-40 space-y-0.5 overflow-y-auto text-xs">
          {file.issues.map((i, n) => (
            <li key={n} className={i.severity === 'error' ? 'text-error' : 'text-warning'}>
              {several ? `${file.filename}, ` : ''}
              {i.row > 0 ? `row ${i.row}` : 'file'}
              {i.key ? ` (${i.key})` : ''}: {i.message}
            </li>
          ))}
        </ul>
      )}
    </li>
  )
}

function ImportReport({ report }: { report: JiraImportReport }) {
  const several = report.files.length > 1
  return (
    <div className="space-y-3" aria-label="Import preview">
      <p className="text-sm tabular-nums">
        {several ? `${report.files.length} files, ` : ''}
        {report.row_count} rows, {report.ticket_count} tickets: {report.new_count} new, {report.updated_count} updated,{' '}
        {report.unchanged_count} unchanged
      </p>
      <ul className="space-y-2">
        {report.files.map((f) => (
          <FileReport key={f.filename} file={f} several={several} />
        ))}
      </ul>
      {report.unknown_drivers.length > 0 && <UnknownDrivers items={report.unknown_drivers} />}
      {report.unattributed.length > 0 && (
        <UnattributedTable
          items={report.unattributed}
          caption="Tickets TPS can't link to a service or platform (imported, but not counted anywhere)"
        />
      )}
    </div>
  )
}

function UnknownDrivers({ items }: { items: UnknownDriver[] }) {
  return (
    <p className="text-xs text-warning">
      Drivers not in your list (imported anyway): {items.map((d) => `${d.value} (${d.ticket_count})`).join(', ')}.{' '}
      <Link to="/settings#jira-drivers" className="text-primary underline underline-offset-4">
        Manage drivers in Settings
      </Link>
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
                <TableCell className="font-mono text-xs">{u.components.join(', ') || 'None'}</TableCell>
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
        caption="Stored tickets not linked to a service or platform yet (add the component to a record to count them)"
      />
    </section>
  )
}

function ImportHistory() {
  const imports = useJiraImports()
  if (!imports.data?.length) return null
  return (
    <section aria-label="Import history" className="space-y-1">
      <h3 className="text-sm font-semibold">Recent imports</h3>
      <Table className="table-fixed">
        <TableHeader>
          <TableRow>
            <TableHead className="w-36">When</TableHead>
            <TableHead>Files</TableHead>
            <TableHead className="w-20 text-right">Tickets</TableHead>
            <TableHead className="w-16 text-right">New</TableHead>
            <TableHead className="w-20 text-right">Updated</TableHead>
            <TableHead className="w-28 text-right">Unattributed</TableHead>
            <TableHead className="w-24">By</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {imports.data.map((i) => (
            <TableRow key={i.import_id}>
              <TableCell className="text-xs tabular-nums">{formatDateTime(i.imported_at)}</TableCell>
              <TableCell className="truncate text-xs">{i.report.files.map((f) => f.filename).join(', ')}</TableCell>
              <TableCell className="text-right text-xs tabular-nums">{i.report.ticket_count}</TableCell>
              <TableCell className="text-right text-xs tabular-nums">{i.report.new_count}</TableCell>
              <TableCell className="text-right text-xs tabular-nums">{i.report.updated_count}</TableCell>
              <TableCell className="text-right text-xs tabular-nums">{i.report.unattributed.length}</TableCell>
              <TableCell className="truncate text-xs">{i.created_by}</TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </section>
  )
}
