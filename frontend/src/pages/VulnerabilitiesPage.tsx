import { ExternalLinkIcon, LinkIcon, ShieldAlertIcon } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Link } from 'react-router'
import { toast } from 'sonner'

import { useRefreshVulnerabilities, useVulnerabilities } from '@/api/queries'
import type {
  NotCheckedRow,
  ProductReadResult,
  Severity,
  VulnerabilitiesView,
  VulnerabilityRecord,
  VulnerabilityRow,
  VulnerabilityRun,
} from '@/api/types'
import { CellTip, NameLink } from '@/components/page/CellTip'
import { LinkButton } from '@/components/page/LinkButton'
import { PageHeader, SearchInput, Toolbar } from '@/components/page/Page'
import { EmptyNoMatches, EmptyNothing, LoadFailed, SkeletonTable } from '@/components/page/States'
import { Abbr } from '@/components/report/Abbr'
import { ColumnHeader } from '@/components/report/badges'
import { ExpandButton } from '@/components/report/controls'
import { StatusBadge, StatusIcon, type StatusTone } from '@/components/report/Status'
import { TOOLTIPS } from '@/components/report/tooltips'
import { ActiveFilters, BulkBar, FilterChip, IconAction, type ActiveFilter } from '@/components/table/toolkit'
import { Button } from '@/components/ui/button'
import { Checkbox } from '@/components/ui/checkbox'
import { Sheet, SheetContent } from '@/components/ui/sheet'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { useExpandedRows, usePreservedScroll, usePreservedViewState } from '@/hooks/usePreservedViewState'
import { formatDate, formatDateTime, plural } from '@/lib/format'
import { catalogEditHref, productHref } from '@/lib/routes'
import { cn } from '@/lib/utils'

// Presentation only: the backend picks the score, the severity, the counts and the order
// (domain/vulnerabilities.py, D-89).
const SEVERITY: Record<Severity, { word: string; tone: StatusTone }> = {
  critical: { word: 'Critical', tone: 'error' },
  high: { word: 'High', tone: 'warning' },
  medium: { word: 'Medium', tone: 'neutral' },
  low: { word: 'Low', tone: 'neutral' },
}

const DEFAULTS = { q: '', exploited: '', critical: '', open: '' }
const COLUMNS = 9
// Narrow widths (DESIGN §10, no horizontal scrolling): secondary columns hide; each value
// stays in a hover or the expanded row.
const LG = 'hidden lg:table-cell'
const XL = 'hidden xl:table-cell'

/** "2 services, 1 platform" with the names in the hover. */
function RunsOn({ services, platforms }: { services: string[]; platforms: string[] }) {
  const parts = [
    services.length > 0 && plural(services.length, 'service'),
    platforms.length > 0 && plural(platforms.length, 'platform'),
  ].filter((x): x is string => !!x)
  const names = [...services, ...platforms].join(', ')
  return (
    <CellTip text={names}>
      <span className="font-mono text-xs">{parts.join(', ')}</span>
    </CellTip>
  )
}

function SeverityBadge({ severity, score }: { severity: Severity | null; score: number | null }) {
  if (!severity || score === null) return <span className="text-text-muted">—</span>
  const s = SEVERITY[severity]
  return (
    <span className="inline-flex items-center gap-1.5">
      <StatusBadge tone={s.tone} word={s.word} label={`${s.word} ${score.toFixed(1)}`} />
      <span aria-hidden className="font-mono text-xs tabular-nums">
        {score.toFixed(1)}
      </span>
    </span>
  )
}

function LastRead({ row }: { row: VulnerabilityRow }) {
  if (row.failed) {
    const before = row.read_at ? ` Kept from the read of ${formatDateTime(row.read_at)}.` : ''
    return (
      <CellTip text={`${row.failed}.${before}`} inline>
        <span className="inline-flex items-center gap-1 text-xs">
          <StatusIcon tone="error" /> Failed
        </span>
      </CellTip>
    )
  }
  if (!row.read_at) return <span className="text-xs text-text-muted">Not read yet</span>
  return <span className="font-mono text-xs">{formatDateTime(row.read_at)}</span>
}

