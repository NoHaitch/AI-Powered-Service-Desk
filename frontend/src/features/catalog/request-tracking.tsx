import { useEffect, useState } from 'react'
import { RiArrowLeftLine } from '@remixicon/react'
import { ActionLink, PageHeading, StatusBadge } from '@/app/ui'
import { TicketPeople } from '@/features/account/profile-avatar'
import { TicketAttachments } from '@/features/attachments/attachments'
import { protectedRead } from '@/features/auth/client'
import { Alert, AlertTitle } from '@/shared/components/ui/alert'
import { Button } from '@/shared/components/ui/button'
import { Card, CardContent } from '@/shared/components/ui/card'
import { Spinner } from '@/shared/components/ui/spinner'
import { requestError } from './catalog-api'

type Summary = {
  id: string
  reference: string
  summary: string
  service_title: string
  status: 'submitted'
  created_at: string
}
type Detail = Summary & { answers: { key: string; label: string; value: string }[] }

const endpoint = '/api/v1/service-requests'

function useRequests<T>(path: string, actor: string) {
  const [result, setResult] = useState<{ path: string; actor: string; data?: T; error?: string }>()
  useEffect(() => {
    const controller = new AbortController()
    void protectedRead<T>(path, actor, controller.signal).then(
      (data) => { if (!controller.signal.aborted) setResult({ path, actor, data }) },
      (error: unknown) => { if (!controller.signal.aborted) setResult({ path, actor, error: requestError(error) }) },
    )
    return () => controller.abort()
  }, [path, actor])
  return result?.path === path && result.actor === actor ? result : undefined
}

export function TicketTypeLinks({ requests = false }: { requests?: boolean }) {
  return <nav className="flex flex-wrap gap-2" aria-label="Ticket types">
    <ActionLink href="/portal/tickets" variant={requests ? 'outline' : 'default'}>Incidents</ActionLink>
    <ActionLink href="/portal/tickets/requests" variant={requests ? 'default' : 'outline'}>Service requests</ActionLink>
  </nav>
}

export function EmployeeRequests({ actor }: { actor: string }) {
  const [page, setPage] = useState(0)
  const result = useRequests<Summary[]>(`${endpoint}?limit=10&offset=${page * 10}`, actor)
  return <div className="space-y-5">
    <PageHeading title="My Tickets" description="Track your service requests."
      actions={<ActionLink href="/portal/catalog">Open service catalog</ActionLink>} />
    <TicketTypeLinks requests />
    {!result ? <Spinner aria-label="Loading service requests" />
      : result.error ? <Alert variant="destructive"><AlertTitle>{result.error}</AlertTitle></Alert>
        : result.data?.length ? <ul className="divide-y rounded-xl border bg-card">
          {result.data.map((item) => <li key={item.id} className="flex flex-wrap items-center justify-between gap-3 p-4">
            <div className="min-w-0">
              <a className="break-words font-semibold text-primary hover:underline" href={`/portal/requests/${item.id}`}>{item.summary}</a>
              <p className="text-sm text-muted-foreground">{item.reference} · {item.service_title}</p>
            </div>
            <StatusBadge status={item.status} />
          </li>)}
        </ul> : <p className="text-sm text-muted-foreground">No service requests on this page.</p>}
    <nav className="flex justify-end gap-2" aria-label="Service request pages">
      <Button variant="outline" size="sm" disabled={!page} onClick={() => setPage(page - 1)}>Previous</Button>
      <Button variant="outline" size="sm" disabled={result?.data?.length !== 10} onClick={() => setPage(page + 1)}>Next</Button>
    </nav>
  </div>
}

export function EmployeeRequest({ id, actor }: { id: string; actor: string }) {
  const path = `${endpoint}/${id}`
  const result = useRequests<Detail>(path, actor)
  const request = result?.data
  return <div className="mx-auto max-w-3xl space-y-5">
    <ActionLink href="/portal/tickets/requests" variant="ghost"><RiArrowLeftLine aria-hidden="true" /> Back to service requests</ActionLink>
    {!result ? <Spinner aria-label="Loading service request" />
      : result.error ? <Alert variant="destructive"><AlertTitle>{result.error}</AlertTitle></Alert>
        : request && <>
          <PageHeading title={request.summary} description={`${request.reference} · ${request.service_title}`}
            actions={<StatusBadge status={request.status} />} />
          {new URLSearchParams(window.location.search).get('result') === 'submitted' &&
            <Alert><AlertTitle>Service request submitted</AlertTitle></Alert>}
          <Card><CardContent className="space-y-5">
            <dl className="space-y-4">
              {request.answers.map(({ key, label, value }) => <div key={key}>
                <dt className="font-semibold">{label}</dt>
                <dd className="whitespace-pre-wrap break-words text-sm text-muted-foreground">{value}</dd>
              </div>)}
            </dl>
            <TicketPeople endpoint={path} actor={actor} />
              <TicketAttachments endpoint={path} actor={actor} />
          </CardContent></Card>
        </>}
  </div>
}
