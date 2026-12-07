import { useEffect, useState } from 'react'
import { Check, Download, Music } from 'lucide-react'

import { downloadFile, exportFilename, playlistToCsv, playlistToText } from '@/lib/export'
import { Alert, AlertDescription, AlertTitle } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { Skeleton } from '@/components/ui/skeleton'

// The album cover from the Cover Art Archive. Shows a music note instead
// when the track has no cover or the image doesn't load.
function AlbumArt({ releaseMbid }) {
  const [failed, setFailed] = useState(false)

  if (!releaseMbid || failed) {
    return (
      <div className="grid size-14 shrink-0 place-items-center rounded-md bg-muted">
        <Music className="size-5 text-muted-foreground" aria-hidden="true" />
      </div>
    )
  }

  return (
    <img
      src={`https://coverartarchive.org/release/${releaseMbid}/front-250`}
      alt=""
      loading="lazy"
      onError={() => setFailed(true)}
      className="size-14 shrink-0 rounded-md bg-muted object-cover"
    />
  )
}

// A link that opens MusicBrainz in a new tab.
function MusicBrainzLink({ type, mbid, children, className }) {
  return (
    <a
      href={`https://musicbrainz.org/${type}/${mbid}`}
      target="_blank"
      rel="noreferrer"
      className={`hover:underline ${className ?? ''}`}
    >
      {children}
    </a>
  )
}

// One track: number, cover, song, artist, album and why it was picked.
function TrackRow({ track, number }) {
  return (
    <li className="flex items-start gap-3 p-3">
      <span className="w-6 shrink-0 pt-1 text-right text-sm text-muted-foreground tabular-nums">
        {number}
      </span>
      <AlbumArt releaseMbid={track.caa_release_mbid} />
      <div className="flex min-w-0 flex-col gap-0.5">
        <MusicBrainzLink type="recording" mbid={track.recording_mbid} className="font-medium">
          {track.recording_name}
        </MusicBrainzLink>
        <p className="truncate text-sm text-muted-foreground">
          <MusicBrainzLink type="artist" mbid={track.artist_mbid}>
            {track.artist_name}
          </MusicBrainzLink>
          {track.release_name && <> · {track.release_name}</>}
        </p>
        <p className="text-sm">{track.reason}</p>
      </div>
    </li>
  )
}

// Buttons to download the playlist as a CSV (for spreadsheets) or a text list.
function ExportButtons({ tracks }) {
  const name = exportFilename()
  return (
    <div className="flex gap-2">
      <Button
        variant="outline"
        size="sm"
        aria-label="Download CSV"
        onClick={() => downloadFile(`${name}.csv`, playlistToCsv(tracks), 'text/csv')}
      >
        <Download aria-hidden="true" /> CSV
      </Button>
      <Button
        variant="outline"
        size="sm"
        aria-label="Download text"
        onClick={() => downloadFile(`${name}.txt`, playlistToText(tracks), 'text/plain')}
      >
        <Download aria-hidden="true" /> Text
      </Button>
    </div>
  )
}

// Credits the music data, which the plan (and the data sources) ask for.
function DataCredits() {
  return (
    <p className="text-xs text-muted-foreground">
      Music data from{' '}
      <a href="https://musicbrainz.org" target="_blank" rel="noreferrer" className="underline underline-offset-2">
        MusicBrainz
      </a>{' '}
      and{' '}
      <a href="https://listenbrainz.org" target="_blank" rel="noreferrer" className="underline underline-offset-2">
        ListenBrainz
      </a>
      . Album covers from the{' '}
      <a href="https://coverartarchive.org" target="_blank" rel="noreferrer" className="underline underline-offset-2">
        Cover Art Archive
      </a>
      .
    </p>
  )
}

