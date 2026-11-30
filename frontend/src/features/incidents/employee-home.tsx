import { useEffect, useState } from 'react'
import { RiArrowRightLine, RiCheckboxCircleLine, RiFileList3Line, RiSearchEyeLine } from '@remixicon/react'
import { ActionLink, PageHeading, StatusBadge } from '@/app/ui'
import { errorMessage, protectedRead, type Identity } from '@/features/auth/client'
import { Alert, AlertTitle } from '@/shared/components/ui/alert'
import { Button } from '@/shared/components/ui/button'
import { Card, CardContent } from '@/shared/components/ui/card'
import { Spinner } from '@/shared/components/ui/spinner'

type Summary = {
  total: number
  reviewed: number
  resolved: number
  recent: {
    id: string
    kind: 'incident' | 'service_request'
    reference: string
    summary: string
    status: 'new' | 'triaged' | 'assigned' | 'resolved' | 'submitted'
    updated_at: string
  }[]
}

export function EmployeeHome({ identity }: { identity: Identity }) {
  const [attempt, setAttempt] = useState(0)
  const [result, setResult] = useState<{ data?: Summary; error?: string }>()
  const actor = identity.id
  useEffect(() => {
    const controller = new AbortController()
    void protectedRead<Summary>('/api/v1/portal/ticket-summary', actor, controller.signal).then(
      (data) => { if (!controller.signal.aborted) setResult({ data }) },
      (error: unknown) => { if (!controller.signal.aborted) setResult({ error: errorMessage(error) }) },
    )
    return () => controller.abort()
  }, [actor, attempt])

  const summary = result?.data
  const groups = summary ? [
    { label: 'Awaiting review', count: summary.total - summary.reviewed, color: 'bg-blue-200 dark:bg-blue-800' },
    { label: 'Reviewed, still open', count: summary.reviewed - summary.resolved, color: 'bg-blue-500' },
    { label: 'Resolved', count: summary.resolved, color: 'bg-blue-800 dark:bg-blue-300' },
  ] : []
  const date = new Intl.DateTimeFormat(undefined, { dateStyle: 'medium', timeStyle: 'short' })

  return <div className="space-y-6">
    <section className="brand-hero space-y-5 rounded-4xl border border-border p-8 sm:p-12">
      <PageHeading title={`Welcome, ${identity.display_name}`} description="Report a workplace IT issue or check how your tickets are progressing." />
      <div className="flex flex-wrap gap-2">
        <ActionLink href="/portal/incidents/new">Report an incident</ActionLink>
        <ActionLink href="/portal/tickets" variant="outline">My Tickets</ActionLink>
      </div>
    </section>
    {!result && <div className="grid min-h-40 place-items-center"><Spinner aria-label="Loading ticket summary" /></div>}
    {result?.error && <Alert variant="destructive">
      <AlertTitle>{result.error}</AlertTitle>
      <Button variant="outline" size="sm" onClick={() => { setResult(undefined); setAttempt(attempt + 1) }}>Retry</Button>
    </Alert>}
    {summary && <>
      <section aria-labelledby="ticket-overview" className="space-y-3">
        <h2 id="ticket-overview" className="text-xl font-semibold">Your ticket overview</h2>
        <dl className="grid gap-3 sm:grid-cols-3">
          {[
            { label: 'Tickets submitted', count: summary.total, icon: RiFileList3Line },
            { label: 'Reviewed by support', count: summary.reviewed, icon: RiSearchEyeLine },
            { label: 'Resolved', count: summary.resolved, icon: RiCheckboxCircleLine },
          ].map(({ label, count, icon: Icon }) => <div key={label} className="rounded-xl border bg-card p-4">
            <dt className="flex items-center gap-2 text-sm text-muted-foreground"><Icon aria-hidden="true" className="size-5 text-primary" />{label}</dt>
            <dd className="mt-2 text-3xl font-semibold tabular-nums">{count}</dd>
          </div>)}
        </dl>
      </section>
      <div className="grid gap-4 lg:grid-cols-[minmax(0,2fr)_minmax(0,3fr)]">
        <Card><CardContent className="space-y-4">
          <h2 className="text-lg font-semibold">Current status</h2>
          {summary.total > 0 ? <>
            <div className="flex h-3 overflow-hidden rounded-full bg-muted" aria-hidden="true">
              {groups.map(({ label, count, color }) => count > 0 &&
                <div key={label} className={color} style={{ width: `${count / summary.total * 100}%` }} />)}
            </div>
            <ul className="space-y-2">
              {groups.map(({ label, count, color }) => <li key={label} className="flex items-center gap-2 text-sm">
                <span aria-hidden="true" className={`size-2.5 rounded-full ${color}`} />
                <span>{label}</span><span className="ml-auto font-semibold tabular-nums">{count}</span>
              </li>)}
            </ul>
          </> : <p className="text-sm text-muted-foreground">Your ticket status breakdown will appear after you submit a ticket.</p>}
        </CardContent></Card>
        <Card><CardContent className="space-y-3">
          <h2 className="text-lg font-semibold">Recently updated</h2>
          {summary.recent.length ? <ul className="divide-y">
            {summary.recent.map((ticket) => <li key={ticket.id}>
              <a href={ticket.kind === 'incident' ? `/portal/tickets/${ticket.id}` : `/portal/requests/${ticket.id}`}
                className="flex flex-wrap items-center justify-between gap-2 rounded-sm py-3 hover:text-primary">
                <span className="min-w-0">
                  <span className="block break-words font-medium">{ticket.summary}</span>
                  <span className="block text-xs text-muted-foreground">{ticket.reference} · {date.format(new Date(ticket.updated_at))}</span>
                </span>
                <span className="flex items-center gap-2"><StatusBadge status={ticket.status} /><RiArrowRightLine className="size-4" aria-hidden="true" /></span>
              </a>
            </li>)}
          </ul> : <p className="text-sm text-muted-foreground">You haven’t submitted any tickets yet.</p>}
        </CardContent></Card>
      </div>
    </>}
  </div>
}
