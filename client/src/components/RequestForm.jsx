import { useState } from 'react'
import { X } from 'lucide-react'

import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Label } from '@/components/ui/label'
import { Slider } from '@/components/ui/slider'
import { Textarea } from '@/components/ui/textarea'

// William's engine uses up to 5 seed artists.
export const MAX_ARTISTS = 5
// The endpoint accepts up to 300 characters of mood text.
const MAX_REQUEST_LENGTH = 300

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

// The form: artists you like, what you're in the mood for, and how niche
// to go. You need at least one artist or some mood text (or both).
export function RequestForm({ onSubmit, busy }) {
  const [artists, setArtists] = useState([])
  const [draft, setDraft] = useState('')
  const [text, setText] = useState('')
  const [niche, setNiche] = useState(0.5)

  // Count what's being typed too, so people don't have to press Enter first.
  const allArtists = addNames(artists, draft)
  const canSubmit = (allArtists.length > 0 || text.trim() !== '') && !busy

  function handleSubmit(event) {
    event.preventDefault()
    if (!canSubmit) return
    setArtists(allArtists)
    setDraft('')
    // Matches PlaylistRequest in server/app/api/playlist.py.
    onSubmit({ artists: allArtists, request: text.trim(), niche })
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

      <div className="flex flex-col gap-3">
        <Label id="niche-label">How niche?</Label>
        <Slider
          aria-labelledby="niche-label"
          min={0}
          max={1}
          step={0.1}
          value={[niche]}
          onValueChange={([next]) => setNiche(next)}
        />
        <div className="flex justify-between text-xs text-muted-foreground">
          <span>Some popular is fine</span>
          <span>Only niche</span>
        </div>
      </div>

      <Button type="submit" size="lg" disabled={!canSubmit}>
        {busy ? 'Making your playlist…' : 'Make my playlist'}
      </Button>
    </form>
  )
}
