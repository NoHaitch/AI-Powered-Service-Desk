import { useState } from 'react'

import { PageHeading } from '@/app/ui'
import { ApiError, errorMessage, protectedMutationToken, roleLabels, signOut, type Identity } from '@/features/auth/client'
import { Alert, AlertTitle } from '@/shared/components/ui/alert'
import { Input } from '@/shared/components/ui/input'
import { Label } from '@/shared/components/ui/label'
import { ProfileAvatar } from './profile-avatar'
import { Button } from '@/shared/components/ui/button'
import { Card, CardContent, CardHeader } from '@/shared/components/ui/card'

export function LiveProfile({ identity }: { identity: Identity }) {
  const [busy, setBusy] = useState(false)
  const [failure, setFailure] = useState('')

  const [photoBusy, setPhotoBusy] = useState(false)
  const [photoError, setPhotoError] = useState('')
  const text = navigator.language.split('-')[0] === 'id' ? {
    title: 'Foto profil', upload: 'Unggah foto', remove: 'Hapus foto',
    help: 'JPEG atau PNG, maksimal 2 MiB. Foto akan dipotong menjadi persegi.',
    invalid: 'Pilih gambar JPEG atau PNG yang valid dengan ukuran maksimal 2 MiB.',
  } : {
    title: 'Profile photo', upload: 'Upload photo', remove: 'Remove photo',
    help: 'JPEG or PNG, up to 2 MiB. Photos are cropped to a square.',
    invalid: 'Choose a valid JPEG or PNG image up to 2 MiB.',
  }

  async function updatePhoto(file?: File) {
    if (photoBusy) return
    setPhotoError('')
    if (file && (!['image/jpeg', 'image/png'].includes(file.type) || !file.size || file.size > 2 * 1024 * 1024)) {
      setPhotoError(text.invalid)
      return
    }
    setPhotoBusy(true)
    try {
      const token = await protectedMutationToken(identity.id)
      const response = await fetch('/api/v1/profile/avatar', {
        method: file ? 'PUT' : 'DELETE',
        headers: { 'X-CSRF-Token': token, ...(file ? { 'Content-Type': file.type } : {}) },
        credentials: 'same-origin', redirect: 'error', cache: 'no-store', body: file,
      })
      if (!response.ok) throw new ApiError(response.status)
      window.location.reload()
    } catch (error) {
      setPhotoError(error instanceof ApiError && [413, 415, 422].includes(error.status) ? text.invalid : errorMessage(error))
      setPhotoBusy(false)
    }
  }

  async function logout() {
    if (busy) return
    setBusy(true)
    setFailure('')
    try {
      await signOut()
      window.location.replace('/login')
    } catch (error) {
      setFailure(errorMessage(error))
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="mx-auto w-full max-w-3xl space-y-5">
      <PageHeading title="Profile & preferences" description="Review your account and manage this browser session." />
      <Card>
        <CardHeader><h2 className="text-lg font-semibold">{text.title}</h2></CardHeader>
        <CardContent className="flex flex-wrap items-start gap-4">
          <ProfileAvatar name={identity.display_name} photo="/api/v1/profile/avatar" large />
          <div className="min-w-0 flex-1 space-y-2">
            <Label htmlFor="profile-photo">{text.upload}</Label>
            <Input id="profile-photo" type="file" accept="image/jpeg,image/png" disabled={photoBusy}
              aria-describedby="profile-photo-help" onChange={(event) => {
                const file = event.currentTarget.files?.[0]
                event.currentTarget.value = ''
                if (file) void updatePhoto(file)
              }} />
            <p id="profile-photo-help" className="text-sm text-muted-foreground">{text.help}</p>
            {photoError && <Alert variant="destructive"><AlertTitle>{photoError}</AlertTitle></Alert>}
            <Button variant="outline" size="sm" disabled={photoBusy} onClick={() => void updatePhoto()}>{text.remove}</Button>
          </div>
        </CardContent>
      </Card>
      <Card>
        <CardHeader><h2 className="text-lg font-semibold">Account</h2></CardHeader>
        <CardContent>
          <dl className="grid gap-4 sm:grid-cols-2">
            <div><dt className="text-sm text-muted-foreground">Display name</dt><dd>{identity.display_name}</dd></div>
            <div><dt className="text-sm text-muted-foreground">Roles</dt>
              <dd>{identity.roles.map((role) => roleLabels[role]).join(', ') || 'No assigned roles'}</dd></div>
          </dl>
        </CardContent>
      </Card>
      <Card>
        <CardHeader><h2 className="text-lg font-semibold">Appearance</h2></CardHeader>
        <CardContent><p className="text-sm text-muted-foreground">Appearance starts with your system theme. The theme button in the header changes it for this browser.</p></CardContent>
      </Card>
      <Card>
        <CardHeader><h2 className="text-lg font-semibold">Session security</h2></CardHeader>
        <CardContent className="space-y-3">
          <p className="text-sm text-muted-foreground">Sign out to end this browser session.</p>
          {failure && <Alert variant="destructive"><AlertTitle>{failure}</AlertTitle></Alert>}
          <Button variant="outline" onClick={() => void logout()} disabled={busy}>Sign out</Button>
        </CardContent>
      </Card>
    </div>
  )
}
