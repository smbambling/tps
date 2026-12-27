import { useQueryClient } from '@tanstack/react-query'
import { PlusIcon, Trash2Icon } from 'lucide-react'
import { useCallback, useMemo, useState } from 'react'

import { keys, previewJiraProjects, saveJiraProjects } from '@/api/queries'
import type { JiraFieldIds, JiraFieldKey, JiraProject, JiraProjects } from '@/api/types'
import { ConflictBanner, ErrorNote, ReviewPanel } from '@/components/inventory/editFlow'
import { useSaveFlow } from '@/components/inventory/useEditFlow'
import { Advanced } from '@/components/page/Advanced'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'

const FIELDS: [JiraFieldKey, string][] = [
  ['work_type', 'Operations Portfolio Work Type'],
  ['drivers', 'Operations Portfolio Drivers'],
  ['implementors', 'Implementors'],
]

/**
 * The Jira projects the Jira page's queries search (D-50), with optional custom field IDs
 * for a field whose name is ambiguous. Saved with the D-4 save flow; the backend normalises
 * and checks the keys and IDs.
 */
export function JiraProjectsEditor({ saved }: { saved: JiraProjects }) {
  const qc = useQueryClient()
  const [projects, setProjects] = useState<JiraProject[]>(saved.projects)
  const [ids, setIds] = useState<JiraFieldIds>(saved.field_ids)
  const body = useMemo(
    () => ({ base_revision: saved.revision, projects, field_ids: ids }),
    [saved.revision, projects, ids],
  )
  const dirty =
    JSON.stringify(projects) !== JSON.stringify(saved.projects) || JSON.stringify(ids) !== JSON.stringify(saved.field_ids)
  const flow = useSaveFlow({
    requestKey: JSON.stringify(body),
    preview: useCallback(() => previewJiraProjects(body), [body]),
    commit: useCallback(() => saveJiraProjects(body), [body]),
    onSaved: useCallback(() => qc.invalidateQueries({ queryKey: keys.jira }), [qc]),
  })
  const edit = (n: number, patch: Partial<JiraProject>) =>
    setProjects(projects.map((p, i) => (i === n ? { ...p, ...patch } : p)))
  const anyId = Object.values(saved.field_ids).some(Boolean)

  return (
    <section id="jira-projects" aria-label="Jira projects" className="space-y-3">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <h2 className="text-base font-semibold">Jira projects</h2>
          <p className="text-xs text-text-muted">
            The projects the Jira import page's queries search. A ticket's work type comes only from its work type
            field, never from its project.
          </p>
        </div>
        <Button size="sm" disabled={!dirty || flow.busy || flow.blocked || flow.conflict} onClick={() => void flow.save()}>
          {flow.busy ? 'Saving…' : flow.confirming ? 'Confirm save' : 'Save'}
        </Button>
      </div>
      {flow.conflict && <ConflictBanner onReload={() => void qc.invalidateQueries({ queryKey: keys.jira })} />}
      <ErrorNote error={flow.error} />
      {projects.length === 0 && <p className="text-sm text-text-muted">No projects yet. Add the project keys your tickets live in.</p>}
      <ul className="space-y-2">
        {projects.map((p, n) => (
          <li key={n} className="flex items-center gap-2">
            <Input
              aria-label={`Project key ${n + 1}`}
              className="h-7 w-32 font-mono text-sm uppercase"
              value={p.key}
              placeholder="OPS"
              onChange={(e) => edit(n, { key: e.target.value })}
            />
            <Input
              aria-label={`What project ${p.key || n + 1} holds`}
              className="h-7 max-w-80 text-sm"
              value={p.purpose ?? ''}
              placeholder="Planned work"
              onChange={(e) => edit(n, { purpose: e.target.value || null })}
            />
            <Button
              size="icon"
              variant="ghost"
              aria-label={`Remove ${p.key || 'project'}`}
              onClick={() => setProjects(projects.filter((_, i) => i !== n))}
            >
              <Trash2Icon />
            </Button>
          </li>
        ))}
      </ul>
      <Button size="sm" variant="ghost" onClick={() => setProjects([...projects, { key: '', purpose: null }])}>
        <PlusIcon /> Add project
      </Button>
      <Advanced title="Custom field IDs" defaultOpen={anyId}>
        <p className="text-xs text-text-muted">
          Only when a field's name is ambiguous in Jira: the queries then name it by ID, such as cf[10101]. Leave blank to
          use the name.
        </p>
        <div className="grid gap-3 sm:grid-cols-3">
          {FIELDS.map(([field, name]) => (
            <div key={field} className="space-y-1">
              <Label htmlFor={`jira-field-${field}`} className="text-xs">
                {name}
              </Label>
              <Input
                id={`jira-field-${field}`}
                className="h-7 font-mono text-sm"
                placeholder="cf[10101]"
                value={ids[field] ?? ''}
                onChange={(e) => setIds({ ...ids, [field]: e.target.value || null })}
              />
            </div>
          ))}
        </div>
      </Advanced>
      {flow.preview && <ReviewPanel preview={flow.preview} onClose={flow.reset} />}
    </section>
  )
}
