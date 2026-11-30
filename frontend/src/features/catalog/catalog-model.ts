type Field = {
  id: string
  label: string
  required?: boolean
  requiredWhen?: { field: string; value: string }
} & (
  | { type: 'select'; options: readonly string[] }
  | { type: 'text' | 'date' }
)

export type Service = {
  id: string
  category: string
  title: string
  description: string
  details: string
  criteria: string
  processingEstimate: string
  preparation: readonly string[]
  field: string
  hint: string
  fields: readonly Field[]
}

export type ServiceRequest = {
  id: string
  serviceId: Service['id']
  requesterId: string
  createdAt: string
  item: string
  justification: string
  details?: Record<string, string>
}

export function validateRequest(item: string, justification: string) {
  const values = { item: item.trim(), justification: justification.trim() }
  const errors = {
    item: values.item.length > 0 && Array.from(values.item).length <= 120 ? '' : 'Enter 1 to 120 characters.',
    justification: values.justification.length > 0 && Array.from(values.justification).length <= 2000 ? '' : 'Enter 1 to 2,000 characters.',
  }
  return { values, errors }
}

export function isFieldRequired(field: Field, input: Record<string, unknown>) {
  return field.required || (field.requiredWhen && input[field.requiredWhen.field] === field.requiredWhen.value)
}

export function validateServiceFields(service: Service, input: Record<string, unknown>) {
  const values: Record<string, string> = {}
  const errors: Record<string, string> = {}

  for (const field of service.fields) {
    const raw = input[field.id]
    const value = typeof raw === 'string' ? raw.trim() : ''
    if (!value) {
      if (isFieldRequired(field, input)) errors[field.id] = 'This field is required.'
      continue
    }
    if (field.type === 'select' && !field.options.includes(value)) {
      errors[field.id] = 'Choose one of the listed options.'
      continue
    }
    if (field.type === 'date') {
      const date = new Date(`${value}T00:00:00Z`)
      if (!/^\d{4}-\d{2}-\d{2}$/.test(value) || !Number.isFinite(date.getTime()) || date.toISOString().slice(0, 10) !== value) {
        errors[field.id] = 'Enter a valid date.'
        continue
      }
    }
    if (Array.from(value).length > 120) {
      errors[field.id] = 'Enter no more than 120 characters.'
      continue
    }
    values[field.id] = value
  }

  return { values, errors }
}
