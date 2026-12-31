import { PencilIcon } from 'lucide-react'
import { useEffect, useState } from 'react'

import { useAssessments, useLabels } from '@/api/queries'
import type { AssessmentRating, AssessmentRow, AssessmentSort, CoverageRow, FocusKind } from '@/api/types'
import { CellTip, NameLink } from '@/components/page/CellTip'
import { LinkButton } from '@/components/page/LinkButton'
import { EmptyNoMatches, EmptyNothing, LoadFailed, SkeletonTable } from '@/components/page/States'
import { PageHeader, SearchInput, Toolbar } from '@/components/page/Page'
import { Abbr } from '@/components/report/Abbr'
import { ColumnHeader } from '@/components/report/badges'
import { Pager } from '@/components/report/controls'
import { Panel } from '@/components/report/home'
import { KindSwitch } from '@/components/report/KindSwitch'
import { CRITICALITIES } from '@/components/report/listState'
import { TOOLTIPS } from '@/components/report/tooltips'
import { useTableSettings } from '@/components/table/tableState'
import {
  ActiveFilters,
  AddFilter,
  IconAction,
  TableSettings,
  type ActiveFilter,
  type ColumnDef,
} from '@/components/table/toolkit'
import { NativeSelect, NativeSelectOption } from '@/components/ui/native-select'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { usePreservedScroll, usePreservedViewState } from '@/hooks/usePreservedViewState'
import { formatDate } from '@/lib/format'
import { FOCUS_KINDS, KIND_CHOICES, RECORD_KIND_TEXT } from '@/lib/kinds'
import { platformHref, recordEditHref, serviceHref } from '@/lib/routes'
import { cn } from '@/lib/utils'

/** D-82: each rating's name and the `/labels` enum its levels come from. */
const RATINGS: Record<AssessmentRating, { label: string; labels: string }> = {
  observability: { label: 'Observability', labels: 'ObservabilityCoverage' },
  documentation: { label: 'Documentation', labels: 'DocumentationCoverage' },
  proficiency: { label: 'Proficiency', labels: 'StaffProficiency' },
  spof: { label: 'Single point of failure', labels: 'SinglePointOfFailure' },
}
const isRating = (v: string): v is AssessmentRating => v in RATINGS

const SORTS: { value: AssessmentSort; label: string }[] = [
  { value: 'default', label: 'Most critical first' },
  { value: 'assessed', label: 'Assessed, oldest first' },
]

const COLUMNS: ColumnDef[] = [
  { key: 'name', label: 'Record', hideable: false },
  { key: 'kind', label: 'Kind' },
  { key: 'criticality', label: 'Criticality' },
  { key: 'observability', label: 'Observability' },
  { key: 'documentation', label: 'Documentation' },
  { key: 'proficiency', label: 'Proficiency' },
  { key: 'spof', label: 'SPOF' },
  { key: 'assessed', label: 'Assessed' },
]

const DEFAULTS = { q: '', kind: '', team_id: '', criticality: '', rating: '', level: '', sort: 'default', page: '' }

const RECORDS_ID = 'assessment-records'

