import { ClipboardCheckIcon, LayersIcon, LinkIcon, RefreshCwIcon, SearchIcon, TagIcon, UsersIcon } from 'lucide-react'
import { Fragment, useCallback, type ReactNode } from 'react'
import { Link } from 'react-router'

import { useLabels, useMissingData } from '@/api/queries'
import type {
  KeptEvidence,
  MissingAssessment,
  MissingBaseImage,
  MissingDatesVersion,
  MissingGroupCount,
  MissingJira,
  RecordRef,
} from '@/api/types'
import { useRefreshProducts } from '@/components/catalog/useRefreshProducts'
import { CellTip, NameLink } from '@/components/page/CellTip'
import { PageHeader, Toolbar } from '@/components/page/Page'
import { EmptyNoMatches, LoadFailed, SkeletonBlock } from '@/components/page/States'
import { Panel } from '@/components/report/home'
import { DebouncedSearch } from '@/components/report/listPage'
import { TOOLTIPS } from '@/components/report/tooltips'
import { ActiveFilters, IconAction } from '@/components/table/toolkit'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { usePreservedViewState } from '@/hooks/usePreservedViewState'
import { formatDate, formatDateTime, plural } from '@/lib/format'
import { RECORD_KIND_TEXT } from '@/lib/kinds'
import { catalogEditHref, findSourcesHref, itemHref, productHref, recordEditHref } from '@/lib/routes'


/** Where the version runs: each record a link, separated by commas. */
function Where({ records }: { records: RecordRef[] }) {
  return (
    <span className="text-text-muted">
      {records.map((r, i) => (
        <Fragment key={`${r.kind}:${r.record_id}`}>
          {i > 0 && ', '}
          <Link className="hover:underline" to={itemHref(r.kind, r.record_id)}>
            {r.display_name}
          </Link>
        </Fragment>
      ))}
    </span>
  )
}

/** A section's body: its rows, or one muted line when it has none (DESIGN §7). */
function Rows({ group, searching, children }: { group: MissingGroupCount; searching: boolean; children: ReactNode }) {
  if (group.count > 0) return <>{children}</>
  return (
    <p className="text-sm text-text-muted">
      {group.total === 0 || !searching ? 'Nothing missing' : 'No matches in this section'}
    </p>
  )
}

const versionName = (v: MissingDatesVersion) => (v.version ? `${v.product_display_name} ${v.version}` : v.product_display_name)

function DatesTable({ rows }: { rows: MissingDatesVersion[] }) {
  return (
    <Table className="table-fixed">
      <TableHeader>
        <TableRow>
          <TableHead>Version</TableHead>
          <TableHead>Runs on</TableHead>
          <TableHead className="w-28">Installations</TableHead>
          <TableHead className="w-12">
            <span className="sr-only">Fix</span>
          </TableHead>
        </TableRow>
      </TableHeader>
      <TableBody>
        {rows.map((v) => (
          <TableRow key={`${v.product_id}:${v.version ?? ''}`}>
            <TableCell>
              <NameLink to={productHref(v.product_id)}>{versionName(v)}</NameLink>
            </TableCell>
            <TableCell className="whitespace-normal py-2">
              <Where records={v.records} />
            </TableCell>
            <TableCell className="font-mono text-xs tabular-nums">{v.installation_count}</TableCell>
            <TableCell className="text-right">
              {v.has_source ? (
                <IconAction label={`Open the sources of ${v.product_display_name}`} to={catalogEditHref(v.product_id, 'sources')}>
                  <LinkIcon />
                </IconAction>
              ) : (
                <IconAction label={`Find sources for ${v.product_display_name}`} to={findSourcesHref(v.product_id)}>
                  <SearchIcon />
                </IconAction>
              )}
            </TableCell>
          </TableRow>
        ))}
      </TableBody>
    </Table>
  )
}

