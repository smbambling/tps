import { ClockIcon, CopyIcon, ExternalLinkIcon, InfoIcon } from 'lucide-react'
import type { ReactNode } from 'react'
import { Link } from 'react-router'
import { toast } from 'sonner'

import { useLabels } from '@/api/queries'
import type {
  EvaluatedBaseImage,
  EvaluatedInstallation,
  Finding,
  ImageUpdate,
  LifecycleStatus,
  ReleaseLineActivity,
  ReportRollup,
  SupportEndRule,
  SupportEndsBand,
  UpdateItem,
} from '@/api/types'
import { Tooltip, TooltipContent, TooltipTrigger } from '@/components/ui/tooltip'
import { displayVersion, findingWhere, shortVersion } from '@/lib/format'
import { imageName } from '@/lib/installations'
import { findSourcesHref } from '@/lib/routes'
import { cn } from '@/lib/utils'

import { StatusBadge, StatusIcon, StatusText } from './Status'
import { TipBody } from './TipBody'
import { TOOLTIPS, type Tip } from './tooltips'
import { BAND_TONE, LIFECYCLE_TONE } from './statusTone'

/** The support-ends shape for a band, named by the backend's band label. */
export function BandIcon({ band, className }: { band: SupportEndsBand; className?: string }) {
  const { label } = useLabels()
  return (
    <span role="img" aria-label={label('SupportEndsBand', band)} className={cn('inline-flex', className)}>
      <StatusIcon tone={BAND_TONE[band]} />
    </span>
  )
}

/** The support-ends band as a badge (colour + shape + word), for a place with no date. */
export function BandBadge({ band }: { band: SupportEndsBand }) {
  const { label } = useLabels()
  const word = label('SupportEndsBand', band)
  return <StatusBadge tone={BAND_TONE[band]} word={word} label={`Support ends: ${word}`} />
}

/**
 * One finding as a line of text that wraps like prose: band shape, "Product 1.2: Support
 * ended (date) on instance". Used by Needs attention and Where to focus.
 */
export function FindingText({ finding: f }: { finding: Finding }) {
  const { label } = useLabels()
  const where = findingWhere(f)
  return (
    <span className="text-xs">
      <BandIcon band={f.support_ends_band} className="mr-1 align-[-2px]" />
      {f.product_display_name}
      {f.recorded_version && ` ${displayVersion(f.recorded_version)}`}: {label('FindingCode', f.code)}
      {f.support_end_date && <span className="tabular-nums text-text-muted"> ({f.support_end_date})</span>}
      {where && <span className="text-text-muted"> {where}</span>}
    </span>
  )
}

const ROLLUP_BANDS: [SupportEndsBand, keyof ReportRollup][] = [
  ['red', 'red_count'],
  ['amber', 'amber_count'],
  ['green', 'green_count'],
  ['gray', 'gray_count'],
  ['open', 'open_count'],
]

/** The backend's support-ends rollup as "2 EOL  1 Ends soon  9 Supported"; zero counts hidden. */
export function RollupCounts({ rollup }: { rollup: ReportRollup }) {
  const { label } = useLabels()
  const parts = ROLLUP_BANDS.filter(([, k]) => rollup[k] > 0)
  if (parts.length === 0) return <span className="text-xs text-text-muted">No software</span>
  return (
    <span className="inline-flex items-center gap-3 whitespace-nowrap text-xs">
      {parts.map(([band, k]) => (
        <StatusText key={band} tone={BAND_TONE[band]}>
          <span className="font-mono tabular-nums">{rollup[k]}</span> {label('SupportEndsBand', band)}
        </StatusText>
      ))}
    </span>
  )
}

/**
 * Lifecycle status: shape, colour and the backend's label. Beside an Unknown status, the
 * release line activity the backend inferred (D-36): a Quiet line chip or a Likely
 * unsupported badge. Neither changes the status.
 */