export function PlaylistView({ playlist }) {
  const { tracks } = playlist

  // The engine sends back no tracks when it can't find any of the artists.
  if (tracks.length === 0) {
    return (
      <Alert>
        <AlertTitle>We couldn&apos;t find those artists</AlertTitle>
        <AlertDescription>
          Check the spelling, or try different artists.
        </AlertDescription>
      </Alert>
    )
  }

  return (
    <section className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-col gap-1">
          <div className="flex items-baseline gap-3">
            <h2 className="text-xl font-semibold">Your playlist</h2>
            <span className="text-sm text-muted-foreground">
              {tracks.length} {tracks.length === 1 ? 'track' : 'tracks'}
            </span>
          </div>
          {/* The id is the share code the database made when it saved it. */}
          {playlist.id && (
            <p className="flex items-center gap-1 text-xs text-muted-foreground">
              <Check className="size-3.5" aria-hidden="true" />
              Saved as <span className="font-mono">{playlist.id}</span>
            </p>
          )}
        </div>
        <ExportButtons tracks={tracks} />
      </div>

      {/* Christopher's endpoint says when Gemini couldn't read the mood text. */}
      {playlist.parse_failed && (
        <Alert>
          <AlertTitle>We couldn&apos;t read your request</AlertTitle>
          <AlertDescription>
            So this playlist is based only on your artists.
          </AlertDescription>
        </Alert>
      )}

      {/* ...and which parts of the request we can't do yet. */}
      {playlist.unsupported?.length > 0 && (
        <Alert>
          <AlertTitle>We can&apos;t do this yet</AlertTitle>
          <AlertDescription>{playlist.unsupported.join(', ')}</AlertDescription>
        </Alert>
      )}

      {playlist.isSample && (
        <Alert>
          <AlertTitle>Sample playlist</AlertTitle>
          <AlertDescription>
            The playlist endpoint isn&apos;t built yet, so this is William&apos;s sample
            data. Only shows while developing.
          </AlertDescription>
        </Alert>
      )}

      <ol className="divide-y rounded-xl border">
        {tracks.map((track, index) => (
          <TrackRow key={track.recording_mbid} track={track} number={index + 1} />
        ))}
      </ol>

      <DataCredits />
    </section>
  )
}

// Counts the seconds since it appeared, so people can see it's still working.
function useSecondsSince() {
  const [seconds, setSeconds] = useState(0)
  useEffect(() => {
    const timer = setInterval(() => setSeconds((s) => s + 1), 1000)
    return () => clearInterval(timer)
  }, [])
  return seconds
}

// "Burial", "Burial and Four Tet", "Burial, Four Tet and Bonobo"
function joinNames(names) {
  if (names.length <= 1) return names.join('')
  return `${names.slice(0, -1).join(', ')} and ${names.at(-1)}`
}

// Shown while the playlist is being made. It usually takes under 30 seconds
// (less for artists it has seen before), so it says so, counts the seconds
// and shows grey placeholder rows.
export function PlaylistLoading({ artists = [] }) {
  const seconds = useSecondsSince()
  const message = artists.length
    ? `Finding artists similar to ${joinNames(artists)}…`
    : 'Reading your request and finding artists…'

  return (
    <section className="flex flex-col gap-4" aria-busy="true">
      <div className="flex flex-col gap-1" role="status">
        <p className="font-medium">{message}</p>
        <p className="text-sm text-muted-foreground">
          This usually takes under 30 seconds.{' '}
          <span className="tabular-nums">{seconds}s</span>
        </p>
      </div>
      <div className="divide-y rounded-xl border">
        {Array.from({ length: 6 }, (_, index) => (
          <div key={index} className="flex items-center gap-3 p-3">
            <Skeleton className="size-14 shrink-0 rounded-md" />
            <div className="flex flex-1 flex-col gap-2">
              <Skeleton className="h-4 w-1/2" />
              <Skeleton className="h-3 w-1/3" />
              <Skeleton className="h-3 w-2/3" />
            </div>
          </div>
        ))}
      </div>
    </section>
  )
}

// Picks the message to show for an error.
function errorMessage(error) {
  if (error.name === 'TimeoutError') {
    return 'This took too long. Please try again.'
  }
  // When the endpoint explains what went wrong (like "We couldn't find any
  // of those artists" or "Try again, or name an artist you like"), show
  // its own words.
  if (error.detail && error.detail !== 'Not Found') {
    return error.detail
  }
  return 'Something went wrong on our side. Please try again.'
}

// Shown when making the playlist failed. "Try again" only shows when trying
// again could help: not for 4xx errors, which are about what was asked.
export function PlaylistError({ error, onRetry }) {
  const aboutTheRequest = error.status >= 400 && error.status < 500
  return (
    <Alert variant="destructive">
      <AlertTitle>We couldn&apos;t make your playlist</AlertTitle>
      <AlertDescription className="flex flex-col items-start">
        <p>{errorMessage(error)}</p>
        {/* While developing, also show the technical error. */}
        {import.meta.env.DEV && (
          <p className="font-mono text-xs">
            {error.message}
            {/* No message from the backend usually means it isn't running. */}
            {!aboutTheRequest && !error.detail && '. Is the backend running (docker compose up)?'}
          </p>
        )}
        {!aboutTheRequest && (
          <Button variant="outline" size="sm" onClick={onRetry}>
            Try again
          </Button>
        )}
      </AlertDescription>
    </Alert>
  )
}
