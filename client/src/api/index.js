// @ts-check
// Talks to the backend. Every path goes through /api, which the dev server
// (vite.config.js) and later Caddy forward to the API.
//
// The client is generated from the API's OpenAPI schema:
//   openapi.json  the schema, saved from the backend
//   schema.d.ts   what each endpoint takes and returns, made from openapi.json
// After the API changes, run `npm run api:update` (with the backend running).
// Your editor then knows every endpoint, field and type, and warns about typos.

import createClient from 'openapi-fetch'

import samplePlaylist from '../sample-playlist.json'

/** @typedef {import('./schema').paths} Paths */
/** @typedef {import('./schema').components['schemas']} Schemas */

// Making a playlist usually takes under 30 seconds, but the first ones after
// the API restarts can take well over a minute (its cache starts empty; one
// took 94 s in testing). So give up only after 3 minutes.
const TIMEOUT_MS = 180_000

/** @type {import('openapi-fetch').Client<Paths>} */
const client = createClient({ baseUrl: '/api' })

// An error from the API, with its status (like 404) and FastAPI's message
// ("detail") when there is one, so the page can show it.
class ApiError extends Error {
  /**
   * @param {string} path
   * @param {Response} response
   * @param {unknown} body
   */
  constructor(path, response, body) {
    super(`${path} returned ${response.status}`)
    this.status = response.status
    const detail = body && typeof body === 'object' && 'detail' in body ? body.detail : undefined
    // FastAPI's own validation errors are a list. Only keep plain messages.
    this.detail = typeof detail === 'string' ? detail : undefined
  }
}

/**
 * Returns the answer, or throws an ApiError if the API said no.
 * @template T
 * @param {string} path
 * @param {{ data?: T, error?: unknown, response: Response }} result
 * @returns {T}
 */
function unwrap(path, { data, error, response }) {
  if (!response.ok) throw new ApiError(path, response, error)
  return /** @type {T} */ (data)
}

const withTimeout = () => ({ signal: AbortSignal.timeout(TIMEOUT_MS) })

/**
 * Asks the backend to make (and save) a playlist.
 *
 * Until the /playlist endpoint exists, the backend answers 404 "Not Found".
 * While developing, we then show William's sample playlist instead, so the
 * page can be built and tried out. The live site never does this.
 * (A 404 with any other message comes from the endpoint itself, so it's
 * shown to the user as a normal error.)
 *
 * @param {Schemas['PlaylistRequest']} body
 * @returns {Promise<Schemas['PlaylistResponse'] & { isSample?: boolean }>}
 */
export async function createPlaylist(body) {
  try {
    return unwrap('/playlist', await client.POST('/playlist', { body, ...withTimeout() }))
  } catch (error) {
    const noEndpoint =
      error instanceof ApiError &&
      error.status === 404 &&
      (!error.detail || error.detail === 'Not Found')
    if (import.meta.env.DEV && noEndpoint) {
      // Wait a moment so the loading state is visible, like a real request.
      await new Promise((resolve) => setTimeout(resolve, 1500))
      return { ...samplePlaylist, id: '', isSample: true }
    }
    throw error
  }
}

/**
 * Loads a saved playlist by its share code, for share links (/p/<code>).
 * @param {string} playlistId
 * @returns {Promise<Schemas['SavedPlaylistResponse']>}
 */
export async function getPlaylist(playlistId) {
  const path = '/playlists/{playlist_id}'
  return unwrap(
    path,
    await client.GET(path, { params: { path: { playlist_id: playlistId } }, ...withTimeout() }),
  )
}

/**
 * Saves a thumbs up (true) or down (false) on one song. null takes it back.
 * @param {string} playlistId
 * @param {string} recordingMbid
 * @param {boolean | null} thumbsUp
 */
export async function rateTrack(playlistId, recordingMbid, thumbsUp) {
  const path = '/playlists/{playlist_id}/ratings/{recording_mbid}'
  const params = { path: { playlist_id: playlistId, recording_mbid: recordingMbid } }
  if (thumbsUp === null) {
    return unwrap(path, await client.DELETE(path, { params, ...withTimeout() }))
  }
  return unwrap(
    path,
    await client.PUT(path, { params, body: { thumbs_up: thumbsUp }, ...withTimeout() }),
  )
}