export function LifecycleBadge({
  status,
  activity,
  showQuiet = false,
}: {
  status: LifecycleStatus
  activity?: ReleaseLineActivity | null
  /** D-49: the Quiet line chip shows on record pages only; Likely unsupported shows everywhere. */
  showQuiet?: boolean
}) {
  const { label } = useLabels()
  const text = label('LifecycleStatus', status)
  const badge = <StatusBadge tone={LIFECYCLE_TONE[status]} word={text} label={`Lifecycle: ${text}`} />
  if (status !== 'unknown' || !activity?.tier) return badge
  if (activity.tier === 'quiet' && !showQuiet) return badge
  return (
    <span className="inline-flex items-center gap-1.5 whitespace-nowrap">
      {badge}
      <ReleaseLineMark activity={activity} />
    </span>
  )
}

/** The diamond: Likely unsupported's own shape, apart from the EOL octagon and Ends soon triangle. */
export function DiamondIcon() {
  return (
    <svg viewBox="0 0 12 12" aria-hidden className="size-3 shrink-0" data-shape="diamond">
      <path d="M6 0.8l5.2 5.2L6 11.2 0.8 6z" fill="none" stroke="currentColor" strokeWidth="1.5" />
    </svg>
  )
}

/** D-36: the backend's tier, chip text and hover text for a release line; facts only. */
export function ReleaseLineMark({ activity }: { activity: ReleaseLineActivity }) {
  const { label } = useLabels()
  if (!activity.tier) return null
  const likely = activity.tier === 'likely_unsupported'
  const word = likely ? label('ReleaseLineTier', activity.tier) : (activity.chip ?? label('ReleaseLineTier', activity.tier))
  return (
    <Tooltip>
      <TooltipTrigger
        render={<span tabIndex={0} />}
        className={cn(
          'inline-flex h-5 cursor-help items-center gap-1 rounded-sm px-1.5 text-xs whitespace-nowrap',
          likely ? 'bg-warning-subtle font-medium text-warning' : 'border text-text-muted',
          'group-data-[fit-icons]/table:px-1',
        )}
        aria-label={`${likely ? word : label('ReleaseLineTier', activity.tier)}: ${activity.note ?? activity.chip ?? ''}`}
        data-tier={activity.tier}
      >
        {likely ? <DiamondIcon /> : <ClockIcon aria-hidden className="hidden size-3 group-data-[fit-icons]/table:inline" />}
        <span className="group-data-[fit-icons]/table:sr-only">{word}</span>
      </TooltipTrigger>
      <TooltipContent className="max-w-sm">
        {likely && activity.chip && <p className="font-medium">{activity.chip}</p>}
        <p>{activity.note}</p>
      </TooltipContent>
    </Tooltip>
  )
}

/** One update as a line, worded as the Version column (D-39): "IRRd 4.2.7 → 4.2.9 (4.5.6)",
 * with the chart for chart-owned software (D-34): "Prometheus 3.17.0 → 3.18.0 (3.19.0) with chart 96.10.0". */
function updateLine(
  x: Pick<UpdateItem, 'product_display_name' | 'recorded_version' | 'update_to' | 'update_basis' | 'chart_version' | 'newer_line_release' | 'unconfirmed' | 'rebuild_of'> &
    Partial<Pick<UpdateItem, 'ships'>>,
): string {
  const chart = x.update_basis === 'chart'
  const from = `${x.product_display_name} ${x.recorded_version ? displayVersion(x.recorded_version) : ''}`
  // D-72: an image whose tags weren't checked while its contents have newer versions.
  if (x.unconfirmed) return `${from}: newer contents, tags not checked`
  // D-84: no newer tag; a re-pull of the same tag ships a newer content.
  if (!x.update_to && x.ships)
    return `${from}: re-pull, ships ${x.ships}${x.newer_line_release ? ` (${shortVersion(x.newer_line_release)})` : ''}${x.rebuild_of ? `, rebuild ${x.rebuild_of}` : ''}`
  // D-80: a newer release line only, in the parentheses style: "RHEL 8.10 (10.3)".
  if (!x.update_to)
    return x.newer_line_release
      ? `${from} (${shortVersion(x.newer_line_release)})${x.rebuild_of ? `, rebuild ${x.rebuild_of}` : ''}`
      : `${from}: newer contents, tags not checked`
  return `${from} → ${shortVersion(x.update_to)}${
    x.newer_line_release ? ` (${shortVersion(x.newer_line_release)})` : ''
  }${chart ? ` with chart ${x.chart_version}` : ''}${x.rebuild_of ? `, rebuild ${x.rebuild_of}` : ''}`
}

