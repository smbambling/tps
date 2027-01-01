import { useMemo, useState } from 'react'
import { useNavigate, useParams, useSearchParams } from 'react-router'

import { useAcceptableFindings, useAcceptance, useAcceptances } from '@/api/queries'
import type { AcceptableFinding, AcceptanceDetail, RiskAcceptanceDraft } from '@/api/types'
import { AcceptanceStateText } from '@/components/acceptance/acceptance'
import { FindingsPicker, type PickRow } from '@/components/acceptance/FindingsPicker'
import { keyId, renewedPhrase } from '@/lib/acceptances'
import { REVIEW_STEP, useSessionDraft } from '@/components/create/stepState'
import { ReviewStep, StepBar, StepFooter } from '@/components/create/steps'
import { useSuggestedId } from '@/components/inventory/draft'
import { EditorShell } from '@/components/inventory/EditorShell'
import { RemoveDialog, SaveBar } from '@/components/inventory/editFlow'
import { useEditorNav } from '@/components/inventory/editorState'
import { Field, TextField } from '@/components/inventory/fields'
import { RecordPager } from '@/components/inventory/RecordPager'
import { useEditFlow } from '@/components/inventory/useEditFlow'
import { Advanced } from '@/components/page/Advanced'
import { CellTip } from '@/components/page/CellTip'
import { LinkButton } from '@/components/page/LinkButton'
import { MetaLine } from '@/components/page/Page'
import { EmptyNothing, LoadFailed, SkeletonBlock } from '@/components/page/States'
import { ColumnHeader } from '@/components/report/badges'
import { TOOLTIPS } from '@/components/report/tooltips'
import { Textarea } from '@/components/ui/textarea'
import { preservedSearch } from '@/hooks/usePreservedViewState'
import { useEditorTab } from '@/hooks/useEditorTab'
import { useUnsavedGuard } from '@/hooks/useUnsavedGuard'
import { formatDate, formatDateTime } from '@/lib/format'
import { ACCEPTANCES, acceptanceHref, acceptedRiskHref, PRIORITIES } from '@/lib/routes'
import { ErrorResult } from '@/pages/ResultPage'

// Risk acceptance (D-96): the create steps (Findings, Details, Review) and the editor (Details,
// Findings, History). Every state, count, finding and sentence is the backend's; the page only
// edits the draft and sends it through preview → save (D-4).

const TABS = [
  { value: 'details', label: 'Details' },
  { value: 'findings', label: 'Findings' },
  { value: 'history', label: 'History' },
] as const
const STEPS = [
  { value: 'findings', label: 'Findings' },
  { value: 'details', label: 'Name, reason and end date' },
  REVIEW_STEP,
]

const same = (a: unknown, b: unknown) => JSON.stringify(a) === JSON.stringify(b)
const listHref = () => `${ACCEPTANCES}${preservedSearch('acceptances')}`

export function AcceptanceEditorPage() {
  const { key } = useEditorNav()
  const { id = 'new' } = useParams()
  return id === 'new' ? <NewAcceptance key={key} /> : <ExistingAcceptance key={key} id={id} />
}

function acceptableRow(f: AcceptableFinding): PickRow {
  return {
    key: f.key,
    label: f.label,
    record_name: f.record_name,
    text: f.text,
    band: f.support_ends_band,
    likely: f.code === 'likely_unsupported',
    present: true,
    note: f.accepted_by.length ? `Also accepted by ${f.accepted_by.join(', ')}` : null,
  }
}

// --- Create: started on records (a row, a folded row's members, a record page) ---

