import { useEffect, useState } from 'react'
import { Check, Download, Link, Music, ThumbsDown, ThumbsUp } from 'lucide-react'

import { rateTrack } from '@/api'
import { downloadFile, exportFilename, playlistToCsv, playlistToText } from '@/lib/export'
import { errorMessage, evidenceParts, joinNames, shareUrl } from '@/lib/format'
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

// The 👍 and 👎 buttons on one track. Clicking the one that's already on
// turns it off again.
function ThumbButtons({ track, rating, onRate }) {
  const name = track.recording_name
  return (
    <div className="flex shrink-0 gap-0.5">
      <Button
        variant="ghost"
        size="icon-sm"
        aria-label={`Thumbs up for ${name}`}
        aria-pressed={rating === true}
        onClick={() => onRate(track, true)}
        className={rating === true ? 'text-primary' : 'text-muted-foreground'}
      >
        <ThumbsUp fill={rating === true ? 'currentColor' : 'none'} aria-hidden="true" />
      </Button>
      <Button
        variant="ghost"
        size="icon-sm"
        aria-label={`Thumbs down for ${name}`}
        aria-pressed={rating === false}
        onClick={() => onRate(track, false)}
        className={rating === false ? 'text-primary' : 'text-muted-foreground'}
      >
        <ThumbsDown fill={rating === false ? 'currentColor' : 'none'} aria-hidden="true" />
      </Button>
    </div>
  )
}

// The facts behind a pick, under its reason, like
// "6th closest match · 73.7K listeners · fits your mood".
function Evidence({ evidence }) {
  const parts = evidenceParts(evidence)
  if (!parts.length) return null
  // Each piece stays on one line ("112K listeners" never splits); on narrow
  // screens the line wraps between pieces instead.
  return (
    <p className="text-xs text-muted-foreground">
      {parts.map((part, index) => (
        <span key={part}>
          {index > 0 && ' · '}
          <span className="whitespace-nowrap">{part}</span>
        </span>
      ))}
    </p>
  )
}

// One track: number, cover, song, artist, album and why it was picked.
// With onRate, it also has 👍/👎 buttons. Thumbs-down tracks are faded.
function TrackRow({ track, number, rating, onRate }) {
  return (
    <li className={`flex items-start gap-3 p-3 ${rating === false ? 'opacity-50' : ''}`}>
      <span className="w-6 shrink-0 pt-1 text-right text-sm text-muted-foreground tabular-nums">
        {number}
      </span>
      <AlbumArt releaseMbid={track.caa_release_mbid} />
      <div className="flex min-w-0 flex-1 flex-col gap-0.5">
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
        <Evidence evidence={track.evidence} />
      </div>
      {onRate && <ThumbButtons track={track} rating={rating} onRate={onRate} />}
    </li>
  )
}

// Buttons to download the playlist as a CSV (for spreadsheets) or a text list.
function ExportButtons({ tracks }) {
  const name = exportFilename()
  return (
    <>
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
    </>
  )
}

// Copies the share link. If the browser won't let us copy, it shows the
// link so people can copy it themselves.
function CopyLinkButton({ playlistId }) {
  const [state, setState] = useState('idle') // "idle", "copied" or "failed"

  async function copy() {
    try {
      await navigator.clipboard.writeText(shareUrl(playlistId))
      setState('copied')
      setTimeout(() => setState('idle'), 2000)
    } catch {
      setState('failed')
    }
  }

  return (
    <>
      <Button variant="outline" size="sm" onClick={copy}>
        {state === 'copied' ? <Check aria-hidden="true" /> : <Link aria-hidden="true" />}
        {state === 'copied' ? 'Copied' : 'Copy link'}
      </Button>
      {state === 'failed' && (
        <p className="w-full text-xs text-muted-foreground">
          Copy this link: <span className="font-mono select-all">{shareUrl(playlistId)}</span>
        </p>
      )}
    </>
  )
}