/** D-37: "N updates" from the backend's count; hover or focus lists each one. */
export function UpdatesCount({
  count,
  items,
  name,
  compact = false,
}: {
  count: number
  items: (Pick<
    UpdateItem,
    | 'installation_id'
    | 'product_display_name'
    | 'recorded_version'
    | 'update_to'
    | 'update_basis'
    | 'chart_version'
    | 'newer_line_release'
    | 'unconfirmed'
    | 'rebuild_of'
  > &
    Partial<Pick<UpdateItem, 'ships'>>)[]
  name: string
  /** Just the number (compact cells). */
  compact?: boolean
}) {
  if (count === 0 || items.length === 0) {
    return compact ? <span className="text-text-muted">{count}</span> : null
  }
  const text = compact ? String(count) : `${count} ${count === 1 ? 'update' : 'updates'}`
  return (
    <Tooltip>
      <TooltipTrigger
        render={<button type="button" />}
        className={cn(
          'cursor-help rounded-sm px-1 underline decoration-dotted underline-offset-4 hover:text-primary',
          !compact && 'text-xs text-primary',
        )}
        aria-label={`${count} ${count === 1 ? 'update' : 'updates'} for ${name}: ${items.map(updateLine).join('; ')}`}
      >
        {compact ? text : <span className="font-mono tabular-nums">{count}</span>}
        {!compact && ` ${count === 1 ? 'update' : 'updates'}`}
      </TooltipTrigger>
      <TooltipContent align="end" className="max-w-sm">
        <ul className="space-y-0.5 font-mono text-xs">
          {items.map((x) => (
            <li key={x.installation_id}>{updateLine(x)}</li>
          ))}
        </ul>
      </TooltipContent>
    </Tooltip>
  )
}

/** Support-ends date with its status badge; the rule and source are in the title. */
export function RunwayCell({
  band,
  date,
  rule,
  provider,
  note,
  showDate = true,
}: {
  band: SupportEndsBand
  date: string | null
  rule?: SupportEndRule | null
  provider?: string | null
  /** Derived provenance from the backend (D-44 newest-line policy), shown in place of the source. */
  note?: string | null
  showDate?: boolean
}) {
  const { label } = useLabels()
  const bandText = label('SupportEndsBand', band)
  const ruleText = rule ? label('SupportEndRule', rule) : null
  const source = [ruleText && `Set by: ${ruleText}`, note ?? (provider && `Source: ${provider}`)]
    .filter(Boolean)
    .join('\n')
  const name = `Support ends: ${date ?? 'no date'} (${bandText}${ruleText ? `, ${ruleText}` : ''}${note ? `. ${note}` : provider ? `, ${provider}` : ''})`
  const body = (
    <>
      {showDate && (
        <span className={cn('w-[10ch] font-mono text-xs', !date && 'text-text-muted')}>{date ?? 'No date'}</span>
      )}
      <StatusBadge tone={BAND_TONE[band]} word={bandText} label={`Support ends: ${bandText}`} fitIcon={showDate} />
    </>
  )
  const cls = 'inline-flex items-center gap-2 whitespace-nowrap'
  if (!source)
    return (
      <span className={cls} aria-label={name}>
        {body}
      </span>
    )
  // The rule and source are a focusable tooltip, never a bare `title` (DESIGN §4).
  return (
    <Tooltip>
      <TooltipTrigger render={<span tabIndex={0} />} className={cn(cls, 'cursor-help')} aria-label={name}>
        {body}
      </TooltipTrigger>
      <TooltipContent className="whitespace-pre-line">{source}</TooltipContent>
    </Tooltip>
  )
}

