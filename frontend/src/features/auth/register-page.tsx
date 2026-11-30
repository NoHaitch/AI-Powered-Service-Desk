import { useState, type FormEvent } from 'react'

import { ActionLink, PageHeading } from '@/app/ui'
import { Alert, AlertTitle } from '@/shared/components/ui/alert'
import { Button } from '@/shared/components/ui/button'
import { Card, CardContent } from '@/shared/components/ui/card'
import { Input } from '@/shared/components/ui/input'
import { Label } from '@/shared/components/ui/label'
import { Spinner } from '@/shared/components/ui/spinner'
import { ApiError, registerEmployee, registrationError } from './client'

export function RegisterPage() {
  const [failure, setFailure] = useState('')
  const [busy, setBusy] = useState(false)
  const [retryAt, setRetryAt] = useState(0)

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (busy || Date.now() < retryAt) return
    const data = new FormData(event.currentTarget)
    setBusy(true)
    setFailure('')
    try {
      await registerEmployee(
        String(data.get('email')),
        String(data.get('displayName')),
        String(data.get('password')),
      )
      window.location.replace('/login?registered=1')
    } catch (error) {
      if (error instanceof ApiError && error.retryAfter) {
        setRetryAt(Date.now() + error.retryAfter * 1000)
      }
      setFailure(registrationError(error))
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="mx-auto w-full max-w-md space-y-5 px-5 py-10">
      <PageHeading title="Create an account" description="Create an employee account to report and track IT incidents." />
      <Card>
        <CardContent>
          <form className="space-y-4" onSubmit={submit}>
            {failure && <Alert variant="destructive"><AlertTitle>{failure}</AlertTitle></Alert>}
            <div className="space-y-2">
              <Label htmlFor="displayName">Display name</Label>
              <Input id="displayName" name="displayName" autoComplete="nickname" maxLength={120} required />
            </div>
            <div className="space-y-2">
              <Label htmlFor="email">Email</Label>
              <Input id="email" name="email" type="email" autoComplete="email"
                autoCapitalize="none" maxLength={254} required />
            </div>
            <div className="space-y-2">
              <Label htmlFor="password">Password</Label>
              <Input id="password" name="password" type="password" autoComplete="new-password"
                minLength={12} maxLength={128} pattern="(?=.*[A-Z])(?=.*[0-9]).+" aria-describedby="register-password" required />
              <p id="register-password" className="text-xs text-muted-foreground">Use 12–128 characters, including an uppercase letter and a number.</p>
            </div>
            <Button className="w-full" type="submit" disabled={busy}>
              {busy && <Spinner aria-hidden="true" />} Create account
            </Button>
            <ActionLink href="/login" variant="ghost">Back to sign in</ActionLink>
          </form>
        </CardContent>
      </Card>
    </div>
  )
}
