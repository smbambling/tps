import type { ReactNode } from 'react'
import { Link } from 'react-router'

import { useLabels } from '@/api/queries'
import type {
  CompletedWorkRow,
  EvaluatedBaseImage,
  EvaluatedInstallation,
  Finding,
  FocusSuggestion,
  OperationalAssessment,
  RiskSummary,
} from '@/api/types'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { displayVersion, findingWhere } from '@/lib/format'
import { contentImage, withBaseImages } from '@/lib/installations'
import { productHref } from '@/lib/routes'

import { ColumnHeader, BandIcon, LifecycleBadge, RunwayCell, UpdatesCount, VersionCell } from './badges'
import { BASE_IMAGE_NOTE, BaseImageName, BuildBaseName, BuildOriginTag, ImageTagCell } from './BaseImageName'
import { TOOLTIPS } from './tooltips'

// Shared blocks for the record detail pages (D-29). Everything shown is computed by
// the backend (domain/report.py); these components only lay it out.

/** Status line under the page title: lifecycle pill, support end, update. */
export function StatusSummary({ risk }: { risk: RiskSummary }) {
  return (
    <div className="flex flex-wrap items-center gap-3 text-sm" aria-label="Status">
      <LifecycleBadge status={risk.lifecycle_status} />
      <span className="inline-flex items-center gap-1.5">
        <span className="text-text-muted">Support ends</span>
        <RunwayCell band={risk.support_ends_band} date={risk.earliest_support_end_date} />
      </span>
      <UpdatesCount count={risk.update_count} items={risk.updates} name="this record" />
      {risk.unknown_evidence_count > 0 && (
        <span className="text-xs text-text-muted">{risk.unknown_evidence_count} without evidence</span>
      )}
    </div>
  )
}

export function FactList({ items }: { items: [string, ReactNode][] }) {
  return (
    <dl className="grid grid-cols-[max-content_1fr] gap-x-4 gap-y-1 text-sm">
      {items.map(([k, v]) => (
        <div key={k} className="contents">
          <dt className="text-text-muted">{k}</dt>
          <dd>{v}</dd>
        </div>
      ))}
    </dl>
  )
}

export function AssessmentFacts({ assessment }: { assessment: OperationalAssessment }) {
  const { label } = useLabels()
  return (
    <FactList
      items={[
        ['Business criticality', label('BusinessCriticality', assessment.business_criticality)],
        ['Observability', label('ObservabilityCoverage', assessment.observability_coverage)],
        ['Documentation', label('DocumentationCoverage', assessment.documentation_coverage)],
        ['Staff proficiency', label('StaffProficiency', assessment.staff_proficiency)],
        ['Single point of failure', label('SinglePointOfFailure', assessment.single_point_of_failure)],
        ['Assessed on', assessment.assessed_at ?? 'Not recorded'],
        ...(assessment.notes ? ([['Notes', assessment.notes]] as [string, ReactNode][]) : []),
      ]}
    />
  )
}

export function FindingList({ findings }: { findings: Finding[] }) {
  const { label } = useLabels()
  if (findings.length === 0) return <p className="text-sm text-text-muted">Nothing needs attention.</p>
  return (
    <ul className="space-y-1 text-sm">
      {findings.map((f) => (
        <li key={`${f.installation_id}:${f.code}`} className="flex flex-wrap items-center gap-x-2">
          <BandIcon band={f.support_ends_band} />
          <Link className="font-medium hover:underline" to={productHref(f.product_id)}>
            {f.product_display_name}
          </Link>
          <span className="font-mono text-xs tabular-nums">
            {f.recorded_version ? displayVersion(f.recorded_version) : 'Not recorded'}
          </span>
          {f.image_reference && (
            <span className="text-text-muted">
              in <span className="font-mono text-xs text-foreground">{f.image_reference}</span>
            </span>
          )}
          <span>{label('FindingCode', f.code)}</span>
          {f.support_end_date && <span className="tabular-nums text-text-muted">({f.support_end_date})</span>}
          {findingWhere(f) && <span className="text-xs text-text-muted">{findingWhere(f)}</span>}
          {/* M52: inside an image the upgrade target is the image's, worded by the backend. */}
          {f.image_reference && f.image_target && (
            <span className="text-xs text-text-muted">Upgrade target: {f.image_target}</span>
          )}
        </li>
      ))}
    </ul>
  )
}

export function FocusList({ suggestions }: { suggestions: FocusSuggestion[] }) {
  const { label } = useLabels()
  if (suggestions.length === 0) return <p className="text-sm text-text-muted">No suggestions.</p>
  return (
    <ul className="space-y-1.5 text-sm">
      {suggestions.map((s) => (
        <li key={s.rule}>
          <span className="font-medium">{label('FocusRule', s.rule)}</span>
          <span className="ml-2 inline-flex flex-wrap gap-x-3 text-xs text-text-muted">
            {s.facts.map((f) => (
              <span key={f.code}>
                {label('FocusFactCode', f.code)}: <span className="text-foreground">{f.value}</span>
              </span>
            ))}
          </span>
        </li>
      ))}
    </ul>
  )
}

