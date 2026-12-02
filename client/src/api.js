// Talks to the backend. Every path goes through /api, which the dev server
// (vite.config.js) and later Caddy forward to the API.
//
// This gets replaced by a client generated from the OpenAPI schema once the
// playlist endpoint is defined.

export async function apiGet(path) {
  const response = await fetch(`/api${path}`)
  if (!response.ok) {
    throw new Error(`${path} returned ${response.status}`)
  }
  return response.json()
}
