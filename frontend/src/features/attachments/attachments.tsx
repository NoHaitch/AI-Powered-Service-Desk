import { useEffect, useId, useState } from 'react'
import { RiDownloadLine, RiFileUploadLine } from '@remixicon/react'

import { errorMessage, protectedRead } from '@/features/auth/client'
import { Button } from '@/shared/components/ui/button'
import { Input } from '@/shared/components/ui/input'
import { fileSize, text } from './attachment-copy'
import type { useAttachmentSelection } from './use-attachment-selection'

type Attachment = { id: string; filename: string; size: number }

export function AttachmentPicker({ selection, disabled }: {
  selection: ReturnType<typeof useAttachmentSelection>; disabled: boolean
}) {
  const { limits, failure, selected, transferring, add, retry, remove } = selection
  const copy = text()
  const fieldId = useId()
  const limitsId = fieldId + '-limits'
  const locked = disabled || transferring
  return (
    <fieldset className="space-y-3">
      <legend className="text-sm font-semibold">{copy.optional}</legend>
      {limits && <div className="space-y-2 rounded-xl border border-dashed border-border bg-muted/35 p-4"
        onDragOver={(event) => event.preventDefault()}
        onDrop={(event) => { event.preventDefault(); if (!locked) void add(Array.from(event.dataTransfer.files)) }}>
        <label htmlFor={fieldId} className="flex items-center gap-2 text-sm font-medium">
          <RiFileUploadLine aria-hidden="true" className="size-4" /> {copy.drop}
        </label>
        <Input id={fieldId} type="file" multiple disabled={locked} accept={Object.keys(limits.extensions).join(',')}
          aria-describedby={limitsId} onChange={(event) => {
            void add(Array.from(event.currentTarget.files ?? []))
            event.currentTarget.value = ''
          }} />
        <p id={limitsId} className="text-xs text-muted-foreground">
          {copy.formats} {copy.maximum(limits.max_ticket_count, fileSize(limits.max_file_bytes), fileSize(limits.max_ticket_bytes))}
        </p>
      </div>}
      {!limits && !failure && <p className="text-sm text-muted-foreground" role="status">{copy.loading}</p>}
      {failure && <p className="text-sm text-destructive" role="alert">{failure}</p>}
      {selected.length > 0 && <ul className="divide-y rounded-xl border">
        {selected.map((row) => <li key={row.key} className="flex flex-wrap items-center justify-between gap-2 p-3 text-sm">
          <div className="min-w-0 space-y-1">
            <p className="break-all font-medium">{row.file.name}</p>
            <div className="flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
              {fileSize(row.file.size)}
              {row.state === 'ready' && <span role="status">{copy.ready}</span>}
              {row.state === 'removing' && <span role="status">{copy.removing}</span>}
              {row.state === 'uploading' && <>
                <progress className="w-24 accent-primary" aria-label={row.file.name} value={row.progress} max={100} />
                {row.progress === 100 && <span role="status">{copy.verifying}</span>}
              </>}
            </div>
            {row.error && <p className="text-xs text-destructive" role="alert">{row.error}</p>}
          </div>
          <div className="flex gap-2">
            {row.state === 'error' && <Button type="button" size="sm" variant="outline" disabled={locked} onClick={() => void retry(row)}>{copy.retry}</Button>}
            <Button type="button" size="sm" variant="ghost" disabled={locked} onClick={() => void remove(row)}>{copy.remove}</Button>
          </div>
        </li>)}
      </ul>}
    </fieldset>
  )
}

export function TicketAttachments({ endpoint, actor }: { endpoint: string; actor: string }) {
  const path = `${endpoint}/attachments`
  const [result, setResult] = useState<{ path: string; items?: Attachment[]; error?: string }>()
  const copy = text()
  useEffect(() => {
    const controller = new AbortController()
    void protectedRead<Attachment[]>(path, actor, controller.signal).then(
      (items) => { if (!controller.signal.aborted) setResult({ path, items }) },
      (error: unknown) => { if (!controller.signal.aborted) setResult({ path, error: errorMessage(error) }) },
    )
    return () => controller.abort()
  }, [path, actor])
  return (
    <section className="space-y-2" aria-labelledby="ticket-attachments-title">
      <h2 id="ticket-attachments-title" className="font-semibold">{copy.title}</h2>
      {result?.path !== path ? <p className="text-sm text-muted-foreground" role="status">{copy.loading}</p>
        : result.error ? <p className="text-sm text-destructive" role="alert">{result.error}</p>
          : result.items?.length ? <ul className="space-y-2">
            {result.items.map((file) => <li key={file.id} className="flex flex-wrap items-center gap-2 text-sm">
              <a href={`${path}/${file.id}`} download aria-label={copy.download(file.filename)}
                className="inline-flex items-center gap-2 break-all font-medium text-primary hover:underline">
                <RiDownloadLine aria-hidden="true" className="size-4 shrink-0" /> {file.filename}
              </a>
              <span className="text-xs text-muted-foreground">{fileSize(file.size)}</span>
            </li>)}
          </ul> : <p className="text-sm text-muted-foreground">{copy.empty}</p>}
    </section>
  )
}