export function InstallationTable({
  installations,
  baseImages = [],
  caption,
}: {
  installations: EvaluatedInstallation[]
  /** D-65: an image platform's base images; their contents nest under them. */
  baseImages?: EvaluatedBaseImage[]
  caption: string
}) {
  if (installations.length === 0 && baseImages.length === 0)
    return <p className="text-sm text-text-muted">No software recorded.</p>
  const entries = withBaseImages(installations, baseImages)
  return (
    <Table aria-label={caption}>
      <TableHeader>
        <TableRow>
          <TableHead>Product</TableHead>
          <TableHead>
            <ColumnHeader tip={TOOLTIPS.version}>Version</ColumnHeader>
          </TableHead>
          <TableHead>
            <ColumnHeader tip={TOOLTIPS.lifecycle}>Lifecycle</ColumnHeader>
          </TableHead>
          <TableHead>
            <ColumnHeader tip={TOOLTIPS.supportEnds}>Support ends</ColumnHeader>
          </TableHead>
        </TableRow>
      </TableHeader>
      <TableBody>
        {entries.map((e) => {
          if (e.type === 'base_image')
            return (
              <TableRow key={`image/${e.ref.installation_id}`}>
                <TableCell style={e.depth ? { paddingLeft: `${0.75 + e.depth * 1.25}rem` } : undefined}>
                  <BaseImageName image={e.ref} />
                </TableCell>
                <TableCell>
                  <ImageTagCell image={e.ref} copy />
                </TableCell>
                <TableCell>
                  <LifecycleBadge status={e.ref.lifecycle_status} />
                </TableCell>
                <TableCell>
                  <RunwayCell band={e.ref.support_ends_band} date={e.ref.support_end_date} note={BASE_IMAGE_NOTE} />
                </TableCell>
              </TableRow>
            )
          if (e.type === 'build_base')
            return (
              <TableRow key={`base/${e.base.installation_id}`}>
                <TableCell style={{ paddingLeft: `${0.75 + e.depth * 1.25}rem` }}>
                  <BuildBaseName base={e.base} />
                </TableCell>
                <TableCell>
                  <ImageTagCell image={e.base} copy />
                </TableCell>
                <TableCell>
                  <LifecycleBadge status={e.base.lifecycle_status} />
                </TableCell>
                <TableCell>
                  <RunwayCell band={e.base.support_ends_band} date={e.base.support_end_date} note={BASE_IMAGE_NOTE} />
                </TableCell>
              </TableRow>
            )
          const i = e.inst
          return (
          <TableRow key={`${i.parent_installation_id ?? ''}/${i.installation_id}`}>
            <TableCell style={e.depth ? { paddingLeft: `${0.75 + e.depth * 1.25}rem` } : undefined}>
              <Link className="hover:underline" to={productHref(i.product_id)}>
                {i.product_display_name}
              </Link>
              {i.is_os_layer && (
                <span className="ml-1 text-xs text-text-muted">{i.image_installation_id ? 'distro' : 'OS'}</span>
              )}
              {i.kind === 'runtime_dependency' && <span className="ml-1 text-xs text-text-muted">runtime</span>}
              {i.kind === 'chart' && <span className="ml-1 text-xs text-text-muted">chart</span>}
            <BuildOriginTag inst={i} />
            </TableCell>
            <TableCell>
              <VersionCell
                inst={i}
                image={contentImage(
                  i,
                  baseImages?.find((b) => b.installation_id === i.image_installation_id),
                )}
                copy
              />
            </TableCell>
            <TableCell>
              <LifecycleBadge status={i.lifecycle_status} activity={i.release_line_activity} showQuiet />
            </TableCell>
            <TableCell>
              <RunwayCell
                band={i.support_ends_band}
                date={i.support_end_date}
                rule={i.support_end_rule}
                provider={i.lifecycle_provider}
                note={i.lifecycle_note}
              />
            </TableCell>
          </TableRow>
          )
        })}
      </TableBody>
    </Table>
  )
}

/** Facts only (D-14): counts, mix and participants; never effort or staffing. */
export function WorkFacts({ work }: { work: CompletedWorkRow }) {
  const { label } = useLabels()
  if (work.ticket_count === 0 && work.instances.every((i) => i.ticket_count === 0))
    return <p className="text-sm text-text-muted">No completed Jira tickets.</p>
  const drivers = Object.entries(work.driver_counts)
  return (
    <FactList
      items={[
        [
          'Tickets',
          <span key="n" className="tabular-nums">
            {work.ticket_count}
          </span>,
        ],
        [
          'Work mix',
          work.work_mix
            .filter((m) => m.count > 0)
            .map(
              (m) =>
                `${m.work_type === 'unspecified' ? 'Unspecified' : label('JiraWorkType', m.work_type)} ${m.count} (${m.percent}%)`,
            )
            .join(', ') || '—',
        ],
        ['Participants', work.participants.join(', ') || '—'],
        ...(drivers.length
          ? ([['Drivers', drivers.map(([d, n]) => `${d} ${n}`).join(', ')]] as [string, ReactNode][])
          : []),
        ...(work.instances.length
          ? ([['Per instance', work.instances.map((i) => `${i.display_name} ${i.ticket_count}`).join(', ')]] as [
              string,
              ReactNode,
            ][])
          : []),
      ]}
    />
  )
}

export function DetailGrid({ children }: { children: ReactNode }) {
  return <div className="grid gap-6 lg:grid-cols-2">{children}</div>
}