/**
 * Version with the update inline, as the backend decided it (D-39): `4.2.7 → 4.2.9 (4.5.6)` on a
 * maintained line (the parentheses are the newer release line, grey; D-80 counts it), `8.10 (10.3)`
 * on the newest of its line, `3.17.0 → 3.18.0` when the line isn't maintained. The hover names
 * the deciding step. A leading `v` is dropped for display. Fixed slot widths line versions and
 * arrows up down a column. Build metadata is dropped from release names; the hover has them in full.
 * A chart-owned component's arrow is its chart's upgrade (D-34); with no chart comparison it
 * shows "No chart comparison", linking to where its releases are published when known.
 */
export function VersionCell({
  inst,
  copy = false,
  image,
}: {
  /** D-49: a copy button for the target version (record pages and expanded rows only). */
  copy?: boolean
  /** D-72: a content's image, for "Upgrade the image" (its newer tag and tags page). */
  image?: Pick<EvaluatedBaseImage, 'update_to' | 'tags_url' | 'reference' | 'tag'>
  inst: Pick<EvaluatedInstallation, 'recorded_version' | 'update_to' | 'version_complete'> &
    Partial<
      Pick<
        EvaluatedInstallation,
        | 'release_provider'
        | 'provenance'
        | 'evidence_validity'
        | 'release_line'
        | 'latest_in_line'
        | 'newest_stable'
        | 'newer_line_release'
        | 'update_reason'
        | 'currency_band'
        | 'update_basis'
        | 'chart_version'
        | 'currency_note'
        | 'releases_url'
        | 'update_to_url'
        | 'product_id'
        | 'kind'
        | 'image_update'
        | 'tags_not_checked'
        | 'newer_line_update'
        | 'ships'
        | 'distro_note'
        | 'distro_note_hover'
      >
    >
}) {
  const { label } = useLabels()
  if (inst.image_update) return <ImageUpdateCell inst={inst} update={inst.image_update} image={image} />
  const stale = inst.evidence_validity === 'stale-chart-context'
  const { update_to, latest_in_line, newest_stable, release_line, newer_line_release } = inst
  const chart = inst.update_basis === 'chart'
  // D-72: a base image's tag compares with its registry's tags, not with releases.
  const tags = inst.kind === 'base_image'
  const noChart = chart && inst.currency_band === 'gray' && !stale
  const extraLabel = newer_line_release
    ? `${chart ? 'Newest upstream release' : 'Newer release line'}: ${shortVersion(newer_line_release)}`
    : null
  const newerLine = newer_line_release ? (
    <span role="img" aria-label={extraLabel ?? undefined} className="text-text-muted group-data-[fit]/table:hidden">
      <span aria-hidden>({shortVersion(newer_line_release)})</span>
    </span>
  ) : null
  const title = [
    inst.provenance && inst.provenance !== 'manual'
      ? `Version from: ${label('VersionProvenance', inst.provenance)}`
      : null,
    // Chart basis: the chart comparison (D-34). Upstream: the reason a chart's component
    // compares with upstream, or the custom-chart sentence on a chart row (D-44), then D-39's step.
    inst.currency_note,
    chart ? null : inst.update_reason,
    update_to && !chart ? `Update: ${displayVersion(update_to)}` : null,
    release_line
      ? `${chart ? 'Upstream newest' : 'Newest'} in ${release_line}: ${displayVersion(latest_in_line ?? inst.recorded_version ?? '')}${latest_in_line ? '' : ' (this version)'}`
      : null,
    release_line
      ? `${chart ? 'Upstream newest' : 'Newest'} release overall: ${displayVersion(newest_stable ?? latest_in_line ?? inst.recorded_version ?? '')}`
      : null,
    newer_line_release && !chart
      ? `${shortVersion(newer_line_release)} is in a newer release line${inst.newer_line_update ? ': counted in Updates available' : ''}`
      : null,
    noChart && inst.releases_url ? `Check releases by hand: ${inst.releases_url}` : null,
    noChart && !inst.releases_url ? 'No releases page known: Find sources in the catalog.' : null,
    inst.release_provider && !tags
      ? `${chart ? 'Compared with' : 'Releases'}: ${inst.release_provider}`
      : null,
  ]
    .filter(Boolean)
    .join('\n')
  // Same text as shown: no leading v (D-37), no build metadata.
  const arrowTo = update_to ? shortVersion(update_to) : ''
  const arrowLabel = chart
    ? `chart ${inst.chart_version} brings ${arrowTo}`
    : `update available to ${arrowTo}`
  // D-49: the backend's link for the target; the frontend never builds one from a version.
  const url = update_to ? (inst.update_to_url ?? null) : null
  const noChartChip = 'inline-flex h-5 items-center rounded-sm border px-1.5 font-sans text-text-muted'
  // D-84: no newer tag, but a re-pull of the same tag ships a newer content (its build steps).
  const ships = tags && !update_to && inst.ships ? inst.ships : null
  const shipsLabel = ships ? `Re-pull ${inst.recorded_version ?? ''}: ships ${ships}` : null
  return (
    <span className="inline-flex items-center gap-1.5 whitespace-nowrap font-mono text-xs">
      <VersionHover
        title={title}
        label={`${inst.recorded_version ? displayVersion(inst.recorded_version) : 'Not recorded'}${update_to ? `, ${arrowLabel}` : ''}${shipsLabel ? `, ${shipsLabel}` : ''}`}
        link={
          url
            ? { href: url, text: tags ? `Open the ${inst.release_provider ?? 'registry'} tags page` : `Open the ${arrowTo} release page` }
            : null
        }
      >
        <span className="min-w-[8ch] group-data-[fit-tight]/table:min-w-0">
          {inst.recorded_version ? (
            tags && update_to ? (
              <Target
                text={displayVersion(inst.recorded_version)}
                shared={sharedSuffix(arrowTo, displayVersion(inst.recorded_version))}
                step="icons"
              />
            ) : (
              displayVersion(inst.recorded_version)
            )
          ) : (
            <span className="font-sans text-text-muted">Not recorded</span>
          )}
          {/* An image's version is its tag: a chip says so, as a base row's "base". */}
          {tags && inst.recorded_version && (
            <span
              aria-label="Image tag"
              className="ml-1.5 inline-flex h-5 items-center rounded-md border px-1.5 font-sans text-text-muted group-data-[fit]/table:hidden"
            >
              tag
            </span>
          )}
        </span>
        <span className="min-w-[11ch] group-data-[fit-tight]/table:min-w-0">
          {/* D-84: what a re-pull of the same tag ships takes the target's place. */}
          {ships && (
            <span className="text-primary" aria-label={shipsLabel ?? undefined}>
              <span className="font-sans">Re-pull: ships </span>
              {ships}
            </span>
          )}
          {/* No update: the newer line takes the target's place, so it sits by the version. */}
          {!update_to && !ships && newerLine}
          {update_to &&
            (url ? (
              <a
                href={url}
                target="_blank"
                rel="noreferrer"
                className="text-primary hover:underline"
                aria-label={`${arrowLabel}, ${tags ? 'tags page' : 'release page'} (opens in a new tab)`}
              >
                → <Target text={arrowTo} shared={tags ? sharedSuffix(inst.recorded_version, arrowTo) : ''} />
              </a>
            ) : (
              <span className="text-primary" aria-label={arrowLabel}>
                → <Target text={arrowTo} shared={tags ? sharedSuffix(inst.recorded_version, arrowTo) : ''} />
              </span>
            ))}
        </span>
      </VersionHover>
      {copy && update_to && <CopyVersion version={arrowTo} />}
      {(update_to || ships) && newerLine}
      {tags && inst.distro_note && <DistroNoteTag note={inst.distro_note} source={inst.distro_note_hover ?? null} />}
      {noChart &&
        (inst.releases_url ? (
          <a
            href={inst.releases_url}
            target="_blank"
            rel="noreferrer"
            className={cn(noChartChip, 'hover:underline')}
            aria-label={`No chart comparison. ${inst.currency_note ?? ''} Opens the releases page.`}
          >
            No chart comparison
          </a>
        ) : inst.product_id ? (
          <Link
            to={findSourcesHref(inst.product_id)}
            className={cn(noChartChip, 'hover:underline')}
            aria-label={`No chart comparison. ${inst.currency_note ?? ''} Find sources in the catalog.`}
          >
            No chart comparison
          </Link>
        ) : (
          <span className={noChartChip}>No chart comparison</span>
        ))}
      {inst.tags_not_checked && <TagsNotChecked reason={inst.tags_not_checked} />}
      {stale && (
        <StatusBadge
          tone="neutral"
          word="Stale"
          label="Stale chart context: the chart changed since this version was discovered"
          className="font-sans"
        />
      )}
      {!inst.version_complete && (
        <span role="img" aria-label="Version lacks its distribution revision (advisory)" title="Missing distribution revision">
          <StatusIcon tone="warning" />
        </span>
      )}
    </span>
  )
}