/** The run in progress: N of M products, the one being read, and why it takes minutes. */
function Progress({ run }: { run: VulnerabilityRun }) {
  const share = run.total > 0 ? Math.round((run.done / run.total) * 100) : 0
  return (
    <div role="status" className="space-y-2 rounded-lg border bg-surface p-3 text-sm">
      <p>
        Reading NVD: <span className="font-mono tabular-nums">{run.done}</span> of{' '}
        <span className="font-mono tabular-nums">{plural(run.total, 'product')}</span>
        {run.current && <span className="text-text-muted">, now {run.current}</span>}
      </p>
      <div
        className="h-1.5 overflow-hidden rounded-sm bg-border"
        role="progressbar"
        aria-label="Products read"
        aria-valuemin={0}
        aria-valuemax={run.total}
        aria-valuenow={run.done}
      >
        <div className="h-full bg-primary" style={{ width: `${share}%` }} />
      </div>
      <p className="text-xs text-text-muted">
        NVD allows 5 requests in 30 seconds without a key, so a refresh takes a few minutes. Products already read show
        their new CVEs.
      </p>
    </div>
  )
}

/** Vulnerabilities (D-89): known CVEs for the software that runs, one row per product. */
export function VulnerabilitiesPage() {
  const [state, update] = usePreservedViewState('vulnerabilities', DEFAULTS)
  const [open, toggle] = useExpandedRows(state, update)
  const [search, setSearch] = useState(state.q)
  const refresh = useRefreshVulnerabilities()
  const q = useVulnerabilities(
    { q: state.q || undefined, exploited: state.exploited === '1', critical: state.critical === '1' },
    { polling: refresh.isPending },
  )
  const [picked, setPicked] = useState<Set<string>>(new Set())
  const [drawer, setDrawer] = useState(false)
  usePreservedScroll('vulnerabilities', q.isSuccess)

  useEffect(() => {
    if (search === state.q) return
    const t = setTimeout(() => update({ q: search }), 250)
    return () => clearTimeout(t)
  }, [search, state.q, update])

  const data = q.data
  const run = data?.run ?? null
  const running = refresh.isPending || run?.status === 'running'
  const rows = data?.rows ?? []
  const selected = rows.filter((r) => picked.has(r.product_id))

  const start = (ids?: string[]) =>
    refresh.mutate(ids, {
      onSuccess: (r) => {
        const read = r.results.filter((x) => x.status !== 'not_mapped').length
        const text = `Vulnerabilities read for ${plural(read, 'product')}`
        if (r.failed_count > 0) toast.warning(`${text}; ${r.failed_count} failed`, { description: 'Last refresh lists each failure.' })
        else toast.success(text)
      },
      onError: (e) => toast.error(`Refresh failed: ${e.message}`),
    })

  const clear = () => {
    setSearch('')
    update({ q: '', exploited: '', critical: '' })
  }
  const filters: ActiveFilter[] = []
  if (state.q)
    filters.push({
      key: 'q',
      label: `Search: ${state.q}`,
      onRemove: () => {
        setSearch('')
        update({ q: '' })
      },
    })
  if (state.exploited === '1') filters.push({ key: 'exploited', label: 'Exploited', onRemove: () => update({ exploited: '' }) })
  if (state.critical === '1') filters.push({ key: 'critical', label: 'Critical', onRemove: () => update({ critical: '' }) })

  const onPick = (id: string, on: boolean) =>
    setPicked((prev) => {
      const next = new Set(prev)
      if (on) next.add(id)
      else next.delete(id)
      return next
    })
  const allPicked = rows.length > 0 && selected.length === rows.length

  return (
    <div className="space-y-4">
      <PageHeader
        title="Vulnerabilities"
        description={data && <SourceLine data={data} />}
        actions={
          <Button size="sm" disabled={running} onClick={() => start()}>
            <ShieldAlertIcon className={cn(running && 'animate-pulse')} />
            {running ? 'Refreshing' : 'Refresh vulnerabilities'}
          </Button>
        }
      />
      {run?.status === 'running' && <Progress run={run} />}
      <Toolbar>
        <SearchInput
          label="Search vulnerabilities"
          placeholder="Search by product, CVE or where it runs"
          value={search}
          onChange={setSearch}
          className="w-80"
        />
        <FilterChip
          active={state.exploited === '1'}
          count={data?.exploited_rows}
          onClick={() => update({ exploited: state.exploited === '1' ? '' : '1' })}
        >
          Exploited
        </FilterChip>
        <FilterChip
          active={state.critical === '1'}
          count={data?.critical_rows}
          onClick={() => update({ critical: state.critical === '1' ? '' : '1' })}
        >
          Critical
        </FilterChip>
        <span className="ml-auto">
          <RunButton run={run} onOpen={() => setDrawer(true)} />
        </span>
      </Toolbar>
      <ActiveFilters filters={filters} onClearAll={clear} />
      <BulkBar
        selected={selected.length}
        matching={rows.length}
        onSelectAll={() => setPicked(new Set(rows.map((r) => r.product_id)))}
        onClear={() => setPicked(new Set())}
      >
        <Button size="sm" variant="outline" disabled={running} onClick={() => start(selected.map((r) => r.product_id))}>
          <ShieldAlertIcon />
          {running ? 'Refreshing' : 'Refresh vulnerabilities'}
        </Button>
      </BulkBar>
      {!data ? (
        q.error ? (
          <LoadFailed what="vulnerabilities" error={q.error} onRetry={() => void q.refetch()} />
        ) : (
          <SkeletonTable columns={COLUMNS} />
        )
      ) : data.in_scope === 0 ? (
        <EmptyNothing
          title="No software runs anywhere yet"
          action={
            <LinkButton size="sm" to="/inventory">
              Open Inventory
            </LinkButton>
          }
        >
          Vulnerabilities are read for software a platform or service runs. Record an installation first.
        </EmptyNothing>
      ) : (
        <>
          {data.mapped_count === 0 ? (
            <EmptyNothing title="No product is mapped to NVD yet">
              Set Vulnerabilities from (NVD) on a product&apos;s Sources tab, starting with those under Not checked, then
              Refresh vulnerabilities.
            </EmptyNothing>
          ) : rows.length === 0 ? (
            <EmptyNoMatches onClear={clear} />
          ) : (
            <Table aria-label="Vulnerabilities by product">
              <TableHeader>
                <TableRow className="hover:bg-transparent">
                  <TableHead className="w-8 pr-0">
                    <Checkbox
                      aria-label="Select all products"
                      checked={allPicked}
                      onCheckedChange={(c) => setPicked(c ? new Set(rows.map((r) => r.product_id)) : new Set())}
                    />
                  </TableHead>
                  <TableHead className="w-8 pr-0" />
                  <TableHead>Product</TableHead>
                  <TableHead className={LG}>
                    <ColumnHeader tip={TOOLTIPS.vulnRunsOn}>Runs on</ColumnHeader>
                  </TableHead>
                  <TableHead>
                    <ColumnHeader tip={TOOLTIPS.vulnAdvisories}>Advisories</ColumnHeader>
                  </TableHead>
                  <TableHead>
                    <ColumnHeader tip={TOOLTIPS.vulnHighest}>Highest</ColumnHeader>
                  </TableHead>
                  <TableHead>
                    <ColumnHeader tip={TOOLTIPS.vulnExploited}>Exploited</ColumnHeader>
                  </TableHead>
                  <TableHead className={LG}>
                    <ColumnHeader tip={TOOLTIPS.vulnNewest}>Newest</ColumnHeader>
                  </TableHead>
                  <TableHead>
                    <ColumnHeader tip={TOOLTIPS.vulnLastRead}>Last read</ColumnHeader>
                  </TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {rows.map((r) => (
                  <ProductRows
                    key={r.product_id}
                    row={r}
                    open={open.has(r.product_id)}
                    onToggle={() => toggle(r.product_id)}
                    picked={picked.has(r.product_id)}
                    onPick={(on) => onPick(r.product_id, on)}
                    data={data}
                  />
                ))}
              </TableBody>
            </Table>
          )}
          {data.not_checked.length > 0 && <NotChecked items={data.not_checked} />}
        </>
      )}
      <RunDrawer run={run} open={drawer} onOpenChange={setDrawer} />
    </div>
  )
}

