import { useEffect, useState } from 'react'
import { ActionLink, PageHeading } from '@/app/ui'
import { errorMessage, protectedRead, type Identity } from '@/features/auth/client'
import { Alert, AlertTitle } from '@/shared/components/ui/alert'
import { Card, CardContent } from '@/shared/components/ui/card'
import { Spinner } from '@/shared/components/ui/spinner'

type StatusCount = { kind: 'incident' | 'service_request'; status: string; count: number }
type Overview = {
  scope: 'organization' | 'queue'
  can_review: boolean
  total: number
  assigned_to_me: number
  counts: StatusCount[]
}

const statusLabels: Record<string, string> = {
  new: 'Awaiting triage', triaged: 'Triaged', assigned: 'Assigned', resolved: 'Resolved',
  submitted: 'Submitted',
}
const groups = [
  { kind: 'incident', title: 'Incidents', statuses: ['new', 'triaged', 'assigned', 'resolved'] },
  { kind: 'service_request', title: 'Service requests', statuses: ['submitted'] },
]

export function LiveWorkspaceOverview({ identity }: { identity: Identity }) {
  const [result, setResult] = useState<{ data?: Overview; error?: string }>()
  useEffect(() => {
    const controller = new AbortController()
    void protectedRead<Overview>('/api/v1/workspace/ticket-summary', identity.id, controller.signal).then(
      (data) => { if (!controller.signal.aborted) setResult({ data }) },
      (error: unknown) => { if (!controller.signal.aborted) setResult({ error: errorMessage(error) }) },
    )
    return () => controller.abort()
  }, [identity.id])
  const data = result?.data
  const organization = data?.scope === 'organization'
  const metrics = data ? [
    { label: organization ? 'Total tickets' : 'Incidents in your queue', value: data.total },
    { label: 'Awaiting triage', value: data.counts.find((row) => row.kind === 'incident' && row.status === 'new')?.count ?? 0 },
    { label: 'Resolved', value: data.counts.find((row) => row.kind === 'incident' && row.status === 'resolved')?.count ?? 0 },
    organization
      ? { label: 'Service requests', value: data.counts.filter((row) => row.kind === 'service_request').reduce((sum, row) => sum + row.count, 0) }
      : { label: 'My open assignments', value: data.assigned_to_me },
  ] : []

  return <div className="space-y-6">
    <PageHeading title={`Welcome, ${identity.display_name}`}
      description={organization ? 'Organization-wide ticket statistics.' : data ? 'Ticket statistics for your L1 queue.' : 'Workspace overview.'}
      actions={data?.can_review
        ? <ActionLink href="/workspace/queue">Open intake queue</ActionLink>
        : <ActionLink href="/workspace/profile" variant="outline">Open profile</ActionLink>} />
    {!result && <div className="grid min-h-40 place-items-center"><Spinner aria-label="Loading workspace statistics" /></div>}
    {result?.error && <Alert variant="destructive"><AlertTitle>{result.error}</AlertTitle></Alert>}
    {data && !organization && !data.can_review &&
      <p className="rounded-xl border bg-card p-4 text-sm text-muted-foreground">You don’t have access to an L1 queue yet.</p>}
    {data && (organization || data.can_review) && <>
      <dl className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        {metrics.map(({ label, value }) => <div key={label} className="rounded-xl border bg-card p-4">
          <dt className="text-sm text-muted-foreground">{label}</dt>
          <dd className="mt-2 text-3xl font-semibold tabular-nums">{value}</dd>
        </div>)}
      </dl>
      <section aria-labelledby="workspace-status-title">
        <h2 id="workspace-status-title" className="mb-3 text-lg font-semibold">Tickets by status</h2>
        <div className={`grid gap-4 ${organization ? 'lg:grid-cols-2' : ''}`}>
          {groups.filter((group) => organization || group.kind === 'incident').map((group) =>
            <Card key={group.kind}><CardContent className="space-y-4">
              <h3 className="font-semibold">{group.title}</h3>
              <ul className="space-y-3">
                {group.statuses.map((status) => {
                  const count = data.counts.find((row) => row.kind === group.kind && row.status === status)?.count ?? 0
                  return <li key={status}>
                    <div className="mb-1 flex justify-between gap-2 text-sm">
                      <span>{statusLabels[status]}</span><span className="font-semibold tabular-nums">{count}</span>
                    </div>
                    <div className="h-2 overflow-hidden rounded-full bg-muted" aria-hidden="true">
                      <div className="h-full rounded-full bg-primary" style={{ width: `${data.total ? 100 * count / data.total : 0}%` }} />
                    </div>
                  </li>
                })}
              </ul>
            </CardContent></Card>
          )}
        </div>
      </section>
    </>}
  </div>
}
