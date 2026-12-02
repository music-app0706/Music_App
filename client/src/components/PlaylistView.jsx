import { useState } from 'react'
import { Download, Music } from 'lucide-react'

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

export function PlaylistView({ playlist }) {
  const { tracks } = playlist

  return (
    <section className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-baseline gap-3">
          <h2 className="text-xl font-semibold">Your playlist</h2>
          <span className="text-sm text-muted-foreground">
            {tracks.length} {tracks.length === 1 ? 'track' : 'tracks'}
          </span>
        </div>
        <ExportButtons tracks={tracks} />
      </div>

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
    </section>
  )
}

// Grey placeholder rows while the playlist is being made.
export function PlaylistLoading() {
  return (
    <section className="flex flex-col gap-4" aria-busy="true" aria-label="Loading playlist">
      <Skeleton className="h-7 w-40" />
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

// Shown when making the playlist failed, with a button to try again.
export function PlaylistError({ error, onRetry }) {
  return (
    <Alert variant="destructive">
      <AlertTitle>We couldn&apos;t make your playlist</AlertTitle>
      <AlertDescription className="flex flex-col items-start">
        <p>Something went wrong on our side. Please try again.</p>
        {/* While developing, also show the technical error. */}
        {import.meta.env.DEV && (
          <p className="font-mono text-xs">
            {error.message}. Is the backend running (docker compose up)?
          </p>
        )}
        <Button variant="outline" size="sm" onClick={onRetry}>
          Try again
        </Button>
      </AlertDescription>
    </Alert>
  )
}