/** The muted line under the title: the window, the floor and the sources, from the backend. */
function SourceLine({ data }: { data: VulnerabilitiesView }) {
  return (
    <>
      <Abbr id="cve" />s from <Abbr id="nvd" /> published in the last {data.window_months} months and rated{' '}
      {SEVERITY[data.floor].word} or above, plus any in CISA&apos;s <Abbr id="kev" /> catalog, with FIRST&apos;s{' '}
      <Abbr id="epss" />. Per product, not per version you run.
    </>
  )
}

function ProductRows({
  row: r,
  open,
  onToggle,
  picked,
  onPick,
  data,
}: {
  row: VulnerabilityRow
  open: boolean
  onToggle: () => void
  picked: boolean
  onPick: (on: boolean) => void
  data: VulnerabilitiesView
}) {
  return (
    <>
      <TableRow data-state={picked ? 'selected' : undefined}>
        <TableCell className="pr-0">
          <Checkbox aria-label={`Select ${r.display_name}`} checked={picked} onCheckedChange={(c) => onPick(c === true)} />
        </TableCell>
        <TableCell className="pr-0">
          <ExpandButton open={open} onToggle={onToggle} label={r.display_name} />
        </TableCell>
        <TableCell className="font-medium">
          <NameLink to={productHref(r.product_id)}>{r.display_name}</NameLink>
        </TableCell>
        <TableCell className={LG}>
          <RunsOn services={r.services} platforms={r.platforms} />
        </TableCell>
        <TableCell>
          <span className="flex items-center gap-2 whitespace-nowrap">
            <span className="font-mono text-xs tabular-nums">{r.read_at ? r.advisory_count : '—'}</span>
            {r.not_yet_scored > 0 && (
              <CellTip text={`${r.not_yet_scored} not yet scored`} inline>
                <span className="text-xs text-text-muted">
                  +{r.not_yet_scored}
                  <span className="hidden xl:inline"> not yet scored</span>
                </span>
              </CellTip>
            )}
          </span>
        </TableCell>
        <TableCell>
          <SeverityBadge severity={r.highest_severity} score={r.highest_score} />
        </TableCell>
        <TableCell className={cn('font-mono text-xs tabular-nums', r.exploited_count === 0 && 'text-text-muted')}>
          {r.read_at ? r.exploited_count : '—'}
        </TableCell>
        <TableCell className={cn(LG, 'font-mono text-xs')}>{formatDate(r.newest)}</TableCell>
        <TableCell>
          <LastRead row={r} />
        </TableCell>
      </TableRow>
      {open && (
        <TableRow className="bg-surface-muted hover:bg-surface-muted">
          <TableCell colSpan={COLUMNS} className="p-3">
            <CveTable row={r} data={data} />
          </TableCell>
        </TableRow>
      )}
    </>
  )
}