export function AssessmentsPage() {
  const [state, update] = usePreservedViewState('assessments', DEFAULTS)
  const { label } = useLabels()
  const settings = useTableSettings('assessments')
  const { show } = settings
  const [search, setSearch] = useState(state.q)
  const kind: FocusKind = FOCUS_KINDS.includes(state.kind as FocusKind) ? (state.kind as FocusKind) : 'all'
  const rating = isRating(state.rating) && state.level ? state.rating : undefined

  useEffect(() => {
    if (search === state.q) return
    const t = setTimeout(() => update({ q: search, page: '' }), 250)
    return () => clearTimeout(t)
  }, [search, state.q, update])

  const q = useAssessments({
    q: state.q || undefined,
    kind: kind === 'all' ? undefined : kind,
    team_id: state.team_id || undefined,
    criticality: state.criticality || undefined,
    rating,
    level: rating ? state.level : undefined,
    sort: state.sort === 'assessed' ? 'assessed' : undefined,
    page: Number(state.page) || undefined,
  })
  usePreservedScroll('assessments', q.isSuccess)
  const data = q.data
  const teams = data?.meta.teams ?? []
  const rows = data?.rows ?? []

  const clear = () => {
    setSearch('')
    update({ q: '', kind: '', team_id: '', criticality: '', rating: '', level: '', page: '' })
  }
  const filters: ActiveFilter[] = []
  if (state.q)
    filters.push({
      key: 'q',
      label: `Search: ${state.q}`,
      onRemove: () => {
        setSearch('')
        update({ q: '', page: '' })
      },
    })
  if (kind !== 'all')
    filters.push({
      key: 'kind',
      label: `Kind: ${KIND_CHOICES.find((k) => k.value === kind)?.label}`,
      onRemove: () => update({ kind: '', page: '' }),
    })
  if (state.team_id)
    filters.push({
      key: 'team',
      label: `Team: ${teams.find((t) => t.team_id === state.team_id)?.display_name ?? state.team_id}`,
      onRemove: () => update({ team_id: '', page: '' }),
    })
  if (state.criticality)
    filters.push({
      key: 'criticality',
      label: `Criticality: ${label('BusinessCriticality', state.criticality)}`,
      onRemove: () => update({ criticality: '', page: '' }),
    })
  if (rating)
    filters.push({
      key: 'level',
      label: `${RATINGS[rating].label}: ${label(RATINGS[rating].labels, state.level)}`,
      onRemove: () => update({ rating: '', level: '', page: '' }),
    })

  const pick = (r: AssessmentRating, level: string) => {
    update({ rating: r, level, page: '' })
    document.getElementById(RECORDS_ID)?.scrollIntoView?.({ block: 'start' })
  }

  return (
    <div className="space-y-4">
      <PageHeader title="Assessments" />
      <Toolbar>
        <SearchInput
          label="Search records or teams"
          placeholder="Search by record or team"
          value={search}
          onChange={setSearch}
        />
        <KindSwitch kind={kind} onKind={(k) => update({ kind: k === 'all' ? '' : k, page: '' })} tip={TOOLTIPS.assessmentsKind} />
        <AddFilter
          groups={[
            {
              key: 'team',
              label: 'Team',
              value: state.team_id,
              onChange: (v) => update({ team_id: v, page: '' }),
              options: [{ value: '', label: 'All teams' }, ...teams.map((t) => ({ value: t.team_id, label: t.display_name }))],
            },
            {
              key: 'criticality',
              label: 'Criticality',
              value: state.criticality,
              onChange: (v) => update({ criticality: v, page: '' }),
              options: [
                { value: '', label: 'Any criticality' },
                ...CRITICALITIES.map((c) => ({ value: c, label: label('BusinessCriticality', c) })),
              ],
            },
          ]}
        />
        <span className="ml-auto flex items-center gap-2">
          <NativeSelect size="sm" aria-label="Sort" value={state.sort} onChange={(e) => update({ sort: e.target.value, page: '' })}>
            {SORTS.map((s) => (
              <NativeSelectOption key={s.value} value={s.value}>
                {s.label}
              </NativeSelectOption>
            ))}
          </NativeSelect>
          <TableSettings columns={COLUMNS} settings={settings} />
        </span>
      </Toolbar>
      <ActiveFilters filters={filters} onClearAll={clear} />
      {!data ? (
        q.error ? (
          <LoadFailed what="assessments" error={q.error} onRetry={() => void q.refetch()} />
        ) : (
          <SkeletonTable columns={8} />
        )
      ) : data.record_count === 0 && filters.length === 0 ? (
        <EmptyNothing
          title="No platforms or services yet"
          action={
            <LinkButton size="sm" to="/inventory">
              Open Inventory
            </LinkButton>
          }
        >
          Add a platform or service in Inventory, then rate it on its Assessment tab.
        </EmptyNothing>
      ) : (
        <>
          {data.record_count > 0 && (
            <CoveragePanel coverage={data.coverage} recordCount={data.record_count} onPick={pick} />
          )}
          <section aria-labelledby={RECORDS_ID} className="scroll-mt-6 space-y-3">
            <h2 id={RECORDS_ID} className="text-base font-semibold">
              Records
              <span className="ml-2 font-mono text-text-muted tabular-nums">{data.page.total}</span>
            </h2>
            {rows.length === 0 ? (
              <EmptyNoMatches onClear={clear} />
            ) : (
              <>
                <Table
                  aria-label="Assessment records"
                  density={settings.density}
                  {...settings.fit(['proficiency', 'kind', 'spof', 'assessed'])}
                >
                  <TableHeader>
                    <TableRow>
                      <TableHead>Record</TableHead>
                      {show('kind') && <TableHead>Kind</TableHead>}
                      {show('criticality') && <TableHead>Criticality</TableHead>}
                      {show('observability') && (
                        <TableHead>
                          <ColumnHeader tip={TOOLTIPS.assessmentObservability}>Observability</ColumnHeader>
                        </TableHead>
                      )}
                      {show('documentation') && (
                        <TableHead>
                          <ColumnHeader tip={TOOLTIPS.assessmentDocumentation}>Documentation</ColumnHeader>
                        </TableHead>
                      )}
                      {show('proficiency') && (
                        <TableHead>
                          <ColumnHeader tip={TOOLTIPS.assessmentProficiency}>Proficiency</ColumnHeader>
                        </TableHead>
                      )}
                      {show('spof') && (
                        <TableHead>
                          <ColumnHeader tip={TOOLTIPS.assessmentSpof} name="Single point of failure">
                            <Abbr id="spof" />
                          </ColumnHeader>
                        </TableHead>
                      )}
                      {show('assessed') && (
                        <TableHead>
                          <ColumnHeader tip={TOOLTIPS.assessmentAssessed}>Assessed</ColumnHeader>
                        </TableHead>
                      )}
                      <TableHead className="w-10">
                        <span className="sr-only">Actions</span>
                      </TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {rows.map((r) => (
                      <RecordRow key={`${r.record_type}:${r.record_id}`} row={r} show={show} label={label} />
                    ))}
                  </TableBody>
                </Table>
                <Pager page={data.page} onPage={(n) => update({ page: String(n) })} />
              </>
            )}
          </section>
        </>
      )}
    </div>
  )
}

