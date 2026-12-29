import { PencilIcon } from 'lucide-react'
import { Link, useParams } from 'react-router'

import { useLabels, useProductDetail } from '@/api/queries'
import { MetaLine, PageHeader, Section } from '@/components/page/Page'
import { LIST_TEAM } from '@/components/report/listState'
import { preservedSearch } from '@/hooks/usePreservedViewState'
import { DeprecatedChartTag, LifecycleBadge, RunwayCell, VersionCell } from '@/components/report/badges'
import { BuildStageTag } from '@/components/report/BaseImageName'
import { FindingList } from '@/components/report/detail'
import { LinkButton } from '@/components/page/LinkButton'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { catalogEditHref, platformHref, serviceHref } from '@/lib/routes'

import { BackLink, DetailState } from './DetailShell'

/** D-44: support dates come from the project's newest-line policy, entered in the catalog. */
function NewestLinePolicyLink({ url }: { url: string }) {
  return (
    <a
      href={url}
      target="_blank"
      rel="noreferrer"
      className="underline decoration-dotted underline-offset-4 hover:text-primary"
      title="Each release line's support ends when the next line's first stable release ships. Opens the project's support policy."
    >
      Supported: newest release line only
    </a>
  )
}

export function ProductDetailPage() {
  const { id = '' } = useParams()
  const q = useProductDetail(id)
  const { label } = useLabels()
  const d = q.data
  if (!d) return <DetailState error={q.error} back={`/software${preservedSearch('software', LIST_TEAM)}`} backLabel="Back to Software" onRetry={() => void q.refetch()} />
  const p = d.product
  return (
    <div className="max-w-6xl space-y-6">
      <div className="space-y-2">
        <BackLink to={`/software${preservedSearch('software', LIST_TEAM)}`}>Software</BackLink>
        <PageHeader
          title={p.display_name}
          description={<MetaLine items={[label('PackageType', p.package_type), `Used in ${p.installation_count} place${p.installation_count === 1 ? '' : 's'}`, p.chart_deprecated && <DeprecatedChartTag key="dep" pageUrl={p.chart_page_url} />, p.newest_line_policy_url && <NewestLinePolicyLink key="policy" url={p.newest_line_policy_url} />]} />}
          actions={
            <LinkButton size="sm" variant="outline" to={catalogEditHref(p.product_id)}>
              <PencilIcon /> Edit in catalog
            </LinkButton>
          }
        />
      </div>
      {p.package_type === 'image' ? (
        <Section title="Needs attention">
          <p className="text-sm text-text-muted">
            A base image is never a finding itself: the products inside it are, on each image's page. Its Support ends
            below is the earliest among them.
          </p>
        </Section>
      ) : (
        <Section title="Needs attention">
          <FindingList findings={d.findings} />
        </Section>
      )}
      <Section title="Where it's used" description="Most at risk first.">
        <Table aria-label="Where it's used">
          <TableHeader>
            <TableRow>
              <TableHead>Used by</TableHead>
              <TableHead>Team</TableHead>
              <TableHead>Version</TableHead>
              <TableHead>Lifecycle</TableHead>
              <TableHead>Support ends</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {p.installations.map((u) => (
              <TableRow key={`${u.owner_type}:${u.owner_id}:${u.installation.installation_id}`}>
                <TableCell>
                  {u.owner_type === 'platform' ? (
                    <>
                      <Link className="hover:underline" to={platformHref(u.owner_id)}>
                        {u.owner_display_name}
                      </Link>
                      {u.installation.image_role === 'build' && (
                        <span className="ml-2">
                          <BuildStageTag />
                        </span>
                      )}
                    </>
                  ) : (
                    <>
                      <Link className="hover:underline" to={serviceHref(u.service_id ?? '')}>
                        {u.service_display_name}
                      </Link>
                      <span className="text-text-muted"> / {u.owner_display_name}</span>
                    </>
                  )}
                </TableCell>
                <TableCell className="text-xs">{u.team_id}</TableCell>
                <TableCell>
                  <VersionCell inst={u.installation} copy />
                </TableCell>
                <TableCell>
                  <LifecycleBadge status={u.installation.lifecycle_status} activity={u.installation.release_line_activity} showQuiet />
                </TableCell>
                <TableCell>
                  <RunwayCell
                    band={u.installation.support_ends_band}
                    date={u.installation.support_end_date}
                    rule={u.installation.support_end_rule}
                    provider={u.installation.lifecycle_provider}
                    note={u.installation.lifecycle_note}
                  />
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </Section>
    </div>
  )
}
