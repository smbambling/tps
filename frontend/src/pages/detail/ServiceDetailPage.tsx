import { PencilIcon } from 'lucide-react'
import { Link, useParams } from 'react-router'

import { useServiceDetail } from '@/api/queries'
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
  if (!d) return <DetailState error={q.error} back={`/overview/services${preservedSearch('overview:services')}`} backLabel="Back to Overview" onRetry={() => void q.refetch()} />
  const s = d.service
  const editHref = `/edit/service/${encodeURIComponent(s.service_id)}`
  return (
    <div className="max-w-6xl space-y-6">
      <div className="space-y-2">
        <BackLink to={`/overview/services${preservedSearch('overview:services')}`}>Overview</BackLink>
        <PageHeader
          title={s.display_name}
          description={<MetaLine items={[`${s.instances.length} instance${s.instances.length === 1 ? '' : 's'}`, s.team_name]} />}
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
          {s.instances.map((i) => (
            <div key={i.instance_id} className="space-y-1.5">
              <div className="flex flex-wrap items-baseline gap-x-3">
                <h3 className="text-sm font-semibold">{i.display_name}</h3>
                <span className="text-xs text-text-muted">
                  on{' '}
                  <Link className="hover:underline" to={platformHref(i.hosting_platform_id)}>
                    {i.hosting_platform_name}
                  </Link>
                  {i.environment && `, ${i.environment}`}
                  {i.profile_shared_with.length > 0 &&
                    `, same software as ${i.profile_shared_with
                      .map((id) => s.instances.find((x) => x.instance_id === id)?.display_name ?? id)
                      .join(', ')}`}
                </span>
                <Link
                  className="ml-auto text-xs text-text-muted hover:underline"
                  to={`${editHref}?instance=${encodeURIComponent(i.instance_id)}`}
                >
                  Edit instance
                </Link>
              </div>
              <InstallationTable installations={i.installations} caption={`${i.display_name} software`} />
            </div>
          ))}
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
