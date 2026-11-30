import { ApiError, errorMessage } from '@/features/auth/client'

export type ServiceSummary = {
  id: string
  title: string
  category: string
  description: string
  processingEstimate: string
}

type Field = {
  title: string
  type: 'string'
  description?: string
  minLength?: number
  maxLength?: number
  format?: 'date'
  enum?: string[]
  'x-widget'?: 'textarea'
}

type Rule = {
  if: { properties: Record<string, { const: string }>; required: string[] }
  then: { required: string[] }
}

type FormSchema = {
  properties: Record<string, Field>
  required: string[]
  'x-field-order': string[]
  allOf?: Rule[]
}

export type ServiceDetail = ServiceSummary & {
  details: string
  criteria: string
  preparation: string[]
  form_version: number
  form_schema: FormSchema
}

export function requiredFields(schema: FormSchema, values: Record<string, string>) {
  const required = new Set(schema.required)
  for (const rule of schema.allOf ?? []) {
    if (Object.entries(rule.if.properties).every(([id, property]) => values[id] === property.const)) {
      for (const id of rule.then.required) required.add(id)
    }
  }
  return required
}
export function requestError(error: unknown) {
  if (error instanceof ApiError && error.status === 404) {
    return navigator.language.split('-')[0] === 'id'
      ? 'Permintaan layanan ini tidak tersedia.'
      : 'This service request is unavailable.'
  }
  return errorMessage(error)
}
