import { useJiraDrivers, useJiraStatus } from '@/api/queries'
import { PageHeader } from '@/components/page/Page'
import { DriversEditor } from '@/components/settings/DriversEditor'
import { TeamsEditor } from '@/components/settings/TeamsEditor'

/** Settings (D-29): teams and the Jira drivers list. */
export function SettingsPage() {
  const status = useJiraStatus()
  const drivers = useJiraDrivers()
  return (
    <div className="max-w-5xl space-y-6">
      <PageHeader title="Settings" />
      <TeamsEditor />
      {drivers.data && (
        <DriversEditor key={drivers.data.revision} saved={drivers.data} unknown={status.data?.unknown_drivers ?? []} />
      )}
    </div>
  )
}
