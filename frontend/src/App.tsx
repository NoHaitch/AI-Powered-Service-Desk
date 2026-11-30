import { EmployeeRequest, EmployeeRequests } from '@/features/catalog/request-tracking'
import { lazy, Suspense, useEffect, useState } from 'react'

import { AppErrorBoundary } from '@/app/error-boundary'
import { TopLayout, WorkspaceLayout } from '@/app/layouts'
import { ErrorPage, InformationPage, PlannedPage, type ErrorCode } from '@/app/public-pages'
import { ActionLink, PageHeading } from '@/app/ui'
import { LiveProfile } from '@/features/account/live-profile'
import { homeForIdentity, restoreSession, subscribeAuthChanges, type Identity } from '@/features/auth/client'
import { LoginPage } from '@/features/auth/login-page'
import { RegisterPage } from '@/features/auth/register-page'
import { EmployeeHome } from '@/features/incidents/employee-home'
import { IncidentForm } from '@/features/incidents/incident-form'
import { LiveWorkspaceOverview } from '@/features/incidents/live-workspace-overview'
import { LiveIncident, LiveIncidents } from '@/features/incidents/live-incidents'
import { Spinner } from '@/shared/components/ui/spinner'

const ServiceCatalog = lazy(() => import('@/features/catalog/catalog-pages').then(({ ServiceCatalog }) => ({ default: ServiceCatalog })))
const ServiceRequestPage = lazy(() => import('@/features/catalog/catalog-pages').then(({ ServiceRequestPage }) => ({ default: ServiceRequestPage })))
const KnowledgeList = lazy(() => import('@/features/knowledge/knowledge-pages').then(({ KnowledgeList }) => ({ default: KnowledgeList })))
const KnowledgeArticle = lazy(() => import('@/features/knowledge/knowledge-pages').then(({ KnowledgeArticle }) => ({ default: KnowledgeArticle })))

const loadingPage = (
  <div className="grid min-h-48 flex-1 place-items-center px-5 py-8">
    <Spinner aria-label="Loading page" className="size-7 text-primary" />
  </div>
)

const plannedFeatures = new Map([
  ['/portal/requests/new', 'Service requests'],
  ['/portal/assistant', 'AI assistant'],
  ['/portal/notifications', 'Notifications'],
  ['/workspace/access', 'User & access management'],
  ['/workspace/knowledge', 'Knowledge management'],
  ['/workspace/settings', 'System settings'],
  ['/workspace/assignments', 'Assignments'],
  ['/workspace/notifications', 'Notifications'],
])
const errorRoutes = new Map<string, ErrorCode>([
  ['/error/401', 401], ['/error/403', 403], ['/error/404', 404], ['/error/500', 500], ['/error/503', 503],
])

type Session = { state: 'loading' | 'unavailable' | 'ready'; identity?: Identity }

function useSession() {
  const [session, setSession] = useState<Session>({ state: 'loading' })
  useEffect(() => {
    let active = true
    let sequence = 0
    function load() {
      const current = ++sequence
      void restoreSession().then(
        (identity) => { if (active && current === sequence) setSession({ state: 'ready', identity: identity ?? undefined }) },
        () => { if (active && current === sequence) setSession({ state: 'unavailable' }) },
      )
    }
    load()
    const unsubscribe = subscribeAuthChanges(() => {
      setSession({ state: 'loading' })
      load()
    })
    return () => { active = false; unsubscribe() }
  }, [])
  return session
}

