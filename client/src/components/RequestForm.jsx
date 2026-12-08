import { useEffect, useRef, useState } from 'react'
import { ChevronDown, X } from 'lucide-react'

import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Slider } from '@/components/ui/slider'
import { Textarea } from '@/components/ui/textarea'

// William's engine uses up to 5 seed artists.
export const MAX_ARTISTS = 5
// The endpoint accepts up to 300 characters of mood text.
const MAX_REQUEST_LENGTH = 300
// The same limits as the endpoint (PlaylistRequest in server/app/api/playlist.py).
const MAX_USERNAME_LENGTH = 64
const MAX_SONGS = 50
const MAX_SONG_LENGTH = 200

// The pasted-songs box as one song per line, without blank lines.
// Matches song_lines() on the server.
function songLines(text) {
  return text
    .split(/\r?\n/)
    .map((line) => line.trim())
    .filter(Boolean)
}

// What's wrong with the pasted songs, or null if they're fine.
function songsProblem(text) {
  const lines = songLines(text)
  if (lines.length > MAX_SONGS) return `Paste up to ${MAX_SONGS} songs.`
  if (lines.some((line) => line.length > MAX_SONG_LENGTH)) {
    return `Each song can be up to ${MAX_SONG_LENGTH} characters.`
  }
  return null
}

// Adds the names in `text` (split by commas) to the list.
// Skips blanks, repeats and anything past the limit.
function addNames(list, text) {
  const next = [...list]
  for (const raw of text.split(',')) {
    const name = raw.trim()
    const repeat = next.some((item) => item.toLowerCase() === name.toLowerCase())
    if (name && !repeat && next.length < MAX_ARTISTS) {
      next.push(name)
    }
  }
  return next
}

// The artist box. Each artist shows as a tag you can remove.
// Press Enter or type a comma to add the artist you're typing.
function ArtistInput({ artists, setArtists, draft, setDraft }) {
  const full = artists.length >= MAX_ARTISTS

  function handleChange(event) {
    const value = event.target.value
    if (value.includes(',')) {
      // Add everything before the last comma, keep typing the rest.
      const lastComma = value.lastIndexOf(',')
      setArtists(addNames(artists, value.slice(0, lastComma)))
      setDraft(value.slice(lastComma + 1).trimStart())
    } else {
      setDraft(value)
    }
  }

  function handleKeyDown(event) {
    if (event.key === 'Enter' && draft.trim()) {
      // Add the artist instead of submitting the form.
      event.preventDefault()
      setArtists(addNames(artists, draft))
      setDraft('')
    } else if (event.key === 'Backspace' && !draft && artists.length) {
      setArtists(artists.slice(0, -1))
    }
  }

  function handleBlur() {
    if (draft.trim()) {
      setArtists(addNames(artists, draft))
      setDraft('')
    }
  }

  return (
    <div className="flex min-h-9 flex-wrap items-center gap-1.5 rounded-md border border-input bg-transparent px-2 py-1.5 shadow-xs focus-within:border-ring focus-within:ring-3 focus-within:ring-ring/50 dark:bg-input/30">
      {artists.map((name) => (
        <Badge key={name} variant="secondary" className="gap-1 pr-1">
          {name}
          <button
            type="button"
            onClick={() => setArtists(artists.filter((item) => item !== name))}
            aria-label={`Remove ${name}`}
            className="rounded-sm opacity-60 hover:opacity-100"
          >
            <X className="size-3" aria-hidden="true" />
          </button>
        </Badge>
      ))}
      <input
        id="artists"
        value={draft}
        onChange={handleChange}
        onKeyDown={handleKeyDown}
        onBlur={handleBlur}
        disabled={full}
        autoComplete="off"
        placeholder={
          full
            ? `That's ${MAX_ARTISTS}, the most you can add`
            : artists.length
              ? 'Add another artist'
              : 'Type an artist, then press Enter'
        }
        className="min-w-40 flex-1 bg-transparent py-0.5 text-sm outline-none placeholder:text-muted-foreground disabled:cursor-not-allowed"
      />
    </div>
  )
}

// A 0-to-1 slider with a label above it and a word at each end.
function LabeledSlider({ id, label, low, high, value, onChange, hint }) {
  return (
    <div className="flex flex-col gap-3">
      <Label id={id}>{label}</Label>
      {hint && <p className="-mt-2 text-xs text-muted-foreground">{hint}</p>}
      <Slider
        aria-labelledby={id}
        min={0}
        max={1}
        step={0.1}
        value={[value]}
        onValueChange={([next]) => onChange(next)}
      />
      <div className="flex justify-between text-xs text-muted-foreground">
        <span>{low}</span>
        <span>{high}</span>
      </div>
    </div>
  )
}

