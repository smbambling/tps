import { useEffect } from 'react'
import { useLocation } from 'react-router'

import { useEnvironments, useJiraDrivers, useJiraProjects, useJiraStatus } from '@/api/queries'
import { PageHeader } from '@/components/page/Page'
import { DriversEditor } from '@/components/settings/DriversEditor'
import { EnvironmentsEditor } from '@/components/settings/EnvironmentsEditor'
import { JiraProjectsEditor } from '@/components/settings/JiraProjectsEditor'
import { TeamsEditor } from '@/components/settings/TeamsEditor'

/** Settings (D-29): teams, the Environments list (D-43), the Jira projects (D-50) and drivers. */
export function SettingsPage() {
  const status = useJiraStatus()
  const drivers = useJiraDrivers()
  const environments = useEnvironments()
  const projects = useJiraProjects()
  const { hash } = useLocation()
  const ready = environments.isSuccess
  // Links such as "Settings → Environments" open the right section.
  useEffect(() => {
    if (ready && hash) document.getElementById(hash.slice(1))?.scrollIntoView?.({ block: 'start' })
  }, [hash, ready])
  return (
    <div className="max-w-5xl space-y-6">
      <PageHeader title="Settings" />
      <TeamsEditor />
      {environments.data && <EnvironmentsEditor key={`environments-${environments.data.revision}`} saved={environments.data} />}
      {projects.data && <JiraProjectsEditor key={`projects-${projects.data.revision}`} saved={projects.data} />}
      {drivers.data && (
        <DriversEditor key={`drivers-${drivers.data.revision}`} saved={drivers.data} unknown={status.data?.unknown_drivers ?? []} />
      )}
    </div>
  )
}
