// Talks to the backend. Every path goes through /api, which the dev server
// (vite.config.js) and later Caddy forward to the API.
//
// This gets replaced by a client generated from the OpenAPI schema once the
// playlist endpoint is defined.

import samplePlaylist from './sample-playlist.json'

async function request(path, options) {
  const response = await fetch(`/api${path}`, options)
  if (!response.ok) {
    const error = new Error(`${path} returned ${response.status}`)
    error.status = response.status
    throw error
  }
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

// Asks the backend for a playlist.
//
// Until the /playlist endpoint exists, the backend answers "404 not found".
// While developing, we then show William's sample playlist instead, so the
// page can be built and tried out. The live site never does this.
export async function createPlaylist(body) {
  try {
    return await apiPost('/playlist', body)
  } catch (error) {
    if (import.meta.env.DEV && error.status === 404) {
      // Wait a moment so the loading state is visible, like a real request.
      await new Promise((resolve) => setTimeout(resolve, 800))
      return { ...samplePlaylist, isSample: true }
    }
    throw error
  }
}