function RoutedPage() {
  const requested = window.location.pathname.replace(/\/+$/, '') || '/'
  const path = requested === '/' ? '/login' : requested
  const session = useSession()
  const identity = session.identity
  const home = identity ? homeForIdentity(identity) : '/login'
  const error = (code: ErrorCode) => <TopLayout path={path} identity={identity} sessionLoading={session.state === 'loading'}><ErrorPage code={code} home={home} /></TopLayout>

  const status = errorRoutes.get(path)
  if (status) return error(status)
  if (path === '/about' || path === '/help') {
    return <TopLayout path={path} identity={identity} sessionLoading={session.state === 'loading'}><InformationPage help={path === '/help'} /></TopLayout>
  }
  if (path === '/login' || path === '/register') {
    return <TopLayout path={path} identity={identity} sessionLoading={session.state === 'loading'}>
      {session.state === 'loading' ? loadingPage : identity ? (
        <div className="mx-auto w-full max-w-xl space-y-4 px-5 py-10">
          <PageHeading title="You are signed in" description={identity.display_name} />
          <ActionLink href={home}>Continue to Service Desk</ActionLink>
        </div>
      ) : path === '/register' ? <RegisterPage /> : <LoginPage />}
    </TopLayout>
  }

  const area = path.split('/')[1]
  if (area !== 'portal' && area !== 'workspace') return error(404)
  if (session.state === 'loading') {
    return area === 'workspace'
      ? <WorkspaceLayout path={path}>{loadingPage}</WorkspaceLayout>
      : <TopLayout path={path} employee sessionLoading>{loadingPage}</TopLayout>
  }
  if (session.state === 'unavailable') return error(503)
  if (!identity) return error(401)

  const employee = identity.roles.includes('employee')
  const agent = identity.roles.includes('agent')
  const admin = identity.roles.includes('administrator')
  if (area === 'portal' ? !employee : !(agent || admin)) return error(403)

  const ticket = /^\/(?:portal|workspace)\/tickets\/([\da-f]{8}-[\da-f]{4}-[\da-f]{4}-[\da-f]{4}-[\da-f]{12})$/i.exec(path)
  const knowledge = /^\/portal\/knowledge\/([^/]+)$/.exec(path)
  const service = /^\/portal\/requests\/new\/([^/]+)$/.exec(path)
  const requestTicket = /^\/portal\/requests\/([\da-f]{8}-[\da-f]{4}-[\da-f]{4}-[\da-f]{4}-[\da-f]{12})$/i.exec(path)
  const planned = plannedFeatures.get(path)
  let page
  if (area === 'portal') {
    if (path === '/portal') {
      page = <EmployeeHome key={identity.id} identity={identity} />
    } else if (path === '/portal/incidents/new') page = <IncidentForm actor={identity.id} />
    else if (path === '/portal/tickets') page = <LiveIncidents actor={identity.id} />
    else if (path === '/portal/tickets/requests') page = <EmployeeRequests actor={identity.id} />
    else if (requestTicket) page = <EmployeeRequest id={requestTicket[1]} actor={identity.id} />
    else if (ticket) page = <LiveIncident id={ticket[1]} actor={identity.id} staff={false} />
    else if (path === '/portal/profile') page = <LiveProfile identity={identity} />
    else if (path === '/portal/catalog') page = <ServiceCatalog actor={identity.id} />
    else if (service) page = <ServiceRequestPage slug={service[1]} actor={identity.id} />
    else if (path === '/portal/knowledge') page = <KnowledgeList actor={identity.id} />
    else if (knowledge) page = <KnowledgeArticle slug={knowledge[1]} actor={identity.id} />
    else if (planned) page = <PlannedPage title={planned} description="This workflow is currently unavailable." back="/portal" />
    else return error(404)

    return <TopLayout path={path} identity={identity} employee>
      <Suspense fallback={loadingPage}>
        <div className={`flex-1 ${knowledge || path === '/portal/knowledge' ? 'bg-card dark:bg-background' : 'bg-desk-surface'}`}>
          <div className="mx-auto max-w-7xl px-5 py-8 sm:px-8">{page}</div>
        </div>
      </Suspense>
    </TopLayout>
  }

  if (path === '/workspace') {
    page = <LiveWorkspaceOverview key={identity.id} identity={identity} />
  } else if (path === '/workspace/profile') page = <LiveProfile identity={identity} />
  else if (path === '/workspace/queue' || path === '/workspace/tickets' || ticket) {
    if (!agent) return error(403)
    page = ticket ? <LiveIncident id={ticket[1]} actor={identity.id} staff /> : <LiveIncidents actor={identity.id} staff />
  } else if (planned) {
    if (['/workspace/access', '/workspace/settings', '/workspace/knowledge'].includes(path) && !admin) return error(403)
    page = <PlannedPage title={planned} description="This workflow is currently unavailable." back="/workspace" />
  } else return error(404)

  return <WorkspaceLayout path={path} identity={identity}><Suspense fallback={loadingPage}>{page}</Suspense></WorkspaceLayout>
}

export default function App() {
  return <AppErrorBoundary><RoutedPage /></AppErrorBoundary>
}