function CveTable({ row: r, data }: { row: VulnerabilityRow; data: VulnerabilitiesView }) {
  const cpeLine = (
    <p className="mb-2 flex flex-wrap items-center gap-x-2 text-xs text-text-muted">
      <span>
        Read for <Abbr id="cpe" /> <span className="font-mono text-text">{r.cpe}</span>
      </span>
      <Link to={catalogEditHref(r.product_id, 'sources')} className="text-primary hover:underline">
        Change
      </Link>
    </p>
  )
  if (!r.read_at)
    return (
      <>
        {cpeLine}
        <p className="text-sm text-text-muted">Not read yet. Refresh vulnerabilities reads it.</p>
      </>
    )
  if (r.cves.length === 0)
    return (
      <>
        {cpeLine}
        <p className="text-sm text-text-muted">
          Nothing kept: no {SEVERITY[data.floor].word} or Critical CVE published in the last {data.window_months} months,
          and none in KEV.
        </p>
      </>
    )
  return (
    <>
      {cpeLine}
      <table aria-label={`CVEs for ${r.display_name}`} className="w-full table-fixed text-left text-[13px]">
        <thead className="text-xs text-text-muted">
          <tr>
            <th className="w-36 py-1 pr-3 font-medium">
              <Abbr id="cve" />
            </th>
            <th className={cn(LG, 'w-24 py-1 pr-3 font-medium')}>Published</th>
            <th className="w-28 py-1 pr-3 font-medium">Score</th>
            <th className="w-28 py-1 pr-3 font-medium">
              <ColumnHeader tip={TOOLTIPS.vulnExploited} name="Known Exploited Vulnerabilities">
                <Abbr id="kev" />
              </ColumnHeader>
            </th>
            <th className={cn(LG, 'w-20 py-1 pr-3 font-medium')}>
              <ColumnHeader tip={TOOLTIPS.vulnEpss} name="Exploit Prediction Scoring System">
                <Abbr id="epss" />
              </ColumnHeader>
            </th>
            <th className={cn(LG, 'py-1 pr-3 font-medium')}>Description</th>
            <th className={cn(XL, 'w-56 py-1 font-medium')}>
              <ColumnHeader tip={TOOLTIPS.vulnAffected}>Affected</ColumnHeader>
            </th>
          </tr>
        </thead>
        <tbody className="divide-y">
          {r.cves.map((c) => (
            <CveRow key={c.cve_id} cve={c} />
          ))}
        </tbody>
      </table>
    </>
  )
}

