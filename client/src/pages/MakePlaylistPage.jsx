import { useEffect, useRef, useState } from 'react'

import { createPlaylist } from '@/api'
import { PlaylistError, PlaylistLoading, PlaylistView } from '@/components/PlaylistView'
import { RequestForm } from '@/components/RequestForm'
import { Card, CardContent } from '@/components/ui/card'

// The main page: the form, then the playlist (or loading / error).
export function MakePlaylistPage() {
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
    <>
      <p className="-mt-6 text-muted-foreground">
        Name a few artists you like or describe a mood, choose how niche to go,
        and get a playlist of artists you probably haven&apos;t heard.
      </p>

      <Card>
        <CardContent>
          <RequestForm onSubmit={makePlaylist} busy={result.status === 'loading'} />
        </CardContent>
      </Card>

      <div ref={resultsRef} className="scroll-mt-6">
        {result.status === 'loading' && <PlaylistLoading artists={result.request.artists} />}
        {result.status === 'error' && (
          <PlaylistError error={result.error} onRetry={() => makePlaylist(result.request)} />
        )}
        {/* key makes each new playlist start with no ratings. */}
        {result.status === 'done' && (
          <PlaylistView key={result.playlist.id} playlist={result.playlist} editable />
        )}
      </div>
    </>
  )
}