/** An image tag's suffix that the newer tag shares (`-bullseye` in 14.3-bullseye → 14.18-bullseye). */
function sharedSuffix(from: string | null | undefined, to: string): string {
  const i = to.indexOf('-')
  if (i < 0 || !from) return ''
  const suffix = to.slice(i)
  return from.endsWith(suffix) ? suffix : ''
}

/** An image tag with its shared suffix (`-bullseye`), which hides as the table shrinks to fit
 * (DESIGN §4): the newer tag's at step 2, the installed tag's at step 3. The full tags stay in
 * the hover, the accessible name and Copy. */
function Target({ text, shared, step = 'tight' }: { text: string; shared: string; step?: 'tight' | 'icons' }) {
  if (!shared) return <>{text}</>
  return (
    <>
      {text.slice(0, text.length - shared.length)}
      <span className={step === 'tight' ? 'group-data-[fit-tight]/table:hidden' : 'group-data-[fit-icons]/table:hidden'}>
        {shared}
      </span>
    </>
  )
}

const IMAGE_UPDATE: Record<ImageUpdate, Tip> = {
  upgrade_image: TOOLTIPS.upgradeImage,
  no_newer_tag: TOOLTIPS.noNewerTag,
  tags_not_checked: TOOLTIPS.checkTheImage,
}

