import { useEffect, useState } from 'react'
import { errorMessage, protectedRead } from '@/features/auth/client'
import { Avatar, AvatarFallback, AvatarImage } from '@/shared/components/ui/avatar'
import { Spinner } from '@/shared/components/ui/spinner'

export function ProfileAvatar({ name, photo, large = false }: {
  name: string; photo?: string | null; large?: boolean
}) {
  const initials = name.trim().split(/\s+/).slice(0, 2).map((part) => Array.from(part)[0]).join('')
  return <Avatar size={large ? 'lg' : 'default'} className={large ? 'size-16' : 'size-7'} aria-hidden="true">
    {photo && <AvatarImage src={photo} alt="" />}
    <AvatarFallback className="bg-accent text-xs text-accent-foreground">{initials}</AvatarFallback>
  </Avatar>
}

type Person = { relation: 'requester' | 'assignee'; display_name: string; photo_url: string | null }

export function TicketPeople({ endpoint, actor }: { endpoint: string; actor: string }) {
  const [result, setResult] = useState<{ endpoint: string; actor: string; people?: Person[]; error?: string }>()
  useEffect(() => {
    const controller = new AbortController()
    void protectedRead<Person[]>(`${endpoint}/people`, actor, controller.signal).then(
      (people) => { if (!controller.signal.aborted) setResult({ endpoint, actor, people }) },
      (error: unknown) => { if (!controller.signal.aborted) setResult({ endpoint, actor, error: errorMessage(error) }) },
    )
    return () => controller.abort()
  }, [endpoint, actor])
  if (!result || result.endpoint !== endpoint || result.actor !== actor) {
    return <Spinner aria-label="Loading ticket people" />
  }
  if (result.error) return <p role="alert" className="text-sm text-destructive">{result.error}</p>
  const copy = navigator.language.split('-')[0] === 'id'
    ? { title: 'Orang', requester: 'Pemohon', assignee: 'Petugas' }
    : { title: 'People', requester: 'Requester', assignee: 'Assigned to' }

  return <section className="space-y-2">
    <h2 className="text-sm font-semibold">{copy.title}</h2>
    <ul className="flex flex-wrap gap-x-8 gap-y-3">
      {result.people?.map((person) => <li key={person.relation} className="flex items-center gap-2">
        <ProfileAvatar name={person.display_name} photo={person.photo_url} />
        <div className="min-w-0">
          <p className="text-xs text-muted-foreground">{copy[person.relation]}</p>
          <p className="break-words text-sm font-medium">{person.display_name}</p>
        </div>
      </li>)}
    </ul>
  </section>
}