function CveRow({ cve: c }: { cve: VulnerabilityRecord }) {
  const affected = c.affected.join('; ')
  return (
    <tr className="align-middle">
      <td className="py-1.5 pr-3">
        <a
          href={c.url}
          target="_blank"
          rel="noreferrer"
          className="inline-flex items-center gap-1 font-mono text-xs text-primary hover:underline"
        >
          {c.cve_id}
          <ExternalLinkIcon aria-hidden className="size-3" />
          <span className="sr-only">(opens NVD)</span>
        </a>
      </td>
      <td className={cn(LG, 'py-1.5 pr-3 font-mono text-xs')}>{formatDate(c.published)}</td>
      <td className="py-1.5 pr-3">
        {c.score ? (
          <CellTip text={`CVSS ${c.score.version}${c.score.source ? ` from ${c.score.source}` : ''}`} inline>
            <SeverityBadge severity={c.severity} score={c.score.score} />
          </CellTip>
        ) : (
          <span className="text-xs text-text-muted">Not yet scored</span>
        )}
      </td>
      <td className="py-1.5 pr-3 text-xs">
        {c.kev ? (
          <CellTip
            text={`Added to CISA's catalog ${c.kev.date_added}${c.kev.due_date ? `, due ${c.kev.due_date}` : ''}${c.kev.ransomware ? '. Known ransomware use' : ''}.`}
            inline
          >
            <span className="inline-flex items-center gap-1 whitespace-nowrap">
              <StatusIcon tone="error" />
              <span className="font-mono">{c.kev.date_added}</span>
            </span>
          </CellTip>
        ) : (
          <span className="text-text-muted">—</span>
        )}
      </td>
      <td className={cn(LG, 'py-1.5 pr-3 font-mono text-xs tabular-nums')}>
        {c.epss ? (
          <CellTip text={`${(c.epss.probability * 100).toFixed(1)}% chance of exploitation in 30 days; higher than ${(c.epss.percentile * 100).toFixed(0)}% of CVEs.`} inline>
            {(c.epss.probability * 100).toFixed(1)}%
          </CellTip>
        ) : (
          <span className="text-text-muted">—</span>
        )}
      </td>
      <td className={cn(LG, 'max-w-0 py-1.5 pr-3')}>
        {c.description ? <CellTip text={c.description}>{c.description}</CellTip> : <span className="text-text-muted">—</span>}
      </td>
      <td className={cn(XL, 'max-w-0 py-1.5 font-mono text-xs')}>
        {affected ? <CellTip text={affected}>{affected}</CellTip> : <span className="text-text-muted">—</span>}
      </td>
    </tr>
  )
}