/** D-72: a content's newer version comes with its image, so its cell shows the version alone
 * (user, 2026-12-29: no indicator beside it; the image row carries the upgrade). The hover
 * keeps the newer upstream version and what the image's tags show; no arrow or copy button. */
function ImageUpdateCell({
  inst,
  update,
  image,
}: {
  inst: Pick<EvaluatedInstallation, 'recorded_version' | 'update_to'>
  update: ImageUpdate
  image?: Pick<EvaluatedBaseImage, 'update_to' | 'tags_url' | 'reference' | 'tag'>
}) {
  const tip = IMAGE_UPDATE[update]
  const newer = inst.update_to ? shortVersion(inst.update_to) : null
  const target = update === 'upgrade_image' && image?.update_to ? shortVersion(image.update_to) : null
  const title = [
    newer ? `Newer upstream: ${newer}` : null,
    tip.text,
    target && image ? `Upgrade ${imageName(image)} to ${target}` : null,
  ]
    .filter(Boolean)
    .join('\n')
  const version = inst.recorded_version ? displayVersion(inst.recorded_version) : 'Not recorded'
  const url = target ? (image?.tags_url ?? null) : null
  return (
    <span className="inline-flex items-center gap-1.5 whitespace-nowrap font-mono text-xs">
      <VersionHover title={title} label={version} link={url ? { href: url, text: `Open the ${target} tag` } : null}>
        <span className="min-w-[8ch] group-data-[fit-tight]/table:min-w-0">{version}</span>
      </VersionHover>
    </span>
  )
}

