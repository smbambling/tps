import type { ReactNode } from 'react'
import { Link } from 'react-router'

import { useLabels } from '@/api/queries'
import type { UpgradeRow, UpgradesDue } from '@/api/types'
import { CellTip, NameLink } from '@/components/page/CellTip'
import { displayVersion, formatMonth, plural, shortVersion } from '@/lib/format'
import { listHref, productHref } from '@/lib/routes'
import { cn } from '@/lib/utils'

import { BandIcon, ColumnHeader, DiamondIcon } from './badges'
import { StatusIcon } from './Status'
import { UpdateIcon } from './SummaryCards'
import { TOOLTIPS } from './tooltips'

/**
 * Upgrades due on Priorities (D-53): installed versions that need upgrade work, by band, most
 * urgent first, with the records each runs on and its update target. Bands, order, months, the
 * first five, the total and the target's link are the backend's (domain/upgrades.py); this only
 * lays them out. "All N upgrades on Software" opens the Software page filtered to the same set.
 *
 * Fit to width (D-38, container widths): below 36rem the Records column folds into the Software
 * cell's muted line.
 */
export function UpgradesDuePanel({ data, team_id }: { data: UpgradesDue; team_id: string }) {
  const { label } = useLabels()
  const shown = data.groups.reduce((n, g) => n + g.rows.length, 0)
  const all = listHref('software', { team_id, upgrades: true })
  return (
    <section aria-labelledby="upgrades-due" className="flex min-w-0 scroll-mt-6 flex-col gap-3 rounded-lg border bg-surface p-4">
      <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
        <h2 id="upgrades-due" className="text-base font-semibold">
          <ColumnHeader tip={TOOLTIPS.upgradesDue}>Upgrades due</ColumnHeader>
          <span className="ml-2 text-xs font-normal text-text-muted">
            <span className="font-mono tabular-nums">{data.count}</span> {data.count === 1 ? 'version' : 'versions'}, most
            urgent first
          </span>
        </h2>
        {data.count > 0 && (
          <Link to={all} className="text-xs text-primary hover:underline">
            All {data.count} {data.count === 1 ? 'upgrade' : 'upgrades'} on Software
          </Link>
        )}
      </div>
      {data.count === 0 ? (
        <p className="text-sm text-text-muted">No installed version needs an upgrade.</p>
      ) : (
        <div className="@container">
          <table className="w-full table-fixed text-[13px]">
            <colgroup>
              <col className="w-[28%] @max-xl:w-[44%]" />
              <col className="w-[26%] @max-xl:hidden" />
              <col />
              <col className="w-[18%] @max-xl:w-[22%]" />
            </colgroup>
            <thead>
              <tr>
                <th scope="col" className={TH}>
                  Software
                </th>
                <th scope="col" className={cn(TH, '@max-xl:hidden')}>
                  <ColumnHeader tip={TOOLTIPS.upgradeRunsOn}>Runs on</ColumnHeader>
                </th>
                <th scope="col" className={TH}>
                  <ColumnHeader tip={TOOLTIPS.upgradeStatus}>Status</ColumnHeader>
                </th>
                <th scope="col" className={TH}>
                  <ColumnHeader tip={TOOLTIPS.upgradeTo}>Upgrade to</ColumnHeader>
                </th>
              </tr>
            </thead>
            {data.groups.map((g) => (
              <tbody key={g.band}>
                <tr>
                  <th scope="colgroup" colSpan={4} className="border-t px-3 pt-3 pb-1 text-left text-xs font-semibold @max-xl:px-2">
                    <span>{label('UpgradeBand', g.band)}</span>
                    <span className="ml-2 font-normal text-text-muted">
                      <span className="font-mono tabular-nums">{g.count}</span> {g.count === 1 ? 'version' : 'versions'}
                    </span>
                  </th>
                </tr>
                {g.rows.map((r) => (
                  <Row key={`${r.product_id}:${r.version ?? ''}`} row={r} />
                ))}
              </tbody>
            ))}
          </table>
        </div>
      )}
      {data.count > shown && (
        <div className="flex flex-wrap items-center gap-3 text-xs text-text-muted">
          <span>
            Showing the <span className="font-mono tabular-nums">{shown}</span> most urgent of{' '}
            <span className="font-mono tabular-nums">{data.count}</span> versions
          </span>
        </div>
      )}
    </section>
  )
}

