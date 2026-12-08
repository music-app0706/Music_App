// Saves the backend's current API schema to src/api/openapi.json.
// Run it with `npm run api:update` after the API changes (with the backend
// running, e.g. `docker compose up`). That command also regenerates
// src/api/schema.d.ts from it.

import { writeFileSync } from 'node:fs'

const apiUrl = process.env.API_URL ?? 'http://localhost:8000'
const target = new URL('../src/api/openapi.json', import.meta.url)

let response
try {
  response = await fetch(`${apiUrl}/openapi.json`)
} catch {
  console.error(
    `Couldn't reach the backend at ${apiUrl}. Start it with "docker compose up" ` +
      'from the project folder, or set API_URL to where it runs.',
  )
  process.exit(1)
}
if (!response.ok) {
  console.error(`${apiUrl}/openapi.json returned ${response.status}.`)
  process.exit(1)
}

const schema = await response.json()
// Same layout as Python's json.dumps(indent=2), so the file looks the same
// whichever way it was made.
writeFileSync(target, JSON.stringify(schema, null, 2) + '\n')
console.log(`Saved the API schema from ${apiUrl} to src/api/openapi.json`)