function NewAcceptance() {
  const [params] = useSearchParams()
  const records = params.getAll('record')
  // A list filtered to one Software (M85b): only that product's findings start ticked.
  const product = params.get('product')
  const q = useAcceptableFindings(records)
  const back = { to: `${PRIORITIES}${preservedSearch('priorities')}`, label: 'Priorities' }
  if (records.length === 0)
    return (
      <EmptyNothing
        title="Start from a finding"
        action={
          <LinkButton size="sm" variant="outline" to={acceptedRiskHref('')}>
            Open Priorities
          </LinkButton>
        }
      >
        Accept risk from a row's menu in Where to focus, or from a record page's Needs attention.
      </EmptyNothing>
    )
  if (!q.data)
    return q.error ? (
      <LoadFailed what="the findings" error={q.error} onRetry={() => void q.refetch()} />
    ) : (
      <SkeletonBlock lines={6} className="max-w-3xl" />
    )
  const rows = q.data.findings.map(acceptableRow)
  // Pre-ticked from where it started; one another acceptance already covers is left to tick.
  const initial: RiskAcceptanceDraft = {
    acceptance_id: '',
    name: '',
    reason: '',
    accepted_until: '',
    findings: q.data.findings
      .filter((f) => f.accepted_by.length === 0 && (!product || f.key.product_id === product))
      .map((f) => f.key),
  }
  return (
    <AcceptanceForm
      initial={initial}
      base={0}
      rows={rows}
      unknown={q.data.unknown}
      back={back}
      assessed={q.data.meta.assessment_date}
      draftKey={`acceptance:${records.join(',')}:${product ?? ''}`}
    />
  )
}

// --- Edit: renewed in place ---

function ExistingAcceptance({ id }: { id: string }) {
  const q = useAcceptance(id)
  const d = q.data
  const covered = useMemo(
    () => [...new Set((d?.findings ?? []).map((f) => `${f.key.record_kind}:${f.key.record_id}`))],
    [d],
  )
  // The covered records' other findings can be ticked in an edit (new ones never join by themselves).
  const more = useAcceptableFindings(covered)
  const back = { to: listHref(), label: 'Risk acceptances' }
  if (!d)
    return q.error ? (
      <ErrorResult
        error={q.error}
        back={{ to: back.to, label: 'Back to Risk acceptances' }}
        fallback={<LoadFailed what="the risk acceptance" error={q.error} onRetry={() => void q.refetch()} />}
      />
    ) : (
      <SkeletonBlock lines={6} className="max-w-3xl" />
    )
  const coveredRows: PickRow[] = d.findings.map((f) => ({
    key: f.key,
    label: f.label,
    record_name: f.record_name,
    text: f.text,
    band: null,
    likely: (f.code ?? f.accepted_as) === 'likely_unsupported',
    present: f.present,
    note: f.accepted_while,
  }))
  const have = new Set(coveredRows.map((r) => keyId(r.key)))
  const byKey = new Map((more.data?.findings ?? []).map((f) => [keyId(f.key), f]))
  const rows = [
    ...coveredRows.map((r) => {
      const now = byKey.get(keyId(r.key))
      return now ? { ...r, band: now.support_ends_band } : r
    }),
    ...(more.data?.findings ?? [])
      .filter((f) => !have.has(keyId(f.key)))
      .map((f) => ({
        ...acceptableRow(f),
        // Its own acceptance is not "another".
        note: (() => {
          const others = f.accepted_by.filter((n) => n !== d.name)
          return others.length ? `Also accepted by ${others.join(', ')}` : 'Not covered'
        })(),
      })),
  ]
  const initial: RiskAcceptanceDraft = {
    acceptance_id: d.acceptance_id,
    name: d.name,
    reason: d.reason,
    accepted_until: d.accepted_until,
    findings: d.findings.map((f) => f.key),
  }
  return <AcceptanceForm initial={initial} base={d.revision} rows={rows} unknown={[]} back={back} assessed={d.meta.assessment_date} detail={d} reload={() => q.refetch()} />
}

// --- The form ---