// Credits the music data, which the plan (and the data sources) ask for.
export function DataCredits() {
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

// Thumbs up/down for one playlist. Each click shows straight away and is
// saved in the background. If saving fails, the click is undone.
function useRatings(playlistId, initial) {
  const [ratings, setRatings] = useState(initial ?? {})
  const [failed, setFailed] = useState(false)

  async function rate(track, thumbsUp) {
    const mbid = track.recording_mbid
    const before = ratings[mbid]
    // Clicking the thumb that's already on turns it off.
    const next = before === thumbsUp ? undefined : thumbsUp
    setFailed(false)
    setRatings((current) => withRating(current, mbid, next))
    try {
      await rateTrack(playlistId, mbid, next ?? null)
    } catch {
      setRatings((current) => withRating(current, mbid, before))
      setFailed(true)
    }
  }

  return { ratings, rate, failed }
}

// A copy of ratings with one song set (or removed when value is undefined).
function withRating(ratings, mbid, value) {
  const copy = { ...ratings }
  if (value === undefined) delete copy[mbid]
  else copy[mbid] = value
  return copy
}

// Thumbs-down songs move to the bottom. Everything else keeps its order.
function thumbsDownLast(tracks, ratings) {
  return [...tracks].sort(
    (a, b) => (ratings[a.recording_mbid] === false) - (ratings[b.recording_mbid] === false),
  )
}

// A playlist. With editable, people can rate songs and copy the share link.
// Without it (shared links), it's read-only.
export function PlaylistView({ playlist, editable = false, title = 'Your playlist' }) {
  const { tracks } = playlist
  // Rating and sharing need the saved playlist's id (the sample has none).
  const canRate = editable && Boolean(playlist.id)
  const { ratings, rate, failed } = useRatings(playlist.id, playlist.ratings)
  const shown = canRate ? thumbsDownLast(tracks, ratings) : tracks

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
            <h2 className="text-xl font-semibold">{title}</h2>
            <span className="text-sm text-muted-foreground">
              {tracks.length} {tracks.length === 1 ? 'track' : 'tracks'}
            </span>
          </div>
          {/* The id is the share code the database made when it saved it. */}
          {editable && playlist.id && (
            <p className="flex items-center gap-1 text-xs text-muted-foreground">
              <Check className="size-3.5" aria-hidden="true" />
              Saved as <span className="font-mono">{playlist.id}</span>
            </p>
          )}
        </div>
        <div className="flex flex-wrap gap-2">
          {canRate && <CopyLinkButton playlistId={playlist.id} />}
          <ExportButtons tracks={shown} />
        </div>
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
            The playlist endpoint isn&apos;t running, so this is William&apos;s sample
            data. Only shows while developing.
          </AlertDescription>
        </Alert>
      )}

      {canRate && (
        <p className="text-xs text-muted-foreground">
          Rate songs with 👍 and 👎. Thumbs-down songs move to the bottom.
        </p>
      )}

      {failed && (
        <p role="alert" className="text-sm text-destructive">
          We couldn&apos;t save that rating. Please try again.
        </p>
      )}

      <ol className="divide-y rounded-xl border">
        {shown.map((track, index) => (
          <TrackRow
            key={track.recording_mbid}
            track={track}
            number={index + 1}
            // Read-only pages (shared links) show the playlist without ratings.
            rating={canRate ? ratings[track.recording_mbid] : undefined}
            onRate={canRate ? rate : undefined}
          />
        ))}
      </ol>

      <DataCredits />
    </section>
  )
}

// Grey placeholder rows while tracks load.
export function TrackSkeletons({ count = 6 }) {
  return (
    <div className="divide-y rounded-xl border">
      {Array.from({ length: count }, (_, index) => (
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

// When the loading message changes to "Taking longer than usual".
const SLOW_AFTER_SECONDS = 30

// Shown while the playlist is being made. It usually takes under 30 seconds
// (less for artists it has seen before), so it says so, counts the seconds
// and shows grey placeholder rows.
export function PlaylistLoading({ request = {} }) {
  const seconds = useSecondsSince()
  return <LoadingRows seconds={seconds} message={loadingMessage(request)} />
}

// Says what's happening, based on what was sent.
function loadingMessage({ artists = [], listenbrainz_username: username, songs }) {
  if (artists.length) return `Finding artists similar to ${joinNames(artists)}…`
  if (username) return `Looking at what ${username} listens to…`
  if (songs?.trim()) return 'Finding artists from your songs…'
  return 'Reading your request and finding artists…'
}

// The status line and grey placeholder rows.
function LoadingRows({ seconds, message }) {
  return (
    <section className="flex flex-col gap-4" aria-busy="true">
      <div className="flex flex-col gap-1" role="status">
        <p className="font-medium">{message}</p>
        <p className="text-sm text-muted-foreground">
          {/* After 30 seconds, say why it's slow, so it doesn't look stuck. */}
          {seconds < SLOW_AFTER_SECONDS
            ? 'This usually takes under 30 seconds.'
            : 'Taking longer than usual. Right after the app restarts, it can take a couple of minutes.'}{' '}
          <span className="tabular-nums">{seconds}s</span>
        </p>
      </div>
      <TrackSkeletons />
    </section>
  )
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
