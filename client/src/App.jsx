import { useEffect, useState } from 'react'

import { apiGet } from '@/api'
import { Badge } from '@/components/ui/badge'
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from '@/components/ui/card'

// Checks whether the backend is reachable by calling /health.
// Returns "checking", "connected" or "offline".
function useApiStatus() {
  const [status, setStatus] = useState('checking')

  useEffect(() => {
    apiGet('/health')
      .then((data) => setStatus(data.status === 'ok' ? 'connected' : 'offline'))
      .catch(() => setStatus('offline'))
  }, [])

  return status
}

const STATUS_LABELS = {
  checking: { text: 'Checking…', variant: 'secondary' },
  connected: { text: 'Connected', variant: 'default' },
  offline: { text: 'Not reachable', variant: 'destructive' },
}

export default function App() {
  const status = useApiStatus()
  const label = STATUS_LABELS[status]

  return (
    <main className="mx-auto flex min-h-svh max-w-2xl flex-col gap-6 px-4 py-12">
      <header className="flex flex-col gap-2">
        <h1 className="text-3xl font-semibold tracking-tight">Music App</h1>
        <p className="text-muted-foreground">
          Tell us what you like and what you&apos;re in the mood for, and get a
          playlist of artists you haven&apos;t heard yet.
        </p>
      </header>

      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            API <Badge variant={label.variant}>{label.text}</Badge>
          </CardTitle>
          <CardDescription>
            {status === 'offline'
              ? 'Start the backend with "docker compose up" from the project folder.'
              : 'The website can reach the backend.'}
          </CardDescription>
        </CardHeader>
        <CardContent className="text-sm text-muted-foreground">
          The playlist page comes next.
        </CardContent>
      </Card>
    </main>
  )
}
