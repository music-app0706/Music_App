import { useState } from 'react'

import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Slider } from '@/components/ui/slider'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs'
import { Textarea } from '@/components/ui/textarea'

// Splits text into a list, one item per line (and per comma, if asked).
function toList(text, { commas = false } = {}) {
  const separator = commas ? /[\n,]/ : /\n/
  return text
    .split(separator)
    .map((item) => item.trim())
    .filter(Boolean)
}

// Turns what's in the form into what we send to the backend.
// The exact shape is a proposal until the endpoint is in the OpenAPI schema.
function buildRequest({ tasteType, artists, songs, username, text, niche, newToMe }) {
  let taste
  if (tasteType === 'artists') {
    taste = { type: 'artists', artists: toList(artists, { commas: true }) }
  } else if (tasteType === 'songs') {
    taste = { type: 'songs', songs: toList(songs) }
  } else {
    taste = { type: tasteType, username: username.trim() }
  }
  return { taste, request: text.trim(), niche, new_to_me: newToMe }
}

// One slider with a label above it and a word at each end.
function DiscoverySlider({ id, label, low, high, value, onChange }) {
  return (
    <div className="flex flex-col gap-3">
      <Label id={id}>{label}</Label>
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

// The form: what you like, what you're in the mood for, and two sliders.
export function RequestForm({ onSubmit, busy }) {
  const [tasteType, setTasteType] = useState('artists')
  const [artists, setArtists] = useState('')
  const [songs, setSongs] = useState('')
  const [username, setUsername] = useState('')
  const [text, setText] = useState('')
  const [niche, setNiche] = useState(0.5)
  const [newToMe, setNewToMe] = useState(0.5)

  const tasteValue = { artists, songs }[tasteType] ?? username
  const canSubmit = tasteValue.trim() !== '' && !busy

  function handleSubmit(event) {
    event.preventDefault()
    if (!canSubmit) return
    onSubmit(buildRequest({ tasteType, artists, songs, username, text, niche, newToMe }))
  }

  return (
    <form onSubmit={handleSubmit} className="flex flex-col gap-6">
      <div className="flex flex-col gap-2">
        <Label>What do you already like?</Label>
        <Tabs value={tasteType} onValueChange={setTasteType}>
          <TabsList className="w-full">
            <TabsTrigger value="artists">Artists</TabsTrigger>
            <TabsTrigger value="songs">Songs</TabsTrigger>
            <TabsTrigger value="listenbrainz">ListenBrainz</TabsTrigger>
            <TabsTrigger value="lastfm">Last.fm</TabsTrigger>
          </TabsList>

          <TabsContent value="artists">
            <Input
              aria-label="Artists you like"
              placeholder="Burial, Fela Kuti, Four Tet"
              value={artists}
              onChange={(event) => setArtists(event.target.value)}
            />
          </TabsContent>

          <TabsContent value="songs">
            <Textarea
              aria-label="Songs you like"
              placeholder={'One per line, like:\nBurial - Archangel\nTony Allen - Secret Agent'}
              rows={4}
              value={songs}
              onChange={(event) => setSongs(event.target.value)}
            />
          </TabsContent>

          {['listenbrainz', 'lastfm'].map((service) => (
            <TabsContent key={service} value={service}>
              <Input
                aria-label={`${service === 'lastfm' ? 'Last.fm' : 'ListenBrainz'} username`}
                placeholder="Your username"
                autoComplete="off"
                value={username}
                onChange={(event) => setUsername(event.target.value)}
              />
            </TabsContent>
          ))}
        </Tabs>
      </div>

      <div className="flex flex-col gap-2">
        <Label htmlFor="request-text">What are you in the mood for?</Label>
        <Textarea
          id="request-text"
          placeholder="Rainy-day electronic, nothing too famous"
          rows={2}
          value={text}
          onChange={(event) => setText(event.target.value)}
        />
      </div>

      <div className="grid gap-6 sm:grid-cols-2">
        <DiscoverySlider
          id="niche-label"
          label="How niche?"
          low="Some popular is fine"
          high="Only niche"
          value={niche}
          onChange={setNiche}
        />
        <DiscoverySlider
          id="new-to-me-label"
          label="New to me"
          low="Some I know"
          high="All new"
          value={newToMe}
          onChange={setNewToMe}
        />
      </div>

      <Button type="submit" size="lg" disabled={!canSubmit}>
        {busy ? 'Making your playlist…' : 'Make my playlist'}
      </Button>
    </form>
  )
}