// @max-2xl (M69): tighter padding when the Coverage panel is narrow (768).
const TH = 'h-[34px] whitespace-nowrap bg-surface-muted px-3 text-left text-xs font-medium text-text-muted @max-2xl:px-2'
const TD = 'h-10 border-t px-3 @max-2xl:px-2'

/** D-82: one row per rating, its levels weakest first, Not assessed in the last column; each
 *  count above zero opens Records at that level. Counts are the backend's. */
function CoveragePanel({
  coverage,
  recordCount,
  onPick,
}: {
  coverage: CoverageRow[]
  recordCount: number
  onPick: (rating: AssessmentRating, level: string) => void
}) {
  const { label } = useLabels()
  const width = Math.max(...coverage.map((r) => r.cells.length - 1))
  return (
    <Panel
      id="assessments-coverage"
      title="Coverage"
      tip={TOOLTIPS.assessmentsCoverage}
      aside={`${recordCount} ${recordCount === 1 ? 'record' : 'records'}`}
    >
      <div className="@container">
        <table className="w-full table-fixed text-[13px]">
          <thead>
            <tr>
              <th scope="col" className={cn(TH, 'w-[22%]')}>
                Rating
              </th>
              <th scope="colgroup" colSpan={width} className={TH}>
                Rated levels, weakest first
              </th>
              <th scope="col" className={cn(TH, 'w-[12%] text-right leading-tight whitespace-normal')}>
                Not assessed
              </th>
            </tr>
          </thead>
          <tbody>
            {coverage.map((row) => {
              const meta = RATINGS[row.rating]
              const rated = row.cells.filter((c) => c.level !== 'not_assessed')
              const missing = row.cells.find((c) => c.level === 'not_assessed')
              const cell = (level: string, count: number) => {
                const name = `${meta.label}: ${label(meta.labels, level)}`
                return count === 0 ? (
                  <span className="font-mono text-text-muted tabular-nums" aria-label={`0 records, ${name}`}>
                    0
                  </span>
                ) : (
                  <button
                    type="button"
                    className="font-mono text-primary tabular-nums hover:underline"
                    aria-label={`${count} ${count === 1 ? 'record' : 'records'}, ${name}`}
                    onClick={() => onPick(row.rating, level)}
                  >
                    {count}
                  </button>
                )
              }
              return (
                <tr key={row.rating}>
                  <th scope="row" className={cn(TD, 'text-left font-medium')}>
                    <CellTip text={meta.label}>{meta.label}</CellTip>
                  </th>
                  {Array.from({ length: width }, (_, n) => {
                    const c = rated[n]
                    return (
                      <td key={n} className={TD}>
                        {c && (
                          // Narrow (M69): the level above its count, so the word isn't cut to two letters.
                          <span className="flex items-baseline justify-between gap-2 @max-2xl:flex-col @max-2xl:gap-0 @max-2xl:py-1">
                            <CellTip text={label(meta.labels, c.level)} className="max-w-full text-xs text-text-muted">
                              {label(meta.labels, c.level)}
                            </CellTip>
                            {cell(c.level, c.count)}
                          </span>
                        )}
                      </td>
                    )
                  })}
                  <td className={cn(TD, 'text-right')}>{missing && cell(missing.level, missing.count)}</td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>
    </Panel>
  )
}

function RecordRow({
  row: r,
  show,
  label,
}: {
  row: AssessmentRow
  show: (col: string) => boolean
  label: (enumName: string, value: string | null | undefined) => string
}) {
  const href = r.record_type === 'platform' ? platformHref(r.record_id) : serviceHref(r.record_id)
  const level = (enumName: string, value: string, thin = false) => (
    <span
      className={cn(
        value === 'not_assessed' ? 'text-text-muted' : thin ? 'font-medium text-warning' : undefined,
      )}
    >
      {label(enumName, value)}
    </span>
  )
  return (
    <TableRow>
      <TableCell>
        <NameLink className="font-medium" to={href}>
          {r.display_name}
        </NameLink>
      </TableCell>
      {show('kind') && <TableCell className="text-text-muted">{RECORD_KIND_TEXT[r.record_type]}</TableCell>}
      {show('criticality') && <TableCell>{level('BusinessCriticality', r.business_criticality)}</TableCell>}
      {show('observability') && (
        <TableCell>{level('ObservabilityCoverage', r.observability, r.observability_thin)}</TableCell>
      )}
      {show('documentation') && (
        <TableCell>{level('DocumentationCoverage', r.documentation, r.documentation_thin)}</TableCell>
      )}
      {show('proficiency') && <TableCell>{level('StaffProficiency', r.proficiency)}</TableCell>}
      {show('spof') && <TableCell>{level('SinglePointOfFailure', r.spof)}</TableCell>}
      {show('assessed') && (
        <TableCell className="font-mono text-xs tabular-nums">
          {r.assessed_at ? formatDate(r.assessed_at) : <span className="font-sans text-text-muted">Never</span>}
        </TableCell>
      )}
      <TableCell>
        <IconAction label={`Edit ${r.display_name}'s assessment`} to={recordEditHref(r.record_type, r.record_id, 'assessment')}>
          <PencilIcon />
        </IconAction>
      </TableCell>
    </TableRow>
  )
}