/** D-72: the registry's tags couldn't be compared; the hover names the registry and why. */
function TagsNotChecked({ reason }: { reason: string }) {
  const text = `Tags not checked: ${reason}. ${TOOLTIPS.tagsNotChecked.text}`
  return (
    <Tooltip>
      <TooltipTrigger
        render={<span tabIndex={0} />}
        className="inline-flex h-5 cursor-help items-center rounded-sm border px-1.5 font-sans text-text-muted group-data-[fit-icons]/table:px-1"
        aria-label={text}
      >
        <InfoIcon aria-hidden className="hidden size-3 group-data-[fit-icons]/table:inline" />
        <span className="group-data-[fit-icons]/table:sr-only">Tags not checked</span>
      </TooltipTrigger>
      <TooltipContent className="max-w-sm">
        <TipBody text={text} help={TOOLTIPS.tagsNotChecked.help} />
      </TooltipContent>
    </Tooltip>
  )
}

/** D-72: the tag was republished since its digest was recorded (a note, never an update). */
export function RebuiltTag() {
  return <NoteChip tip={TOOLTIPS.rebuiltTag} label="Rebuilt" />
}

/** D-85: the tag ships another distro than the build records (the backend's note, its source
 * in the hover). A note only, never an update, finding or count. */
export function DistroNoteTag({ note, source }: { note: string; source: string | null }) {
  return (
    <NoteChip
      tip={{ text: source ? `${note} ${source}.` : note, help: TOOLTIPS.distroNote.help }}
      label="New distro"
    />
  )
}

/** M51b: the official-images list no longer builds the tag (a note, never an update). */
export function NoLongerRebuiltTag() {
  return <NoteChip tip={TOOLTIPS.noLongerRebuilt} label="No longer rebuilt" />
}

function NoteChip({ tip, label }: { tip: Tip; label: string }) {
  return (
    <Tooltip>
      <TooltipTrigger
        render={<span tabIndex={0} />}
        className="inline-flex h-5 cursor-help items-center rounded-sm border px-1.5 font-sans text-xs text-text-muted group-data-[fit-icons]/table:px-1"
        aria-label={tip.text}
      >
        {/* Fit step 3 (M69): an info icon in place of the word, which stays in the label and hover. */}
        <InfoIcon aria-hidden className="hidden size-3 group-data-[fit-icons]/table:inline" />
        <span className="group-data-[fit-icons]/table:sr-only">{label}</span>
      </TooltipTrigger>
      <TooltipContent className="max-w-sm">
        <TipBody text={tip.text} help={tip.help} />
      </TooltipContent>
    </Tooltip>
  )
}

/**
 * The Version hover (provenance, chart note, both update scopes, release source): a
 * tooltip that opens on hover or keyboard focus, its text also in the accessible name, so
 * a tag hidden to fit (DESIGN.md §4) stays reachable without a mouse.
 */
/** Hover lines read as sentences: a period only where a line doesn't already end one. */
const spoken = (lines: string) =>
  lines
    .split('\n')
    .map((l) => (/[.:!?]$/.test(l) ? l : `${l}.`))
    .join(' ')

