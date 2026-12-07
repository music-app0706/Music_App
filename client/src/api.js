// Talks to the backend. Every path goes through /api, which the dev server
// (vite.config.js) and later Caddy forward to the API.
//
// This gets replaced by a client generated from the OpenAPI schema once the
// playlist endpoint is defined.

import samplePlaylist from './sample-playlist.json'

// Making a playlist takes about 30 seconds, so give up only after 90.
const TIMEOUT_MS = 90_000

async function request(path, options = {}) {
  const response = await fetch(`/api${path}`, {
    ...options,
    signal: AbortSignal.timeout(TIMEOUT_MS),
  })
  if (!response.ok) {
    const error = new Error(`${path} returned ${response.status}`)
    error.status = response.status
    // FastAPI puts its error message in "detail". Keep it to show the user.
    try {
      const body = await response.json()
      if (typeof body.detail === 'string') error.detail = body.detail
    } catch {
      // The error had no JSON body. That's fine.
    }
    throw error
  }
  // 204 means "done, nothing to send back" (like taking back a rating).
  if (response.status === 204) return null
  return response.json()
}

export function apiGet(path) {
  return request(path)
}

export function apiPost(path, body) {
  return request(path, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
}

// Asks the backend to make (and save) a playlist.
//
// Until the /playlist endpoint exists, the backend answers 404 "Not Found".
// While developing, we then show William's sample playlist instead, so the
// page can be built and tried out. The live site never does this.
// (A 404 with any other message comes from the endpoint itself, so it's
// shown to the user as a normal error.)
export async function createPlaylist(body) {
  try {
    return await apiPost('/playlist', body)
  } catch (error) {
    const noEndpoint = error.status === 404 && (!error.detail || error.detail === 'Not Found')
    if (import.meta.env.DEV && noEndpoint) {
      // Wait a moment so the loading state is visible, like a real request.
      await new Promise((resolve) => setTimeout(resolve, 1500))
      return { ...samplePlaylist, isSample: true }
    }
    throw error
  }
}

// Loads a saved playlist by its share code, for share links (/p/<code>).
export function getPlaylist(playlistId) {
  return apiGet(`/playlists/${encodeURIComponent(playlistId)}`)
}

// Saves a thumbs up (true) or down (false) on one song.
// null takes the thumbs back.
export function rateTrack(playlistId, recordingMbid, thumbsUp) {
  const path = `/playlists/${encodeURIComponent(playlistId)}/ratings/${recordingMbid}`
  if (thumbsUp === null) {
    return request(path, { method: 'DELETE' })
  }
  return request(path, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ thumbs_up: thumbsUp }),
  })
}