function AcceptanceForm({
  initial,
  base,
  rows,
  unknown,
  back,
  assessed,
  detail,
  draftKey = null,
  reload,
}: {
  /** The assessment date: the end date must be after it (the preview blocks otherwise). */
  assessed: string
  initial: RiskAcceptanceDraft
  base: number
  rows: PickRow[]
  unknown: string[]
  back: { to: string; label: string }
  detail?: AcceptanceDetail
  draftKey?: string | null
  reload?: () => Promise<unknown>
}) {
  const nav = useEditorNav()
  const navigate = useNavigate()
  const creating = base === 0
  const [tab, setTab] = useEditorTab(creating ? STEPS : TABS)
  const [draft, setDraft, clearDraft] = useSessionDraft(creating ? draftKey : null, initial)
  const [removing, setRemoving] = useState(false)
  const set = (patch: Partial<RiskAcceptanceDraft>) => setDraft((d) => ({ ...d, ...patch }))
  const dirty = !same(draft, initial)
  // A create draft is kept for the session, so only an edit asks before leaving.
  const guard = useUnsavedGuard(dirty && !creating)
  const list = useAcceptances({})

  const suggest = useSuggestedId({
    enabled: creating,
    kind: 'risk_acceptance',
    name: draft.name,
    onSuggest: (acceptance_id) => set({ acceptance_id }),
  })

  const missingDetails = [
    !draft.name.trim() && 'Name',
    !draft.reason.trim() && 'Reason',
    !draft.accepted_until && 'Accepted until',
    !draft.acceptance_id.trim() && 'ID',
  ].filter((x): x is string => !!x)
  const missingFindings = draft.findings.length === 0 ? ['a finding'] : []

  const flow = useEditFlow({
    targetType: 'risk_acceptance',
    targetId: draft.acceptance_id,
    baseRevision: base,
    payload: draft,
    savedToast: creating
      ? { title: 'Risk accepted', action: { label: 'Open Priorities', onClick: () => navigate(acceptedRiskHref('')) } }
      : undefined,
    onSaved: (r) => {
      guard.allowNext()
      clearDraft()
      const keep = !creating && tab !== TABS[0].value
      nav.open(`${acceptanceHref(r.target_id)}${keep ? `?tab=${tab}` : ''}`, {}, true)
    },
  })

  const tabs = [
    {
      ...TABS[0],
      changed: !same([draft.name, draft.reason, draft.accepted_until], [initial.name, initial.reason, initial.accepted_until]),
    },
    { ...TABS[1], changed: !same(draft.findings, initial.findings) },
    TABS[2],
  ]

  const picker = (
    <div className="max-w-5xl space-y-3">
      {unknown.length > 0 && (
        <p role="status" className="text-sm text-warning">
          Not in the report: <span className="font-mono text-xs">{unknown.join(', ')}</span>
        </p>
      )}
      {rows.length === 0 ? (
        <p className="text-sm text-text-muted">
          No finding to accept: these records have no Support finding or Likely unsupported version.
        </p>
      ) : (
        <FindingsPicker
          rows={rows}
          ticked={draft.findings}
          onChange={(findings) => set({ findings })}
          caption="Findings to accept"
        />
      )}
    </div>
  )

  return (
    <EditorShell
      title={creating ? 'Accept risk' : initial.name}
      description={
        detail ? (
          <MetaLine
            items={[
              <AcceptanceStateText key="s" state={detail.state} />,
              detail.text !== 'Closed' ? detail.text : null,
              renewedPhrase(detail),
              `Saved ${formatDate(detail.updated_at.slice(0, 10))} by ${detail.updated_by}`,
            ]}
          />
        ) : undefined
      }
      back={back}
      tabs={tabs}
      tab={tab}
      onTab={setTab}
      stepBar={creating ? <StepBar steps={STEPS} step={tab} onStep={setTab} /> : undefined}
      actions={
        creating ? undefined : (
          <>
            <RecordPager ids={(list.data?.items ?? []).map((a) => a.acceptance_id)} current={initial.acceptance_id} href={(id) => acceptanceHref(id)} />
            <LinkButton to={acceptedRiskHref('')} size="sm" variant="outline">
              View in report
            </LinkButton>
          </>
        )
      }
      saveBar={
        creating ? (
          <StepFooter
            steps={STEPS}
            step={tab}
            onStep={setTab}
            flow={flow}
            dirty={dirty}
            missingHere={tab === 'findings' ? missingFindings : tab === 'details' ? missingDetails : []}
            missingAll={[...missingFindings, ...missingDetails]}
            onDiscard={() => {
              setDraft(initial)
              clearDraft()
              flow.reset()
              setTab(STEPS[0].value)
            }}
            onReload={() => window.location.reload()}
          />
        ) : (
          <SaveBar
            flow={flow}
            dirty={dirty}
            onDiscard={() => {
              setDraft(initial)
              flow.reset()
            }}
            canRemove
            onRemove={() => setRemoving(true)}
            onReload={async () => {
              await reload?.()
              guard.allowNext()
              nav.open(acceptanceHref(initial.acceptance_id), {}, true)
            }}
          />
        )
      }
    >
      {tab === 'review' && <ReviewStep flow={flow} />}
      {tab === 'findings' && picker}
      {tab === 'details' && (
        <div className="max-w-3xl space-y-4">
          <div className="grid gap-3 sm:grid-cols-[1fr_16rem]">
            <TextField
              label="Name"
              value={draft.name}
              placeholder="CentOS 7 past end on 5 platforms"
              onChange={(name) => set({ name })}
            />
            <Field label="Accepted until" hint={`After the assessment date, ${formatDate(assessed)}.`}>
              {(id) => (
                <input
                  id={id}
                  type="date"
                  className="h-8 rounded-lg border border-input bg-transparent px-2 font-mono text-sm tabular-nums"
                  value={draft.accepted_until}
                  onChange={(e) => set({ accepted_until: e.target.value })}
                />
              )}
            </Field>
          </div>
          <Field label="Reason" hint="Why the team accepts it until then, such as the migration it waits for.">
            {(id) => (
              <Textarea id={id} rows={3} value={draft.reason} onChange={(e) => set({ reason: e.target.value })} />
            )}
          </Field>
          <Advanced>
            <TextField
              label="ID"
              value={draft.acceptance_id}
              disabled={!creating}
              hint={creating ? (suggest.touched ? undefined : 'Generated from the name.') : 'Locked after the first save.'}
              onChange={(v) => {
                suggest.markTouched()
                set({ acceptance_id: v })
              }}
              className="max-w-sm"
            />
          </Advanced>
        </div>
      )}
      {tab === 'history' && detail && <History detail={detail} />}

      {guard.dialog}
      {!creating && (
        <RemoveDialog
          open={removing}
          onOpenChange={setRemoving}
          targetType="risk_acceptance"
          targetId={initial.acceptance_id}
          baseRevision={base}
          name={initial.name}
          onRemoved={() => {
            guard.allowNext()
            navigate(listHref())
          }}
        />
      )}
    </EditorShell>
  )
}

