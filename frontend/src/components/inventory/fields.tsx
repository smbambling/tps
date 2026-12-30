import { useId, type ReactNode } from 'react'

import { useLabels } from '@/api/queries'
import type { OperationalAssessment } from '@/api/types'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { NativeSelect, NativeSelectOption } from '@/components/ui/native-select'
import { Textarea } from '@/components/ui/textarea'
import { cn } from '@/lib/utils'

import { NO_MARKS, type ReviewMarks } from './marks'

export function Field({
  label,
  path,
  marks = NO_MARKS,
  children,
  hint,
  className,
}: {
  label: string
  path?: string
  marks?: ReviewMarks
  children: (id: string) => ReactNode
  hint?: ReactNode
  className?: string
}) {
  // Unique per field: the same label can appear several times (one per chart or set).
  const id = `f-${useId()}`
  const flagged = path ? marks.has(path) : false
  return (
    <div className={cn('flex flex-col gap-1', className)}>
      <Label htmlFor={id} className="text-xs">
        {label}
        {flagged && (
          <span className="ml-1 rounded bg-warning-subtle px-1 text-[10px] font-medium text-warning">Review</span>
        )}
      </Label>
      <div className={cn(flagged && 'rounded-lg ring-2 ring-warning')}>{children(id)}</div>
      {hint && <p className="text-xs text-text-muted">{hint}</p>}
    </div>
  )
}

export function TextField({
  label,
  value,
  onChange,
  path,
  marks = NO_MARKS,
  disabled,
  hint,
  placeholder,
  className,
  list,
}: {
  label: string
  value: string | null
  onChange: (v: string) => void
  path?: string
  marks?: ReviewMarks
  disabled?: boolean
  hint?: ReactNode
  placeholder?: string
  className?: string
  /** A `<datalist>` id offering values (D-76: a chart's catalog versions). */
  list?: string
}) {
  return (
    <Field label={label} path={path} marks={marks} hint={hint} className={className}>
      {(id) => (
        <Input
          id={id}
          className="h-8"
          list={list}
          value={value ?? ''}
          disabled={disabled}
          placeholder={placeholder}
          onChange={(e) => {
            if (path) marks.clear(path)
            onChange(e.target.value)
          }}
        />
      )}
    </Field>
  )
}

export function SelectField({
  label,
  value,
  onChange,
  options,
  path,
  marks = NO_MARKS,
  disabled,
  hint,
  className,
}: {
  label: string
  value: string
  onChange: (v: string) => void
  options: { value: string; label: string }[]
  path?: string
  marks?: ReviewMarks
  disabled?: boolean
  hint?: ReactNode
  className?: string
}) {
  return (
    <Field label={label} path={path} marks={marks} hint={hint} className={className}>
      {(id) => (
        <NativeSelect
          id={id}
          size="sm"
          className="w-full"
          value={value}
          disabled={disabled}
          onChange={(e) => {
            if (path) marks.clear(path)
            onChange(e.target.value)
          }}
        >
          {options.map((o) => (
            <NativeSelectOption key={o.value} value={o.value}>
              {o.label}
            </NativeSelectOption>
          ))}
        </NativeSelect>
      )}
    </Field>
  )
}

const DIMENSIONS: { field: keyof OperationalAssessment; enumName: string; label: string }[] = [
  { field: 'business_criticality', enumName: 'BusinessCriticality', label: 'Business criticality' },
  { field: 'observability_coverage', enumName: 'ObservabilityCoverage', label: 'Observability' },
  { field: 'documentation_coverage', enumName: 'DocumentationCoverage', label: 'Documentation' },
  { field: 'staff_proficiency', enumName: 'StaffProficiency', label: 'Staff proficiency (team)' },
  { field: 'single_point_of_failure', enumName: 'SinglePointOfFailure', label: 'Single point of failure' },
]

/** Each dimension uses its own scale from /labels, starting at "Not assessed" (D-21). */
export function AssessmentFields({
  value,
  onChange,
  pathPrefix,
}: {
  value: OperationalAssessment
  onChange: (v: OperationalAssessment) => void
  pathPrefix: string
}) {
  const { options } = useLabels()
  return (
    <fieldset className="grid grid-cols-2 gap-3 md:grid-cols-3 lg:grid-cols-6">
      <legend className="sr-only">Assessment</legend>
      {DIMENSIONS.map((d) => (
        <SelectField
          key={d.field}
          label={d.label}
          path={`${pathPrefix}.${d.field}`}
          value={String(value[d.field] ?? 'not_assessed')}
          options={options(d.enumName)}
          onChange={(v) => onChange({ ...value, [d.field]: v })}
        />
      ))}
      <Field label="Assessed on" path={`${pathPrefix}.assessed_at`}>
        {(id) => (
          <input
            id={id}
            type="date"
            className="h-8 rounded-lg border border-input bg-transparent px-2 text-sm tabular-nums"
            value={value.assessed_at ?? ''}
            onChange={(e) => onChange({ ...value, assessed_at: e.target.value || null })}
          />
        )}
      </Field>
      <Field label="Assessment notes" path={`${pathPrefix}.notes`} className="col-span-full">
        {(id) => (
          <Textarea
            id={id}
            rows={2}
            value={value.notes ?? ''}
            onChange={(e) => onChange({ ...value, notes: e.target.value || null })}
          />
        )}
      </Field>
    </fieldset>
  )
}
