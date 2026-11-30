import { useEffect, useState, type ChangeEvent, type FormEvent } from 'react'
import { RiArrowDownLine, RiArrowLeftLine, RiArrowRightLine, RiTimeLine } from '@remixicon/react'

import { BrowseFilters } from '@/app/browse-filters'
import { ActionLink, PageHeading } from '@/app/ui'
import { ApiError, errorMessage, protectedRead, protectedWrite } from '@/features/auth/client'
import { AttachmentPicker } from '@/features/attachments/attachments'
import { useAttachmentSelection } from '@/features/attachments/use-attachment-selection'
import { Alert, AlertTitle } from '@/shared/components/ui/alert'
import { Badge } from '@/shared/components/ui/badge'
import { Button } from '@/shared/components/ui/button'
import { Card, CardContent, CardHeader } from '@/shared/components/ui/card'
import { DeskSelect } from '@/shared/components/ui/desk-select'
import { Input } from '@/shared/components/ui/input'
import { Textarea } from '@/shared/components/ui/textarea'
import { Spinner } from '@/shared/components/ui/spinner'
import { requestError, requiredFields, type ServiceDetail, type ServiceSummary } from './catalog-api'

function useCatalog<T>(path: string, actor: string) {
  const [response, setResponse] = useState<{ data?: T; error?: string }>()
  useEffect(() => {
    const controller = new AbortController()
    void protectedRead<T>(path, actor, controller.signal).then(
      (data) => { if (!controller.signal.aborted) setResponse({ data }) },
      (error: unknown) => {
        if (!controller.signal.aborted) setResponse({
          error: error instanceof ApiError && error.status === 404 ? 'Service unavailable.' : errorMessage(error),
        })
      },
    )
    return () => controller.abort()
  }, [path, actor])
  return response
}

function ProcessingEstimate({ estimate }: { estimate: string }) {
  return (
    <span className="inline-flex items-center gap-1.5 text-sm font-medium text-muted-foreground">
      <RiTimeLine className="size-4 shrink-0" aria-hidden="true" />
      <span className="sr-only">Estimated processing time: </span>
      {estimate}
    </span>
  )
}

export function ServiceCatalog({ actor }: { actor: string }) {
  const result = useCatalog<ServiceSummary[]>('/api/v1/catalog', actor)
  const [query, setQuery] = useState('')
  const [category, setCategory] = useState('')
  if (!result) return <Spinner aria-label="Loading services" />
  if (!result.data) return <Alert variant="destructive"><AlertTitle>{result.error}</AlertTitle></Alert>

  const services = result.data
  const categories = [...new Set(services.map(({ category }) => category))].sort()
  const needle = query.trim().toLowerCase()
  const results = services.filter((service) => (!category || service.category === category)
    && `${service.title} ${service.description} ${service.category}`.toLowerCase().includes(needle))

  return (
    <div className="space-y-5">
      <PageHeading title="Service catalog" description="Find and request standard IT services." />
      <BrowseFilters query={query} category={category} categories={categories} onQuery={setQuery} onCategory={setCategory} />
      <p className="text-sm text-muted-foreground" aria-live="polite">{results.length} {results.length === 1 ? 'service' : 'services'}</p>
      {results.length ? <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        {results.map((service) => (
          <Card key={service.id} className="border border-border shadow-none ring-0">
            <CardHeader><Badge variant="outline" className="bg-muted text-muted-foreground">{service.category}</Badge><h2 className="mt-2 text-lg font-bold">{service.title}</h2></CardHeader>
            <CardContent className="space-y-4">
              <p className="text-sm text-muted-foreground">{service.description}</p>
              <p><ProcessingEstimate estimate={service.processingEstimate} /></p>
              <a className="inline-flex items-center gap-1.5 rounded-sm text-sm font-semibold text-primary underline-offset-4 hover:underline focus-visible:underline"
                href={`/portal/requests/new/${service.id}`}>
                Open request <RiArrowRightLine className="size-4" aria-hidden="true" />
              </a>
            </CardContent>
          </Card>
        ))}
      </div> : <p className="rounded-2xl border bg-card p-6 text-sm text-muted-foreground">No services match your filters.</p>}
    </div>
  )
}

export function ServiceRequestPage({ slug, actor }: { slug: string; actor: string }) {
  const result = useCatalog<ServiceDetail>(`/api/v1/catalog/${encodeURIComponent(slug)}`, actor)
  if (!result) return <Spinner aria-label="Loading service" />
  if (!result.data) return <Alert variant="destructive"><AlertTitle>{result.error}</AlertTitle></Alert>
  return <RequestForm key={slug} service={result.data} actor={actor} />
}

