import { useEffect, useRef, useState } from 'react'

import { createPlaylist } from '@/api'
import { PlaylistError, PlaylistLoading, PlaylistView } from '@/components/PlaylistView'
import { RequestForm } from '@/components/RequestForm'
import { Card, CardContent } from '@/components/ui/card'

export default function App() {
  // status is "idle" (nothing asked yet), "loading", "done" or "error".
  const [result, setResult] = useState({ status: 'idle' })
  const lastRequest = useRef(null)
  const resultsRef = useRef(null)

  async function makePlaylist(request) {
    lastRequest.current = request
    setResult({ status: 'loading' })
    try {
      const playlist = await createPlaylist(request)
      setResult({ status: 'done', playlist })
    } catch (error) {
      setResult({ status: 'error', error })
    }
  }

  // Scroll down to the results when a new playlist starts loading,
  // so people on phones see it without scrolling themselves.
  useEffect(() => {
    if (result.status === 'loading') {
      resultsRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' })
    }
  }, [result.status])

  return (
    <main className="mx-auto flex min-h-svh max-w-2xl flex-col gap-8 px-4 py-12">
      <header className="flex flex-col gap-2">
        <h1 className="text-3xl font-semibold tracking-tight">Music App</h1>
        <p className="text-muted-foreground">
          Tell us what you like and what you&apos;re in the mood for, and get a
          playlist of artists you haven&apos;t heard yet.
        </p>
      </header>

      <Card>
        <CardContent>
          <RequestForm onSubmit={makePlaylist} busy={result.status === 'loading'} />
        </CardContent>
      </Card>

      <div ref={resultsRef} className="scroll-mt-6">
        {result.status === 'loading' && <PlaylistLoading />}
        {result.status === 'error' && (
          <PlaylistError
            error={result.error}
            onRetry={() => makePlaylist(lastRequest.current)}
          />
        )}
        {result.status === 'done' && <PlaylistView playlist={result.playlist} />}
      </div>
    </main>
  )
}
