import { CheckIcon } from 'lucide-react'
import { useEffect, useState, type ReactNode } from 'react'
import { Link } from 'react-router'

import { ConflictBanner, ErrorNote, ReviewPanel } from '@/components/inventory/editFlow'
import type { EditFlow } from '@/components/inventory/useEditFlow'
import { Button } from '@/components/ui/button'
import { cn } from '@/lib/utils'

/*
 * Create flows (D-30, DESIGN.md §6): a step bar, then a sticky bar with Back, Create now
 * and Next. Back and Next keep values; Next blocks only on missing required fields and
 * names them. The Review step is the D-4 preview; saving follows D-4 unchanged.
 */

export interface Step {
  value: string
  label: string
  optional?: boolean
}

/** Numbered steps; done steps show a check. Any step can be opened directly. */
export function StepBar({ steps, step, onStep }: { steps: Step[]; step: string; onStep: (s: string) => void }) {
  const at = steps.findIndex((s) => s.value === step)
  return (
    // Connectors show only where the whole bar fits on one line; narrower, the steps wrap
    // without a line left dangling at the start of a row.
    <div className="@container border-b pb-3">
    <ol aria-label="Steps" className="flex flex-wrap items-center gap-x-3 gap-y-1 @4xl:gap-2">
      {steps.map((s, i) => {
        const done = i < at
        const current = i === at
        return (
          <li key={s.value} className="flex items-center gap-2">
            {i > 0 && <span aria-hidden className="hidden h-px w-6 bg-border-strong @4xl:block" />}
            <button
              type="button"
              aria-current={current ? 'step' : undefined}
              onClick={() => onStep(s.value)}
              className={cn(
                'inline-flex h-8 items-center gap-2 rounded-md px-2 text-sm transition-colors',
                current ? 'font-medium text-text' : 'text-text-muted hover:text-text',
              )}
            >
              <span
                aria-hidden
                className={cn(
                  'inline-flex size-5 items-center justify-center rounded-sm border font-mono text-xs',
                  current && 'border-primary bg-primary text-primary-content',
                  done && 'border-primary text-primary',
                )}
              >
                {done ? <CheckIcon className="size-3" /> : i + 1}
              </span>
              {s.label}
              {s.optional && <span className="text-xs text-text-muted">(optional)</span>}
            </button>
          </li>
        )
      })}
    </ol>
    </div>
  )
}

/**
 * Sticky bottom bar for a create flow. `missing` names the required fields still empty
 * on the current step (Next) and anywhere (Create now / Create).
 */
export function StepFooter({
  steps,
  step,
  onStep,
  flow,
  missingHere,
  missingAll,
  onReload,
  onDiscard,
  dirty,
  extra,
}: {
  steps: Step[]
  step: string
  onStep: (s: string) => void
  flow: EditFlow
  missingHere: string[]
  missingAll: string[]
  onReload: () => void
  onDiscard: () => void
  dirty: boolean
  extra?: ReactNode
}) {
  const at = steps.findIndex((s) => s.value === step)
  const last = at === steps.length - 1
  // Missing fields named by the last Next / Create, for the step it was pressed on.
  const [blocked, setBlocked] = useState<{ step: string; fields: string[] }>({ step, fields: [] })
  const blockedOn = blocked.step === step ? blocked.fields : []
  const setBlockedOn = (fields: string[]) => setBlocked({ step, fields })

  const create = () => {
    if (missingAll.length > 0) return setBlockedOn(missingAll)
    void flow.save()
  }
  const next = () => {
    if (missingHere.length > 0) return setBlockedOn(missingHere)
    onStep(steps[at + 1].value)
  }

  return (
    <div className="sticky bottom-0 z-10 space-y-2 border-t bg-background py-3">
      {flow.conflict && <ConflictBanner onReload={onReload} />}
      <ErrorNote error={flow.error} />
      {extra}
      {blockedOn.length > 0 && (
        <p role="alert" className="text-sm text-error">
          Fill in {blockedOn.join(', ')} first.
        </p>
      )}
      {flow.preview && !last && (
        <div className="max-h-[40vh] overflow-y-auto">
          <ReviewPanel preview={flow.preview} onClose={flow.reset} />
        </div>
      )}
      <div className="flex items-center justify-between gap-3">
        <p role="status" className="text-sm text-text-muted">
          {dirty ? 'Draft kept for this session' : 'Nothing entered yet'}
        </p>
        <div className="flex items-center gap-2">
          {dirty && (
            <Button size="sm" variant="ghost" onClick={onDiscard} disabled={flow.busy}>
              Discard
            </Button>
          )}
          <Button size="sm" variant="outline" disabled={at <= 0} onClick={() => onStep(steps[at - 1].value)}>
            Back
          </Button>
          {last ? (
            <Button size="sm" disabled={flow.blocked || flow.busy || flow.conflict} onClick={create}>
              {flow.busy ? 'Saving' : flow.confirming ? 'Confirm and create' : 'Create'}
            </Button>
          ) : (
            <>
              <Button size="sm" variant="outline" disabled={flow.busy || flow.conflict} onClick={create}>
                {flow.confirming ? 'Confirm and create' : 'Create now'}
              </Button>
              <Button size="sm" onClick={next}>
                Next
              </Button>
            </>
          )}
        </div>
      </div>
    </div>
  )
}

/** The Review step: runs the D-4 preview on arrival and shows it in full. */
export function ReviewStep({ flow, children }: { flow: EditFlow; children?: ReactNode }) {
  const { review } = flow
  useEffect(() => {
    void review()
    // Re-run when the request changes (the flow's review identity follows it).
  }, [review])
  return (
    <div className="max-w-4xl space-y-3">
      {children}
      {flow.preview ? (
        <ReviewPanel preview={flow.preview} />
      ) : (
        !flow.error && <p className="text-sm text-text-muted">Checking the change</p>
      )}
    </div>
  )
}

/** "Already in your inventory/catalog": records whose name or ID matches the draft. */
export function DuplicateNote({
  matches,
  where,
}: {
  matches: { id: string; name: string; href: string }[]
  where: string
}) {
  if (matches.length === 0) return null
  return (
    <div role="status" className="rounded-lg border border-warning bg-warning-subtle px-3 py-2 text-sm">
      Already in your {where}:{' '}
      {matches.map((m, i) => (
        <span key={m.id}>
          {i > 0 && ', '}
          <Link to={m.href} className="font-medium text-primary hover:underline">
            {m.name}
          </Link>{' '}
          <span className="font-mono text-xs text-text-muted">{m.id}</span>
        </span>
      ))}
    </div>
  )
}

