import { LayersIcon, PencilIcon } from 'lucide-react'
import { Link, useParams } from 'react-router'

import { useServiceDetail } from '@/api/queries'
import type { EvaluatedInstance } from '@/api/types'
import { MetaLine, PageHeader, Section } from '@/components/page/Page'
import { preservedSearch } from '@/hooks/usePreservedViewState'
import {
  AssessmentFacts,
  DetailGrid,
  FindingList,
  FocusList,
  InstallationTable,
  StatusSummary,
  WorkFacts,
} from '@/components/report/detail'
import { platformHref } from '@/lib/routes'
import { LinkButton } from '@/components/page/LinkButton'

import { BackLink, DetailState } from './DetailShell'

export function ServiceDetailPage() {
  const { id = '' } = useParams()
  const q = useServiceDetail(id)
  const d = q.data
  if (!d)
    return (
      <DetailState
        error={q.error}
        back={`/overview/services${preservedSearch('overview:services')}`}
        backLabel="Back to Overview"
        onRetry={() => void q.refetch()}
      />
    )
  const s = d.service
  const editHref = `/edit/service/${encodeURIComponent(s.service_id)}`
  return (
    <div className="max-w-6xl space-y-6">
      <div className="space-y-2">
        <BackLink to={`/overview/services${preservedSearch('overview:services')}`}>Overview</BackLink>
        <PageHeader
          title={s.display_name}
          description={
            <MetaLine items={[`${s.instances.length} instance${s.instances.length === 1 ? '' : 's'}`, s.team_name]} />
          }
          actions={
            <LinkButton size="sm" to={editHref}>
              <PencilIcon /> Edit
            </LinkButton>
          }
        />
        <StatusSummary risk={s} />
      </div>
      <DetailGrid>
        <Section title="Needs attention">
          <FindingList findings={d.findings} />
        </Section>
        <Section title="Where to focus">
          <FocusList suggestions={d.focus} />
        </Section>
      </DetailGrid>
      <Section title="Instances">
        <div className="space-y-5">
          {groupBySoftware(s.instances).map((group) =>
            group.length === 1 ? (
              <SingleInstance key={group[0].instance_id} inst={group[0]} editHref={editHref} />
            ) : (
              <SharedSoftware
                key={group[0].component_profile_id}
                group={group}
                all={group.length === s.instances.length}
                editHref={editHref}
              />
            ),
          )}
        </div>
      </Section>
      <DetailGrid>
        <Section title="Assessment">
          <AssessmentFacts assessment={s.assessment} />
        </Section>
        <Section
          title="Completed work"
          description={s.jira_component ? `Jira component ${s.jira_component}` : 'No Jira component set'}
        >
          <WorkFacts work={d.work} />
        </Section>
      </DetailGrid>
    </div>
  )
}

type Instance = EvaluatedInstance

/** Instances that share software, in page order. Grouping is layout only: the
 *  backend computed each instance's software from its set, so a shared set means
 *  identical rows. */
function groupBySoftware(instances: Instance[]): Instance[][] {
  const groups = new Map<string, Instance[]>()
  for (const i of instances) {
    const g = groups.get(i.component_profile_id)
    if (g) g.push(i)
    else groups.set(i.component_profile_id, [i])
  }
  return [...groups.values()]
}

function Where({ inst }: { inst: Instance }) {
  return (
    <span className="text-xs text-text-muted">
      on{' '}
      <Link className="hover:underline" to={platformHref(inst.hosting_platform_id)}>
        {inst.hosting_platform_name}
      </Link>
      {inst.environment && `, ${inst.environment}`}
    </span>
  )
}

function instanceEditHref(editHref: string, inst: Instance) {
  return `${editHref}?instance=${encodeURIComponent(inst.instance_id)}`
}

function SingleInstance({ inst, editHref }: { inst: Instance; editHref: string }) {
  return (
    <div className="space-y-1.5">
      <div className="flex flex-wrap items-baseline gap-x-3">
        <h3 className="text-sm font-semibold">{inst.display_name}</h3>
        <Where inst={inst} />
        <Link className="ml-auto text-xs text-text-muted hover:underline" to={instanceEditHref(editHref, inst)}>
          Edit instance
        </Link>
      </div>
      <InstallationTable installations={inst.installations} caption={`${inst.display_name} software`} />
    </div>
  )
}

/** One software list for instances that run the same versions, headed by those
 *  instances so it is obvious the list applies to each of them. */
function SharedSoftware({ group, all, editHref }: { group: Instance[]; all: boolean; editHref: string }) {
  const n = group.length
  const heading = all ? `All ${n} instances run the same software` : `${n} instances run the same software`
  return (
    <section aria-label={heading} className="overflow-hidden rounded-lg border border-primary">
      <div className="space-y-3 border-b border-primary bg-primary-subtle px-4 py-3">
        <div className="flex items-center gap-3">
          <span className="inline-flex size-10 shrink-0 items-center justify-center rounded-md bg-primary text-primary-content">
            <LayersIcon className="size-5" aria-hidden />
          </span>
          <div>
            <h3 className="text-base font-semibold text-primary">{heading}</h3>
            <p className="text-xs text-text-muted">Every version below applies to each of these instances.</p>
          </div>
          <span
            className="ml-auto font-mono text-[26px] leading-none font-semibold text-primary tabular-nums"
            aria-hidden
          >
            ×{n}
          </span>
        </div>
        <ul className="flex flex-wrap gap-2" aria-label="Instances">
          {group.map((i) => (
            <li
              key={i.instance_id}
              className="flex items-baseline gap-x-2 rounded-md border border-border-strong bg-surface px-3 py-1.5"
            >
              <span className="text-sm font-semibold">{i.display_name}</span>
              <Where inst={i} />
              <Link
                className="text-xs text-text-muted hover:underline"
                to={instanceEditHref(editHref, i)}
                aria-label={`Edit ${i.display_name}`}
              >
                Edit
              </Link>
            </li>
          ))}
        </ul>
      </div>
      <div className="bg-surface">
        <InstallationTable
          installations={group[0].installations}
          caption={`Software on ${group.map((i) => i.display_name).join(', ')}`}
        />
      </div>
    </section>
  )
}
