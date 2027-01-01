import { LayersIcon, PencilIcon } from 'lucide-react'
import { Link, useParams } from 'react-router'

import { useServiceDetail } from '@/api/queries'
import type { EvaluatedInstance, ObomHost } from '@/api/types'
import { MetaLine, PageHeader, Section } from '@/components/page/Page'
import { LIST_TEAM } from '@/components/report/listState'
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
import { groupBySoftwareSet } from '@/lib/installations'
import { platformHref, newAcceptanceHref } from '@/lib/routes'
import { LinkButton } from '@/components/page/LinkButton'
import { Abbr } from '@/components/report/Abbr'

import { BackLink, DetailState } from './DetailShell'

export function ServiceDetailPage() {
  const { id = '' } = useParams()
  const q = useServiceDetail(id)
  const d = q.data
  if (!d)
    return (
      <DetailState
        error={q.error}
        back={`/services${preservedSearch('services', LIST_TEAM)}`}
        backLabel="Back to Services"
        onRetry={() => void q.refetch()}
      />
    )
  const s = d.service
  const editHref = `/edit/service/${encodeURIComponent(s.service_id)}`
  return (
    <div className="space-y-6">
      <div className="space-y-2">
        <BackLink to={`/services${preservedSearch('services', LIST_TEAM)}`}>Services</BackLink>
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
        <Section
          title="Needs attention"
          actions={
            // D-96: the create steps, this record's findings ticked.
            d.findings.length > 0 && (
              <LinkButton size="sm" variant="outline" to={newAcceptanceHref([{ kind: 'service', id: s.service_id }])}>
                Accept risk…
              </LinkButton>
            )
          }
        >
          <FindingList findings={d.findings} />
        </Section>
        <Section title="Where to focus">
          <FocusList suggestions={d.focus} />
        </Section>
      </DetailGrid>
      <Section
        title={
          <>
            Operational bill of materials (<Abbr id="obom" />)
          </>
        }
        label="Operational bill of materials (OBOM)"
        description="Per instance, its host platform's software, then the instance's own. Host software is listed for completeness and never counts toward this service."
      >
        <div className="space-y-5">
          {groupBySoftwareSet(s.instances).map((group) =>
            group.length === 1 ? (
              <SingleInstance key={group[0].instance_id} inst={group[0]} editHref={editHref} hosts={d.hosts} />
            ) : (
              <SharedSoftware
                key={group[0].software_group || group[0].component_profile_id}
                group={group}
                all={group.length === s.instances.length}
                editHref={editHref}
                hosts={d.hosts}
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

/** The host platforms of a group of instances, each once, naming the instances on it when
 *  they don't all share one host. */
function HostSoftware({ group, hosts }: { group: Instance[]; hosts: ObomHost[] }) {
  const ids = [...new Set(group.map((i) => i.hosting_platform_id))]
  return (
    <>
      {ids.map((id) => {
        const host = hosts.find((h) => h.platform_id === id)
        const on = group.filter((i) => i.hosting_platform_id === id)
        const name = host?.display_name ?? on[0].hosting_platform_name
        return (
          <div key={id} className="space-y-1.5">
            <h4 className="text-xs font-medium text-text-muted">
              Host platform <span className="text-text">{name}</span>
              {ids.length > 1 && `, for ${on.map((i) => i.display_name).join(', ')}`}
            </h4>
            {host ? (
              <InstallationTable installations={host.installations} caption={`${name} host software`} />
            ) : (
              <p className="text-sm text-text-muted">No software recorded.</p>
            )}
          </div>
        )
      })}
    </>
  )
}

/** D-74: the builds an instance's containers run head their contents, each from the base or
 * added; the heading names each container and its build. */
function InstanceSoftware({ inst, caption }: { inst: Instance; caption: string }) {
  const containers = inst.containers ?? []
  return (
    <div className="space-y-1.5">
      <h4 className="text-xs font-medium text-text-muted">
        Instance software
        {containers.length > 0 && ', runs '}
        {containers.map((c, n) => (
          <span key={c.name}>
            {n > 0 && ', '}
            <span className="font-mono text-text">{c.name}</span> on{' '}
            <span className="font-mono text-text">{c.reference}</span>
            {c.own && ' (its own build)'}
          </span>
        ))}
      </h4>
      {containers
        .filter((c) => c.problem)
        .map((c) => (
          <p key={c.name} role="status" className="text-xs text-warning">
            <span className="font-mono">{c.name}</span>: {c.problem}
          </p>
        ))}
      <InstallationTable installations={inst.installations} baseImages={inst.base_images} caption={caption} />
    </div>
  )
}

function SingleInstance({ inst, editHref, hosts }: { inst: Instance; editHref: string; hosts: ObomHost[] }) {
  return (
    <div className="space-y-1.5">
      <div className="flex flex-wrap items-baseline gap-x-3">
        <h3 className="text-sm font-semibold">{inst.display_name}</h3>
        <Where inst={inst} />
        <Link className="ml-auto text-xs text-text-muted hover:underline" to={instanceEditHref(editHref, inst)}>
          Edit instance
        </Link>
      </div>
      <div className="space-y-3">
        <HostSoftware group={[inst]} hosts={hosts} />
        <InstanceSoftware inst={inst} caption={`${inst.display_name} software`} />
      </div>
    </div>
  )
}

/** One software list for instances that run the same versions, headed by those
 *  instances so it is obvious the list applies to each of them. */
function SharedSoftware({
  group,
  all,
  editHref,
  hosts,
}: {
  group: Instance[]
  all: boolean
  editHref: string
  hosts: ObomHost[]
}) {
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
            <p className="text-xs text-text-muted">Every instance version below applies to each of these instances.</p>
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
      <div className="space-y-3 bg-surface px-4 py-3">
        <HostSoftware group={group} hosts={hosts} />
        <InstanceSoftware
          inst={group[0]}
          caption={`Software on ${group.map((i) => i.display_name).join(', ')}`}
        />
      </div>
    </section>
  )
}
