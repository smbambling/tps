import type { ComponentProfile, ServiceInstance, SharedProfileChoice } from '@/api/types'

/**
 * Asked only when a software set that several instances use has changed (D-29):
 * apply the change to all of them, or give one instance its own copy.
 */
export function SharedSetChoice({
  profile,
  users,
  choice,
  onChoose,
}: {
  profile: ComponentProfile
  users: ServiceInstance[]
  choice: SharedProfileChoice | undefined
  onChoose: (c: SharedProfileChoice) => void
}) {
  const name = `scope-${profile.profile_id}`
  return (
    <fieldset
      aria-label={`Shared software set ${profile.display_name}`}
      className="rounded-md border border-warning bg-warning-subtle px-3 py-2 text-sm"
    >
      <legend className="px-1 text-xs font-medium">
        You changed “{profile.display_name}”, which {users.map((u) => u.display_name).join(', ')} share. Apply the
        change to:
      </legend>
      <div className="flex flex-wrap gap-x-5 gap-y-1">
        <label className="inline-flex items-center gap-2">
          <input
            type="radio"
            name={name}
            checked={choice?.scope === 'all_instances'}
            onChange={() => onChoose({ profile_id: profile.profile_id, scope: 'all_instances', instance_id: null })}
          />
          All {users.length} instances
        </label>
        {users.map((u) => (
          <label key={u.instance_id} className="inline-flex items-center gap-2">
            <input
              type="radio"
              name={name}
              checked={choice?.scope === 'this_instance' && choice.instance_id === u.instance_id}
              onChange={() =>
                onChoose({ profile_id: profile.profile_id, scope: 'this_instance', instance_id: u.instance_id })
              }
            />
            Only {u.display_name} (gets its own copy)
          </label>
        ))}
      </div>
    </fieldset>
  )
}
