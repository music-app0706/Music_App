import { useEffect, useRef, useState } from 'react'

import { createPlaylist } from '@/api'
import { PlaylistError, PlaylistLoading, PlaylistView } from '@/components/PlaylistView'
import { RequestForm } from '@/components/RequestForm'
import { ThemeToggle } from '@/components/ThemeToggle'
import { Card, CardContent } from '@/components/ui/card'

export default function App() {
  // status is "idle" (nothing asked yet), "loading", "done" or "error".
  // request is what was sent, so "Try again" can send it again.
  const [result, setResult] = useState({ status: 'idle' })
  const resultsRef = useRef(null)

  async function makePlaylist(request) {
    setResult({ status: 'loading', request })
    try {
      const playlist = await createPlaylist(request)
      setResult({ status: 'done', request, playlist })
    } catch (error) {
      setResult({ status: 'error', request, error })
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
      <header className="flex items-start justify-between gap-4">
        <div className="flex flex-col gap-2">
          <h1 className="text-3xl font-semibold tracking-tight">SideStream</h1>
          <p className="text-muted-foreground">
            Name a few artists you like or describe a mood, choose how niche
            to go, and get a playlist of artists you probably haven&apos;t heard.
          </p>
        </div>
        <ThemeToggle />
      </header>

      <Card>
        <CardContent>
          <RequestForm onSubmit={makePlaylist} busy={result.status === 'loading'} />
        </CardContent>
      </Card>

      <div ref={resultsRef} className="scroll-mt-6">
        {result.status === 'loading' && (
          <PlaylistLoading artists={result.request.artists} />
        )}
        {result.status === 'error' && (
          <PlaylistError
            error={result.error}
            onRetry={() => makePlaylist(result.request)}
          />
        )}
        {result.status === 'done' && <PlaylistView playlist={result.playlist} />}
      </div>
    </main>
  )
}