function RequestForm({ service: initialService, actor }: { service: ServiceDetail; actor: string }) {
  const [service, setService] = useState(initialService)
  const [values, setValues] = useState<Record<string, string>>({})
  const [busy, setBusy] = useState(false)
  const [failure, setFailure] = useState('')
  const [stale, setStale] = useState(false)
  const attachments = useAttachmentSelection(actor)
  const indonesian = navigator.language.split('-')[0] === 'id'
  const schema = service.form_schema
  const required = requiredFields(schema, values)

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (busy || stale) return
    if (attachments.blocked) {
      setFailure(attachments.waitMessage)
      return
    }
    if ([...required].some((field) => !values[field]?.trim())) {
      setFailure(indonesian ? 'Isi semua kolom wajib.' : 'Complete all required fields.')
      return
    }
    setBusy(true)
    setFailure('')
    try {
      const saved = await protectedWrite<{ id: string }>('/api/v1/service-requests', actor, {
        service_slug: service.id,
        form_version: service.form_version,
        answers: values,
        attachment_ids: attachments.ids,
      })
      window.location.assign(`/portal/requests/${saved.id}?result=submitted`)
    } catch (error) {
      if (error instanceof ApiError && error.status === 409) {
        setStale(true)
        setFailure(indonesian ? 'Formulir berubah. Muat ulang untuk memakai versi terbaru.' : 'This form changed. Reload to use the current version.')
      } else {
        setFailure(requestError(error))
      }
      setBusy(false)
    }
  }

  async function reloadForm() {
    setBusy(true)
    try {
      const current = await protectedRead<ServiceDetail>(`/api/v1/catalog/${encodeURIComponent(service.id)}`, actor)
      setValues((previous) => Object.fromEntries(Object.entries(previous).filter(([key, value]) => {
        const field = current.form_schema.properties[key]
        const old = schema.properties[key]
        return field && old && field.title === old.title && field.format === old.format &&
          (!field.enum || field.enum.includes(value))
      })))
      setService(current)
      setStale(false)
      setFailure('')
    } catch (error) {
      setFailure(requestError(error))
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="mx-auto w-full max-w-3xl space-y-6">
      <ActionLink href="/portal/catalog" variant="ghost">
        <RiArrowLeftLine aria-hidden="true" /> Back to service catalog
      </ActionLink>
      <PageHeading title={service.title} description={(
        <span className="inline-flex flex-wrap items-center gap-x-3 gap-y-1">
          <span>{service.description}</span>
          <ProcessingEstimate estimate={service.processingEstimate} />
        </span>
      )}
        actions={<ActionLink href="#request-form">Fill out request form <RiArrowDownLine aria-hidden="true" /></ActionLink>} />
      <section aria-labelledby="service-details" className="space-y-4 border-y border-border py-5">
        <h2 id="service-details" className="text-lg font-semibold">Service details</h2>
        <p className="text-sm leading-relaxed text-muted-foreground">{service.details}</p>
        <div className="space-y-2">
          <h3 className="text-sm font-semibold">When to use this service</h3>
          <p className="text-sm leading-relaxed text-muted-foreground">{service.criteria}</p>
        </div>
        <div className="space-y-2">
          <h3 className="text-sm font-semibold">What to prepare</h3>
          <ul className="list-disc space-y-1 pl-5 text-sm leading-relaxed text-muted-foreground">
            {service.preparation.map((item) => <li key={item}>{item}</li>)}
          </ul>
        </div>
      </section>
      <Card className="border border-border shadow-none ring-0">
        <CardHeader>
          <h2 id="request-form" tabIndex={-1} className="scroll-mt-6 text-lg font-semibold">Request form</h2>
          <p className="text-xs text-muted-foreground">The processing estimate starts after required details and any approvals are in place.</p>
        </CardHeader>
        <CardContent>
          <form aria-labelledby="request-form" className="space-y-4" onSubmit={submit}>
            {schema['x-field-order'].map((id) => {
              const field = schema.properties[id]
              const props = {
                name: id, required: required.has(id), value: values[id] ?? '', disabled: busy || stale,
                onChange: (event: ChangeEvent<HTMLInputElement | HTMLSelectElement | HTMLTextAreaElement>) => {
                  setValues({ ...values, [id]: event.target.value })
                },
              }
              return <label className="filter-label" key={id}>
                <span>{field.title}{!required.has(id) && <span className="font-normal text-muted-foreground"> (optional)</span>}</span>
                {field.enum ? <DeskSelect {...props}>
                  <option value="">Select an option</option>
                  {field.enum.map((option) => <option key={option} value={option}>{option}</option>)}
                </DeskSelect> : field['x-widget'] === 'textarea' ? (
                  <Textarea {...props} rows={5} minLength={field.minLength} maxLength={field.maxLength} />
                ) : (
                  <Input {...props} type={field.format === 'date' ? 'date' : 'text'}
                    minLength={field.minLength} maxLength={field.maxLength} />
                )}
                {field.description && <span className="font-normal text-muted-foreground">{field.description}</span>}
              </label>
            })}
            <AttachmentPicker selection={attachments} disabled={busy || stale} />
            {failure && <Alert variant="destructive"><AlertTitle>{failure}</AlertTitle></Alert>}
            {stale && <Button type="button" variant="outline" disabled={busy} onClick={() => void reloadForm()}>
              {indonesian ? 'Muat ulang formulir' : 'Reload form'}
            </Button>}
            <Button type="submit" disabled={busy || stale || attachments.transferring}>
              {indonesian ? (busy ? 'Mengirim…' : 'Ajukan permintaan') : (busy ? 'Submitting…' : 'Submit request')}
            </Button>
          </form>
        </CardContent>
      </Card>
    </div>
  )
}