function VersionHover({
  title,
  label,
  link,
  children,
}: {
  title: string
  label: string
  /** D-49: the target's release page, also a link in the hover (it stays open on pointer). */
  link: { href: string; text: string } | null
  children: ReactNode
}) {
  if (!title && !link) return <span className="inline-flex items-center gap-1.5">{children}</span>
  return (
    <Tooltip>
      <TooltipTrigger
        render={<span tabIndex={0} />}
        className="inline-flex cursor-help items-center gap-1.5 rounded-sm"
        aria-label={title ? `${label}. ${spoken(title)}` : label}
      >
        {children}
      </TooltipTrigger>
      <TooltipContent align="start" className="max-w-sm">
        <span className="flex flex-col items-start gap-1 font-sans">
          {title && <span className="whitespace-pre-line">{title}</span>}
          {link && (
            <a
              href={link.href}
              target="_blank"
              rel="noreferrer"
              className="inline-flex items-center gap-1 font-medium underline underline-offset-2"
            >
              <ExternalLinkIcon aria-hidden className="size-3" />
              {link.text}
            </a>
          )}
        </span>
      </TooltipContent>
    </Tooltip>
  )
}

/** D-49: copies the target version as shown ("4.2.9"), with a "Copied" toast. */
function CopyVersion({ version }: { version: string }) {
  return <CopyButton value={version} label={`Copy ${version}`} what={version} />
}

/** An icon button copying `value`, with a toast naming `what` (D-86: the hint commands). */
export function CopyButton({ value, label, what = 'it' }: { value: string; label: string; what?: string }) {
  const name = label
  const onClick = () => {
    navigator.clipboard.writeText(value).then(
      () => toast.success(`Copied ${what}`),
      () => toast.error(`Couldn't copy ${what}`),
    )
  }
  return (
    <Tooltip>
      <TooltipTrigger
        render={<button type="button" />}
        onClick={onClick}
        aria-label={name}
        className="inline-flex size-5 items-center justify-center rounded-sm text-text-muted hover:text-text"
      >
        <CopyIcon aria-hidden className="size-3" />
      </TooltipTrigger>
      <TooltipContent>{name}</TooltipContent>
    </Tooltip>
  )
}

/** Column header whose explanation lives in a tooltip (and its aria-label). */
export function ColumnHeader({
  children,
  tip,
  name,
  note,
}: {
  children: ReactNode
  tip: Tip
  /** The spoken name when `children` is not plain text (an `<Abbr>`). */
  name?: string
  /** D-92: a fact for this view (a read date), its own line in the hover. */
  note?: string
}) {
  return (
    <Tooltip>
      <TooltipTrigger
        render={<span />}
        className="inline-flex max-w-full min-w-0 cursor-help items-center gap-1"
        aria-label={`${name ?? (typeof children === 'string' ? children : '')}: ${tip.text}${note ? ` ${note}` : ''}`.trim()}
        tabIndex={0}
      >
        <span className="min-w-0 truncate">{children}</span>
        <InfoIcon aria-hidden className="size-3 shrink-0 text-text-muted" />
      </TooltipTrigger>
      <TooltipContent className="max-w-sm">
        <TipBody text={tip.text} help={tip.help} note={note} />
      </TooltipContent>
    </Tooltip>
  )
}

/** D-33: the chart's publisher marked it deprecated on Artifact Hub. A fact, never a band. */
export function DeprecatedChartTag({ pageUrl }: { pageUrl: string | null }) {
  const tip = TOOLTIPS.deprecatedChart.text
  const chip = 'ml-2 inline-flex items-center rounded-[6px] border px-1 text-[11px] font-normal text-text-muted'
  return (
    <Tooltip>
      <TooltipTrigger
        render={pageUrl ? <a href={pageUrl} target="_blank" rel="noreferrer" /> : <span tabIndex={0} />}
        className={cn(chip, pageUrl && 'hover:underline')}
        aria-label={`Deprecated chart: ${tip}`}
      >
        Deprecated chart
      </TooltipTrigger>
      <TooltipContent className="max-w-sm">{tip}</TooltipContent>
    </Tooltip>
  )
}
