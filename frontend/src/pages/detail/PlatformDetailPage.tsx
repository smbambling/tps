import { PencilIcon } from 'lucide-react'
import { Link, useParams } from 'react-router'

import { useLabels, usePlatformDetail } from '@/api/queries'
import { MetaLine, PageHeader, Section } from '@/components/page/Page'
import { BandBadge, LifecycleBadge } from '@/components/report/badges'
import {
  AssessmentFacts,
  DetailGrid,
  FactList,
  FindingList,
  FocusList,
  InstallationTable,
  StatusSummary,
  WorkFacts,
} from '@/components/report/detail'
import { LIST_TEAM } from '@/components/report/listState'
import { preservedSearch } from '@/hooks/usePreservedViewState'
import { serviceHref, newAcceptanceHref } from '@/lib/routes'
import { LinkButton } from '@/components/page/LinkButton'

import { BackLink, DetailState } from './DetailShell'

export function PlatformDetailPage() {
  const { id = '' } = useParams()
  const q = usePlatformDetail(id)
  const { label } = useLabels()
  const d = q.data
  if (!d) return <DetailState error={q.error} back={`/platforms${preservedSearch('platforms', LIST_TEAM)}`} backLabel="Back to Platforms" onRetry={() => void q.refetch()} />
  const p = d.platform
  return (
    <div className="space-y-6">
      <div className="space-y-2">
        <BackLink to={`/platforms${preservedSearch('platforms', LIST_TEAM)}`}>Platforms</BackLink>
        <PageHeader
          title={p.display_name}
          description={<MetaLine items={[label('PlatformCategory', p.category), label('PlatformModel', p.platform_model), p.team_name]} />}
          actions={
            <LinkButton size="sm" to={`/edit/platform/${encodeURIComponent(p.platform_id)}`}>
              <PencilIcon /> Edit
            </LinkButton>
          }
        />
        <StatusSummary risk={p} />
      </div>
      <DetailGrid>
        <Section
          title="Needs attention"
          actions={
            // D-96: the create steps, this record's findings ticked.
            d.findings.length > 0 && (
              <LinkButton size="sm" variant="outline" to={newAcceptanceHref([{ kind: 'platform', id: p.platform_id }])}>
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
        title="Software"
        description="What runs on this platform itself. Services hosted here keep their own software."
      >
        <InstallationTable installations={p.installations} caption="Platform software" />
      </Section>
      <DetailGrid>
        <Section title="Assessment">
          <AssessmentFacts assessment={p.assessment} />
        </Section>
        <Section
          title="Completed work"
          description={p.jira_component ? `Jira component ${p.jira_component}` : 'No Jira component set'}
        >
          <WorkFacts work={d.work} />
        </Section>
      </DetailGrid>
      <Section
        title="Hosted services"
        description="Listed for context; their risk is not counted against this platform."
      >
        {d.hosted.length === 0 ? (
          <p className="text-sm text-text-muted">No service instances run here.</p>
        ) : (
          <FactList
            items={d.hosted.map((h) => [
              h.instance_display_name,
              <span key={h.instance_id} className="inline-flex items-center gap-2">
                <Link className="hover:underline" to={serviceHref(h.service_id)}>
                  {h.service_display_name}
                </Link>
                <LifecycleBadge status={h.lifecycle_status} />
                <span className="text-xs text-text-muted">Support ends</span>
                <BandBadge band={h.support_ends_band} />
              </span>,
            ])}
          />
        )}
      </Section>
    </div>
  )
}