const TH = 'h-[34px] whitespace-nowrap bg-surface-muted px-3 text-left text-xs font-medium text-text-muted @max-xl:px-2'
const TD = 'border-t px-3 py-2 align-top @max-xl:px-2'

const recordsText = (r: UpgradeRow) => r.records.map((x) => x.display_name).join(', ')

function Row({ row: r }: { row: UpgradeRow }) {
  const { label } = useLabels()
  const criticality = label('BusinessCriticality', r.business_criticality)
  const count = plural(r.records.length, 'record')
  return (
    <tr className="hover:bg-surface-muted">
      <th scope="row" className={cn(TD, 'text-left font-normal')}>
        <span className="flex min-w-0 items-baseline gap-1.5">
          <NameLink className="font-medium" to={productHref(r.product_id)}>
            {r.product_display_name}
          </NameLink>
          <span className="shrink-0 font-mono text-xs">{r.version ? displayVersion(r.version) : 'Not recorded'}</span>
        </span>
        <span className="block text-xs text-text-muted @xl:hidden">
          {count}, {criticality}
        </span>
      </th>
      <td className={cn(TD, '@max-xl:hidden')}>
        <CellTip text={recordsText(r)}>{recordsText(r)}</CellTip>
        <span className="block text-xs text-text-muted">
          {count}, {criticality}
        </span>
      </td>
      <td className={cn(TD, 'text-xs')}>
        <Status row={r} />
      </td>
      <td className={cn(TD, 'font-mono text-xs')}>
        <Target row={r} />
      </td>
    </tr>
  )
}

/** The band's shape and word, with the end month and the backend's months past or until it. */
function Status({ row: r }: { row: UpgradeRow }) {
  const d = r.support_end_date
  const when = d && r.months !== null ? `${formatMonth(d, { year: true })}, ${r.band === 'past_end' ? '' : 'in '}${r.months} mo` : null
  const spoken = d && r.months !== null ? `${formatMonth(d, { long: true })}, ${plural(r.months, 'month')} ${r.band === 'past_end' ? 'ago' : 'from now'}` : null
  switch (r.band) {
    case 'past_end':
      return (
        <Line icon={d ? <BandIcon band={r.support_ends_band} /> : <StatusIcon tone="error" />}>
          {when ? <Spoken text={`Ended ${spoken}`}>Ended {when}</Spoken> : 'EOL, no date'}
        </Line>
      )
    case 'ends_soon':
      return (
        <Line icon={<BandIcon band={r.support_ends_band} />}>
          <Spoken text={`Ends ${spoken}`}>Ends {when}</Spoken>
        </Line>
      )
    case 'likely_unsupported':
      return (
        <CellTip inline text={r.release_line_chip ?? 'Likely unsupported'} className="inline-flex items-center gap-1 text-warning">
          <DiamondIcon />
          <span>Likely unsupported</span>
        </CellTip>
      )
    default:
      return (
        <Line icon={<UpdateIcon />}>
          Update available
          {d && <span className="text-text-muted">, support ends {formatMonth(d, { year: true })}</span>}
        </Line>
      )
  }
}

function Line({ icon, children }: { icon: ReactNode; children: ReactNode }) {
  return (
    <span className="inline-flex items-center gap-1">
      {icon}
      <span className="tabular-nums">{children}</span>
    </span>
  )
}

function Spoken({ text, children }: { text: string; children: ReactNode }) {
  return (
    <>
      <span className="sr-only">{text}</span>
      <span aria-hidden>{children}</span>
    </>
  )
}

/** The confirmed update target, linking to the backend's release page (D-49); never built here. */
function Target({ row: r }: { row: UpgradeRow }) {
  if (!r.update_to) return <span className="font-sans text-text-muted">No newer release known</span>
  const to = shortVersion(r.update_to)
  const what = r.update_basis === 'chart' && r.chart_version ? `chart ${r.chart_version} brings ${to}` : `upgrade to ${to}`
  return (
    <span className="inline-flex min-w-0 flex-wrap items-baseline gap-x-1.5">
      {r.update_to_url ? (
        <a
          href={r.update_to_url}
          target="_blank"
          rel="noreferrer"
          className="text-primary hover:underline"
          aria-label={`${what}, release page (opens in a new tab)`}
        >
          → {to}
        </a>
      ) : (
        <span className="text-primary" aria-label={what}>
          → {to}
        </span>
      )}
      {r.update_basis === 'chart' && r.chart_version && <span className="font-sans text-text-muted">chart {r.chart_version}</span>}
    </span>
  )
}
