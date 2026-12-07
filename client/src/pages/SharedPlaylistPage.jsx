import { useEffect, useState } from 'react'

import { getPlaylist } from '@/api'
import { PlaylistView, TrackSkeletons } from '@/components/PlaylistView'
import { errorMessage, joinNames } from '@/lib/format'
import { Alert, AlertDescription, AlertTitle } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'

// "Dec 7, 2026"
function formatDate(isoDate) {
  return new Date(isoDate).toLocaleDateString(undefined, {
    month: 'short',
    day: 'numeric',
    year: 'numeric',
  })
}

// "Made from Burial and Four Tet · "late night" · Dec 7, 2026"
// made_from is artists, or genres for a playlist made without artists.
function MadeFrom({ playlist }) {
  const parts = []
  if (playlist.made_from.length) parts.push(`Made from ${joinNames(playlist.made_from)}`)
  if (playlist.request) parts.push(`“${playlist.request}”`)
  parts.push(formatDate(playlist.created_at))
  return <p className="-mt-6 text-muted-foreground">{parts.join(' · ')}</p>
}

function MakeYourOwnButton() {
  return (
    <Button asChild size="lg" className="self-start">
      <a href="/">Make your own playlist</a>
    </Button>
  )
}

// The page for a share link (/p/<code>): someone's saved playlist, read-only.
export function SharedPlaylistPage({ playlistId }) {
  // status is "loading", "done" or "error".
  const [result, setResult] = useState({ status: 'loading' })

  useEffect(() => {
    // Ignore the answer if the page has moved on by the time it arrives.
    let current = true
    getPlaylist(playlistId)
      .then((playlist) => current && setResult({ status: 'done', playlist }))
      .catch((error) => current && setResult({ status: 'error', error }))
    return () => {
      current = false
    }
  }, [playlistId])

  if (result.status === 'loading') {
    return (
      <section className="flex flex-col gap-4" aria-busy="true" aria-label="Loading playlist">
        <TrackSkeletons />
      </section>
    )
  }

  if (result.status === 'error') {
    const notFound = result.error.status === 404
    return (
      <>
        <Alert variant={notFound ? 'default' : 'destructive'}>
          <AlertTitle>
            {notFound ? 'We couldn’t find that playlist' : 'We couldn’t load that playlist'}
          </AlertTitle>
          <AlertDescription>
            {notFound
              ? 'The link might be mistyped, or the playlist was removed.'
              : errorMessage(result.error)}
          </AlertDescription>
        </Alert>
        <MakeYourOwnButton />
      </>
    )
  }

  return (
    <>
      <MadeFrom playlist={result.playlist} />
      <PlaylistView playlist={result.playlist} title="Shared playlist" />
      <MakeYourOwnButton />
    </>
  )
}