function NotChecked({ items }: { items: NotCheckedRow[] }) {
  return (
    <section aria-labelledby="not-checked" className="space-y-2">
      <h2 id="not-checked" className="flex items-center gap-2 text-base font-semibold">
        <ColumnHeader tip={TOOLTIPS.vulnNotChecked}>Not checked</ColumnHeader>
        <span className="font-mono text-text-muted tabular-nums">{items.length}</span>
      </h2>
      <Table aria-label="Not checked">
        <TableHeader>
          <TableRow className="hover:bg-transparent">
            <TableHead>Product</TableHead>
            <TableHead>Runs on</TableHead>
            <TableHead className="w-12">
              <span className="sr-only">Actions</span>
            </TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {items.map((n) => (
            <TableRow key={n.product_id}>
              <TableCell className="font-medium">
                <NameLink to={productHref(n.product_id)}>{n.display_name}</NameLink>
              </TableCell>
              <TableCell>
                <RunsOn services={n.services} platforms={n.platforms} />
              </TableCell>
              <TableCell className="text-right">
                <IconAction label={`Set the CPE of ${n.display_name}`} to={catalogEditHref(n.product_id, 'sources')}>
                  <LinkIcon />
                </IconAction>
              </TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </section>
  )
}

function runTone(run: VulnerabilityRun): StatusTone {
  if (run.status === 'stopped' || run.failed_count > 0) return 'error'
  if (run.note) return 'warning'
  // A run with nothing mapped read nothing: neutral, never a green success.
  if (run.status === 'running' || !run.results.some((r) => r.status === 'ok')) return 'neutral'
  return 'success'
}

/** The toolbar's Last refresh: its status opens the results drawer. */
function RunButton({ run, onOpen }: { run: VulnerabilityRun | null; onOpen: () => void }) {
  if (!run) return <span className="text-xs text-text-muted">Never refreshed</span>
  return (
    <Button size="sm" variant="ghost" aria-haspopup="dialog" onClick={onOpen}>
      <StatusIcon tone={runTone(run)} />
      <span className="text-xs">
        Last refresh{' '}
        <span className="font-mono">{formatDateTime(run.finished_at ?? run.started_at)}</span>
        {run.product_ids && <>, {plural(run.product_ids.length, 'product')}</>}
      </span>
      {run.failed_count > 0 && <span className="font-mono text-xs text-error">{run.failed_count} failed</span>}
    </Button>
  )
}

function RunDrawer({
  run,
  open,
  onOpenChange,
}: {
  run: VulnerabilityRun | null
  open: boolean
  onOpenChange: (open: boolean) => void
}) {
  const by = (s: ProductReadResult['status']) => run?.results.filter((r) => r.status === s) ?? []
  const failed = by('failed')
  const read = by('ok')
  const unmapped = by('not_mapped')
  const when = run ? formatDateTime(run.finished_at ?? run.started_at) : ''
  return (
    <Sheet open={open} onOpenChange={onOpenChange}>
      <SheetContent
        className="max-w-md"
        title="Vulnerabilities refresh"
        description={
          !run
            ? 'Never refreshed'
            : run.status === 'running'
              ? `Running since ${formatDateTime(run.started_at)}: ${run.done} of ${plural(run.total, 'product')} read`
              : `${run.status === 'stopped' ? 'Stopped' : 'Finished'} ${when}${run.product_ids ? ` for ${plural(run.product_ids.length, 'product')}` : ''}`
        }
      >
        <div className="space-y-6 p-4">
          {run?.note && (
            <p role="status" className="flex gap-1.5 text-xs text-warning">
              <StatusIcon tone="warning" className="mt-0.5" />
              {run.note}
            </p>
          )}
          {failed.length > 0 && (
            <ResultList
              title="Failed"
              tone="error"
              hint="NVD's message for each. The CVEs from the read before are kept."
              results={failed}
              text={(r) => r.message}
            />
          )}
          {read.length > 0 && (
            <ResultList
              title="Read"
              tone="success"
              results={read}
              text={(r) =>
                `${plural(r.kept_count, 'CVE')} kept of ${r.read_count} NVD lists${r.not_yet_scored ? `; ${r.not_yet_scored} not yet scored` : ''}`
              }
            />
          )}
          {unmapped.length > 0 && (
            <ResultList
              title="Not mapped"
              tone="neutral"
              hint="No CPE, so NVD was not asked."
              results={unmapped}
              text={() => null}
              fix="Set its CPE"
            />
          )}
        </div>
      </SheetContent>
    </Sheet>
  )
}

function ResultList({
  title,
  tone,
  hint,
  results,
  text,
  fix = 'Fix',
}: {
  title: string
  tone: StatusTone
  hint?: string
  results: ProductReadResult[]
  text: (r: ProductReadResult) => string | null
  fix?: string
}) {
  return (
    <section aria-label={title} className="space-y-2">
      <h3 className="flex items-center gap-1.5 text-sm font-semibold">
        <StatusIcon tone={tone} /> {title} <span className="font-mono text-text-muted">{results.length}</span>
      </h3>
      {hint && <p className="text-xs text-text-muted">{hint}</p>}
      <ul className="divide-y rounded-lg border">
        {results.map((r) => (
          <li key={r.product_id} className="space-y-1 p-3">
            <p className="flex flex-wrap items-baseline gap-x-2">
              <span className="text-sm font-medium">{r.display_name}</span>
              {r.cpe && <span className="font-mono text-xs text-text-muted">{r.cpe}</span>}
            </p>
            {text(r) && <p className="text-xs">{text(r)}</p>}
            {tone !== 'success' && (
              <Link to={catalogEditHref(r.product_id, 'sources')} className="text-xs text-primary hover:underline">
                {fix} {fix === 'Fix' ? r.display_name : ''}
              </Link>
            )}
          </li>
        ))}
      </ul>
    </section>
  )
}