function AssessmentTable({ rows, criticality }: { rows: MissingAssessment[]; criticality: boolean }) {
  const { label } = useLabels()
  return (
    <div className="@container">
      <Table className="table-fixed">
        <TableHeader>
          <TableRow>
            <TableHead>Record</TableHead>
            <TableHead className="w-20">Kind</TableHead>
            <TableHead className="w-32 @max-xl:hidden">Team</TableHead>
            {!criticality && <TableHead className="w-24">Criticality</TableHead>}
            <TableHead>{criticality ? 'Also Not assessed' : 'Not assessed'}</TableHead>
            <TableHead className="w-12">
              <span className="sr-only">Fix</span>
            </TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {rows.map((r) => (
            <TableRow key={`${r.kind}:${r.record_id}`}>
              <TableCell>
                <NameLink to={itemHref(r.kind, r.record_id)}>{r.display_name}</NameLink>
              </TableCell>
              <TableCell>{RECORD_KIND_TEXT[r.kind]}</TableCell>
              <TableCell className="text-text-muted @max-xl:hidden">{r.team_name}</TableCell>
              {!criticality && <TableCell>{label('BusinessCriticality', r.business_criticality)}</TableCell>}
              <TableCell className="text-text-muted">
                <CellTip text={r.not_assessed.join(', ') || 'Nothing else'}>{r.not_assessed.join(', ') || 'Nothing else'}</CellTip>
              </TableCell>
              <TableCell className="text-right">
                <IconAction label={`Assess ${r.display_name}`} to={recordEditHref(r.kind, r.record_id, 'assessment')}>
                  <ClipboardCheckIcon />
                </IconAction>
              </TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
      <p className="mt-1 hidden text-xs text-text-muted @max-xl:block">Team hidden to fit</p>
    </div>
  )
}

/** Records missing one Details field (Jira component, or a service's Customer-facing). */
function JiraTable({ rows, fix }: { rows: MissingJira[]; fix: 'jira' | 'customer_facing' }) {
  return (
    <Table className="table-fixed">
      <TableHeader>
        <TableRow>
          <TableHead>Record</TableHead>
          <TableHead className="w-24">Kind</TableHead>
          <TableHead className="w-32">Team</TableHead>
          <TableHead className="w-12">
            <span className="sr-only">Fix</span>
          </TableHead>
        </TableRow>
      </TableHeader>
      <TableBody>
        {rows.map((r) => (
          <TableRow key={`${r.kind}:${r.record_id}`}>
            <TableCell>
              <NameLink to={itemHref(r.kind, r.record_id)}>{r.display_name}</NameLink>
            </TableCell>
            <TableCell>{RECORD_KIND_TEXT[r.kind]}</TableCell>
            <TableCell className="text-text-muted">{r.team_name}</TableCell>
            <TableCell className="text-right">
              {fix === 'jira' ? (
                <IconAction label={`Set the Jira component of ${r.display_name}`} to={recordEditHref(r.kind, r.record_id)}>
                  <TagIcon />
                </IconAction>
              ) : (
                <IconAction label={`Set Customer-facing for ${r.display_name}`} to={recordEditHref(r.kind, r.record_id)}>
                  <UsersIcon />
                </IconAction>
              )}
            </TableCell>
          </TableRow>
        ))}
      </TableBody>
    </Table>
  )
}

/** D-73: builds services run with no content marked as the distro, once per software set, the set's
 * container named (D-74; "Chart" for a build a chart deploys); the fix opens the image's Builds. */
function BaseImageTable({ rows }: { rows: MissingBaseImage[] }) {
  return (
    <div className="@container">
      <Table className="table-fixed">
        <TableHeader>
          <TableRow>
            <TableHead>Service</TableHead>
            <TableHead className="w-28">Container</TableHead>
            <TableHead>Build</TableHead>
            <TableHead className="w-36">Instances</TableHead>
            <TableHead className="w-32 @max-xl:hidden">Team</TableHead>
            <TableHead className="w-12">
              <span className="sr-only">Fix</span>
            </TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {rows.map((r) => {
            const where = r.instance_names.join(', ')
            return (
              <TableRow key={`${r.record_id}:${r.container ?? ''}:${r.product_id}:${r.tag}:${r.instance_names[0] ?? ''}`}>
                <TableCell>
                  <NameLink to={itemHref('service', r.record_id)}>{r.display_name}</NameLink>
                </TableCell>
                <TableCell className="truncate font-mono text-xs">
                  {r.container ? (
                    <CellTip text={r.container}>{r.container}</CellTip>
                  ) : (
                    <span className="font-sans text-text-muted">Chart</span>
                  )}
                </TableCell>
                <TableCell className="truncate font-mono text-xs">{r.reference}</TableCell>
                <TableCell className="text-text-muted">
                  <CellTip text={where}>{where}</CellTip>
                </TableCell>
                <TableCell className="text-text-muted @max-xl:hidden">{r.team_name}</TableCell>
                <TableCell className="text-right">
                  <IconAction
                    label={`Record the distro of ${r.reference} in the Catalog`}
                    to={catalogEditHref(r.product_id, 'builds')}
                  >
                    <LayersIcon />
                  </IconAction>
                </TableCell>
              </TableRow>
            )
          })}
        </TableBody>
      </Table>
      <p className="mt-1 hidden text-xs text-text-muted @max-xl:block">Team hidden to fit</p>
    </div>
  )
}

const KIND_TEXT: Record<KeptEvidence['kind'], string> = {
  lifecycle: 'Lifecycle',
  release: 'Releases',
  chart: "The chart's images",
  tags: 'Registry tags',
  config: "The image's build steps",
}

/** D-92 §2: evidence a failed read kept from before the last refresh that covered its product; the
 *  row action refreshes that product's evidence again. Every value is the backend's. */
function KeptTable({ rows }: { rows: KeptEvidence[] }) {
  const { run, pending } = useRefreshProducts()
  return (
    <div className="@container">
      <Table className="table-fixed">
        <TableHeader>
          <TableRow>
            <TableHead className="w-[24%]">Product</TableHead>
            <TableHead className="w-[24%]">Source</TableHead>
            <TableHead className="w-28">Kept from</TableHead>
            <TableHead className="@max-xl:hidden">Message</TableHead>
            <TableHead className="w-12">
              <span className="sr-only">Fix</span>
            </TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {rows.map((k) => (
            <TableRow key={`${k.product_id}:${k.kind}:${k.source}`}>
              <TableCell>
                <NameLink to={productHref(k.product_id)}>{k.display_name}</NameLink>
              </TableCell>
              <TableCell className="font-mono text-xs">
                <CellTip text={`${KIND_TEXT[k.kind]} from ${k.source}`}>{k.source}</CellTip>
              </TableCell>
              <TableCell className="font-mono text-xs tabular-nums">
                <CellTip inline text={`Read ${formatDateTime(k.kept_from)}; the read of ${formatDateTime(k.failed_at)} failed.`}>
                  {formatDate(k.kept_from)}
                </CellTip>
              </TableCell>
              <TableCell className="text-text-muted @max-xl:hidden">
                <CellTip text={k.message ?? 'No message'}>{k.message ?? 'No message'}</CellTip>
              </TableCell>
              <TableCell className="text-right">
                <IconAction
                  label={pending ? 'Refreshing evidence' : `Refresh evidence for ${k.display_name}`}
                  onClick={pending ? undefined : () => run([k])}
                >
                  <RefreshCwIcon />
                </IconAction>
              </TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
      <p className="mt-1 hidden text-xs text-text-muted @max-xl:block">Message hidden to fit (in the Catalog's Last refresh hover)</p>
    </div>
  )
}

/**
 * Missing data (D-48, Manage): what the report lacks, each item linking to where it is fixed.
 * Every group and count comes from `GET /report/missing-data` (domain/gaps.py), built from
 * the report snapshot so the numbers match the report; this page only lays it out.
 */
export function MissingDataPage() {
  const [state, update] = usePreservedViewState('missing-data', { q: '' })
  const q = useMissingData(state.q.trim())
  const data = q.data
  const commit = useCallback((v: string) => update({ q: v }), [update])
  const searching = Boolean(state.q.trim())
  const nothingMatches =
    data &&
    searching &&
    data.support_dates.count +
      data.criticality.count +
      data.other_dimensions.count +
      data.jira_component.count +
      data.customer_facing.count +
      data.base_image_distro.count +
      (data.evidence_kept?.count ?? 0) ===
      0
  return (
    <div className="space-y-4">
      <PageHeader title="Missing data" />
      <Toolbar>
        <DebouncedSearch value={state.q} onCommit={commit} label="Search missing data" placeholder="Search by name" />
        <ActiveFilters
          filters={searching ? [{ key: 'q', label: `Search: ${state.q.trim()}`, onRemove: () => update({ q: '' }) }] : []}
          onClearAll={() => update({ q: '' })}
        />
      </Toolbar>
      {!data ? (
        q.error ? (
          <LoadFailed what="Missing data" error={q.error} onRetry={() => void q.refetch()} />
        ) : (
          <div aria-busy className="space-y-4">
            <SkeletonBlock lines={6} />
            <SkeletonBlock lines={4} />
            <SkeletonBlock lines={6} />
            <SkeletonBlock lines={4} />
          </div>
        )
      ) : nothingMatches ? (
        <EmptyNoMatches onClear={() => update({ q: '' })} />
      ) : (
        <>
          <Panel
            id="missing-dates"
            title="No support dates"
            count={data.support_dates.installation_count}
            tip={TOOLTIPS.missingDates}
            aside={`${plural(data.support_dates.installation_count, 'installation')} of ${data.support_dates.installation_total}, ${plural(data.support_dates.count, 'version')}`}
          >
            <Rows group={data.support_dates} searching={searching}>
              <DatesTable rows={data.support_dates.versions} />
            </Rows>
          </Panel>
          {data.evidence_kept && (
            <Panel
              id="missing-evidence-kept"
              title="Evidence not updated by the last refresh"
              count={data.evidence_kept.count}
              tip={TOOLTIPS.missingKeptEvidence}
            >
              <Rows group={data.evidence_kept} searching={searching}>
                <KeptTable rows={data.evidence_kept.items} />
              </Rows>
            </Panel>
          )}
          <Panel
            id="missing-criticality"
            title="Business criticality Not assessed"
            count={data.criticality.count}
            tip={TOOLTIPS.missingCriticality}
          >
            <Rows group={data.criticality} searching={searching}>
              <AssessmentTable rows={data.criticality.records} criticality />
            </Rows>
          </Panel>
          <Panel
            id="missing-dimensions"
            title="High or Critical, other dimensions Not assessed"
            count={data.other_dimensions.count}
            tip={TOOLTIPS.missingDimensions}
          >
            <Rows group={data.other_dimensions} searching={searching}>
              <AssessmentTable rows={data.other_dimensions.records} criticality={false} />
            </Rows>
          </Panel>
          <Panel id="missing-jira" title="No Jira component" count={data.jira_component.count} tip={TOOLTIPS.missingJira}>
            <Rows group={data.jira_component} searching={searching}>
              <JiraTable rows={data.jira_component.records} fix="jira" />
            </Rows>
          </Panel>
          <Panel
            id="missing-customer-facing"
            title="Customer-facing Not assessed"
            count={data.customer_facing.count}
            tip={TOOLTIPS.missingCustomerFacing}
          >
            <Rows group={data.customer_facing} searching={searching}>
              <JiraTable rows={data.customer_facing.records} fix="customer_facing" />
            </Rows>
          </Panel>
          <Panel
            id="missing-base-image-distro"
            title="Base image distro unknown"
            count={data.base_image_distro.count}
            tip={TOOLTIPS.missingBaseImageDistro}
          >
            <Rows group={data.base_image_distro} searching={searching}>
              <BaseImageTable rows={data.base_image_distro.records} />
            </Rows>
          </Panel>
        </>
      )}
    </div>
  )
}
