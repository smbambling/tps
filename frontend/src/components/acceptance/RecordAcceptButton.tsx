import { ShieldCheckIcon } from 'lucide-react'

import { useAcceptableFindings } from '@/api/queries'
import { LinkButton } from '@/components/page/LinkButton'
import { newAcceptanceHref } from '@/lib/routes'

/**
 * A record page's Accept risk… (D-96; M85b: in the header beside Edit, with an icon): shown when
 * the backend says the record has a finding an acceptance can cover, a Likely unsupported version
 * included.
 */
export function RecordAcceptButton({ kind, id }: { kind: 'platform' | 'service'; id: string }) {
  const q = useAcceptableFindings([`${kind}:${id}`])
  if (!q.data?.findings.length) return null
  return (
    <LinkButton size="sm" variant="outline" to={newAcceptanceHref([{ kind, id }])}>
      <ShieldCheckIcon /> Accept risk…
    </LinkButton>
  )
}
