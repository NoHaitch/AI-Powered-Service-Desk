import { useEffect, useRef, useState } from 'react'

import { ApiError, errorMessage, protectedMutationToken, protectedRead, protectedWrite } from '@/features/auth/client'
import { text } from './attachment-copy'

type Limits = {
  max_file_bytes: number
  max_ticket_count: number
  max_ticket_bytes: number
  extensions: Record<string, string>
}
type Selection = {
  key: string
  file: File
  mediaType: string
  id?: string
  progress: number
  state: 'uploading' | 'ready' | 'error' | 'removing'
  error?: string
}

const staged = '/api/v1/attachments/staged'
async function upload(id: string, file: File, actor: string, progress: (value: number) => void) {
  const token = await protectedMutationToken(actor)
  await new Promise<void>((resolve, reject) => {
    const xhr = new XMLHttpRequest()
    xhr.upload.onprogress = (event) => {
      if (event.lengthComputable) progress(Math.round(event.loaded / event.total * 100))
    }
    xhr.onload = () => xhr.status === 204 ? resolve() : reject(new ApiError(xhr.status))
    xhr.onerror = xhr.ontimeout = () => reject(new Error())
    xhr.open('PUT', `${staged}/${id}/content`)
    xhr.timeout = 75_000
    xhr.setRequestHeader('Content-Type', 'application/octet-stream')
    xhr.setRequestHeader('X-CSRF-Token', token)
    xhr.send(file)
  })
}

export function useAttachmentSelection(actor: string) {
  const [limits, setLimits] = useState<Limits>()
  const [failure, setFailure] = useState('')
  const [selected, setSelected] = useState<Selection[]>([])
  const working = useRef(false)
  const copy = text()

  useEffect(() => {
    const controller = new AbortController()
    void protectedRead<Limits>('/api/v1/attachments/limits', actor, controller.signal).then(
      (value) => { if (!controller.signal.aborted) setLimits(value) },
      (error: unknown) => { if (!controller.signal.aborted) setFailure(errorMessage(error)) },
    )
    return () => controller.abort()
  }, [actor])

  function update(key: string, patch: Partial<Selection>) {
    setSelected((rows) => rows.map((row) => row.key === key ? { ...row, ...patch } : row))
  }

  async function send(row: Selection) {
    update(row.key, { state: 'uploading', progress: 0, error: undefined })
    let id = row.id
    try {
      id ??= (await protectedWrite<{ id: string }>(staged, actor, {
        filename: row.file.name, media_type: row.mediaType, size: row.file.size,
      })).id
      update(row.key, { id })
      await upload(id, row.file, actor, (progress) => update(row.key, { progress }))
      update(row.key, { state: 'ready', progress: 100 })
    } catch (error) {
      update(row.key, {
        state: 'error',
        id: error instanceof ApiError && error.status === 404 ? undefined : id,
        error: error instanceof ApiError && [413, 415, 422].includes(error.status)
          ? copy.rejected : errorMessage(error),
      })
    }
  }

  async function add(files: File[]) {
    if (!limits || working.current || !files.length) return
    setFailure('')
    const rows: Selection[] = []
    let total = selected.reduce((size, row) => size + row.file.size, 0)
    for (const file of files) {
      const extension = file.name.match(/\.[a-z\d]+$/i)?.[0].toLowerCase() ?? ''
      const mediaType = limits.extensions[extension]
      if (!mediaType) { setFailure(copy.type); continue }
      if (!file.size || file.size > limits.max_file_bytes) { setFailure(copy.size); continue }
      if (rows.length + selected.length >= limits.max_ticket_count || total + file.size > limits.max_ticket_bytes) {
        setFailure(copy.limit)
        break
      }
      total += file.size
      rows.push({ key: crypto.randomUUID(), file, mediaType, progress: 0, state: 'uploading' })
    }
    working.current = true
    setSelected((previous) => [...previous, ...rows])
    try {
      for (const row of rows) await send(row)
    } finally {
      working.current = false
    }
  }

  async function retry(row: Selection) {
    if (working.current) return
    working.current = true
    try { await send(row) } finally { working.current = false }
  }

  async function remove(row: Selection) {
    if (working.current) return
    working.current = true
    update(row.key, { state: 'removing' })
    try {
      if (row.id) {
        const token = await protectedMutationToken(actor)
        const response = await fetch(`${staged}/${row.id}`, {
          method: 'DELETE', credentials: 'same-origin', cache: 'no-store', redirect: 'error',
          headers: { 'X-CSRF-Token': token },
        })
        if (!response.ok && response.status !== 404) throw new ApiError(response.status)
      }
      setSelected((rows) => rows.filter((item) => item.key !== row.key))
    } catch (error) {
      update(row.key, { state: 'error', error: errorMessage(error) })
    } finally {
      working.current = false
    }
  }

  const transferring = selected.some((row) => row.state === 'uploading' || row.state === 'removing')
  return {
    limits, failure, selected, transferring, add, retry, remove,
    blocked: selected.some((row) => row.state !== 'ready'),
    ids: selected.flatMap((row) => row.state === 'ready' && row.id ? [row.id] : []),
    waitMessage: copy.wait,
  }
}