// The form: artists you like, what you're in the mood for, and how niche
// to go, plus (under "More ways to share your taste") a ListenBrainz
// username, pasted songs and the "New to me" slider. Any one of artists,
// mood text, username or songs is enough.
//
// example fills the form in (artists and mood text), for the "Try an example"
// buttons. The button then gets focus, so the next step is clear.
export function RequestForm({ onSubmit, busy, example }) {
  const [artists, setArtists] = useState(example?.artists ?? [])
  const [draft, setDraft] = useState('')
  const [text, setText] = useState(example?.request ?? '')
  const submitRef = useRef(null)

  useEffect(() => {
    if (example) submitRef.current?.focus()
  }, [example])
  const [niche, setNiche] = useState(0.5)
  const [showMore, setShowMore] = useState(false)
  const [username, setUsername] = useState('')
  const [songs, setSongs] = useState('')
  const [newToMe, setNewToMe] = useState(0)

  // Count what's being typed too, so people don't have to press Enter first.
  const allArtists = addNames(artists, draft)
  const songCount = songLines(songs).length
  const songsError = songsProblem(songs)
  const hasHistory = username.trim() !== '' || songCount > 0
  const hasInput = allArtists.length > 0 || text.trim() !== '' || hasHistory
  const canSubmit = hasInput && !songsError && !busy
  // How many of the extra fields are filled, shown when the section is closed.
  const extrasFilled = (username.trim() ? 1 : 0) + (songCount ? 1 : 0)

  function handleSubmit(event) {
    event.preventDefault()
    if (!canSubmit) return
    setArtists(allArtists)
    setDraft('')
    // Matches PlaylistRequest in server/app/api/playlist.py.
    onSubmit({
      artists: allArtists,
      request: text.trim(),
      niche,
      listenbrainz_username: username.trim(),
      songs,
      // "New to me" only does something with a username or songs.
      new_to_me: hasHistory ? newToMe : 0,
    })
  }

  return (
    <form onSubmit={handleSubmit} className="flex flex-col gap-6">
      <div className="flex flex-col gap-2">
        <Label htmlFor="artists">Artists you like</Label>
        <ArtistInput
          artists={artists}
          setArtists={setArtists}
          draft={draft}
          setDraft={setDraft}
        />
        <p className="text-xs text-muted-foreground">
          Up to {MAX_ARTISTS} artists. {artists.length} of {MAX_ARTISTS} added.
        </p>
      </div>

      <div className="flex flex-col gap-2">
        <Label htmlFor="request-text">What are you in the mood for?</Label>
        <Textarea
          id="request-text"
          placeholder="Dreamy stuff for a rainy night, nothing too famous"
          rows={2}
          maxLength={MAX_REQUEST_LENGTH}
          value={text}
          onChange={(event) => setText(event.target.value)}
          aria-describedby="request-hint"
        />
        <p id="request-hint" className="flex justify-between gap-4 text-xs text-muted-foreground">
          <span>Name artists, describe a mood, or both.</span>
          {/* Only show the count once it's getting close to the limit. */}
          {text.length > MAX_REQUEST_LENGTH - 50 && (
            <span className="tabular-nums">
              {text.length}/{MAX_REQUEST_LENGTH}
            </span>
          )}
        </p>
      </div>

      {/* Extra ways to give your taste, hidden until asked for so the form
          stays simple. What's typed here is kept (and sent) when it's closed. */}
      <div className="flex flex-col gap-4">
        <Button
          type="button"
          variant="ghost"
          size="sm"
          className="self-start px-0 hover:bg-transparent aria-expanded:bg-transparent"
          aria-expanded={showMore}
          aria-controls="more-taste"
          onClick={() => setShowMore(!showMore)}
        >
          <ChevronDown
            aria-hidden="true"
            className={`transition-transform ${showMore ? 'rotate-180' : ''}`}
          />
          More ways to share your taste
          {!showMore && extrasFilled > 0 && (
            <span className="text-muted-foreground">({extrasFilled} added)</span>
          )}
        </Button>

        <div id="more-taste" hidden={!showMore} className="flex flex-col gap-6">
          <div className="flex flex-col gap-2">
            <Label htmlFor="listenbrainz-username">Your ListenBrainz username</Label>
            <Input
              id="listenbrainz-username"
              placeholder="Optional"
              autoComplete="off"
              spellCheck={false}
              maxLength={MAX_USERNAME_LENGTH}
              value={username}
              onChange={(event) => setUsername(event.target.value)}
              aria-describedby="username-hint"
            />
            <p id="username-hint" className="text-xs text-muted-foreground">
              We&apos;ll use what you listen to on{' '}
              <a
                href="https://listenbrainz.org"
                target="_blank"
                rel="noreferrer"
                className="underline underline-offset-2"
              >
                ListenBrainz
              </a>
              .
            </p>
          </div>

          <div className="flex flex-col gap-2">
            <Label htmlFor="songs">Paste songs you like</Label>
            <Textarea
              id="songs"
              placeholder={'One per line, like:\nBurial - Archangel\nFour Tet - Baby'}
              rows={4}
              value={songs}
              onChange={(event) => setSongs(event.target.value)}
              aria-invalid={songsError ? true : undefined}
              aria-describedby="songs-hint"
            />
            <p
              id="songs-hint"
              className={`text-xs ${songsError ? 'text-destructive' : 'text-muted-foreground'}`}
            >
              {songsError ?? `Up to ${MAX_SONGS} songs. ${songCount} of ${MAX_SONGS} added.`}
            </p>
          </div>

          {/* "New to me" uses the username or songs, so it only shows then. */}
          {hasHistory && (
            <LabeledSlider
              id="new-to-me-label"
              label="New to me"
              hint="Leave out artists you already listen to."
              low="Ones I know are fine"
              high="Only new to me"
              value={newToMe}
              onChange={setNewToMe}
            />
          )}
        </div>
      </div>

      <LabeledSlider
        id="niche-label"
        label="How niche?"
        low="Some popular is fine"
        high="Only niche"
        value={niche}
        onChange={setNiche}
      />

      <Button ref={submitRef} type="submit" size="lg" disabled={!canSubmit}>
        {busy ? 'Making your playlist…' : 'Make my playlist'}
      </Button>
    </form>
  )
}