/** Earlier versions, newest first (the backend keeps one only when a save changed something). */
function History({ detail: d }: { detail: AcceptanceDetail }) {
  return (
    <div className="space-y-2">
      <p className="text-xs text-text-muted">
        <ColumnHeader tip={TOOLTIPS.acceptanceHistory}>Earlier versions, newest first</ColumnHeader>
      </p>
      {d.history.length === 0 ? (
        <p className="text-sm text-text-muted">No earlier versions: nothing has changed since it was first saved.</p>
      ) : (
        <table className="w-full table-fixed text-[13px]" aria-label="History">
          <colgroup>
            <col className="w-20" />
            <col className="w-40" />
            <col className="w-32" />
            <col className="w-[30%]" />
            <col />
          </colgroup>
          <thead>
            <tr>
              {['Revision', 'Saved', 'Accepted until', 'Reason', 'Findings'].map((h) => (
                <th key={h} scope="col" className={TH}>
                  {h}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {d.history.map((h) => (
              <tr key={h.revision} className="hover:bg-surface-muted">
                <td className={`${TD} font-mono tabular-nums`}>{h.revision}</td>
                <td className={TD}>
                  <CellTip text={`${formatDateTime(h.saved_at)} by ${h.saved_by}`}>
                    <span className="font-mono tabular-nums">{formatDate(h.saved_at.slice(0, 10))}</span> {h.saved_by}
                  </CellTip>
                </td>
                <td className={`${TD} font-mono tabular-nums`}>{h.accepted_until}</td>
                <td className={TD}>
                  <CellTip text={h.reason}>{h.reason}</CellTip>
                </td>
                <td className={TD}>
                  <CellTip text={h.findings.join('; ')}>{h.findings.join('; ')}</CellTip>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  )
}

const TH = 'h-[34px] whitespace-nowrap bg-surface-muted px-2 text-left text-xs font-medium text-text-muted'
const TD = 'border-t px-2 py-2 align-top'

