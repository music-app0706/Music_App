# Website (client)

The part of the app people use in their browser. Built with React, Vite,
Tailwind and shadcn/ui.

## Run it

You need Node.js 22 or newer.

```
cd client
npm install        # first time, or after someone adds a package
npm run dev        # opens on http://localhost:5173
```

For the page to reach the backend, start it too, from the project folder:

```
docker compose up
```

Requests to `/api/...` are forwarded to the backend on port 8000 (see
`vite.config.js`). If your backend runs somewhere else, start the website
with `API_URL=http://that-address npm run dev`.

## Other commands

```
npm run build      # make the files for the live site (in dist/)
npm run lint       # check the code for common mistakes
```

## Where things are

- `src/App.jsx`: picks the page. `/p/<code>` is a shared playlist, anything
  else is the main page.
- `src/pages/MakePlaylistPage.jsx`: the main page. The form, then the playlist
  (or loading / error), with 👍/👎 and "Copy link".
- `src/pages/SharedPlaylistPage.jsx`: a share link's page. The saved playlist,
  read-only.
- `src/components/RequestForm.jsx`: the form (up to 5 artists, the mood box, the niche slider, and under
  "More ways to share your taste": ListenBrainz username, pasted songs and "New to me")
- `src/components/PlaylistView.jsx`: the playlist (thumbs, share link, export), plus its loading and error states
- `src/components/HowItWorks.jsx`: "How SideStream works" for first-time visitors, with
  example requests to try. `src/lib/onboarding.js` remembers it was seen.
- `src/components/ThemeToggle.jsx`: the light/dark mode button. `index.html` picks
  the starting mode (your saved choice, or else your computer's setting).
- `src/lib/export.js`: turns a playlist into a CSV or text file for download
- `src/lib/format.js`: small helpers that turn data into text (share links, names, error messages)
- `src/api.js`: talks to the backend
- `src/sample-playlist.json`: a copy of William's sample playlist
  (`server/tests/data/sample_playlist.json`). While developing, the page shows
  it if the backend has no `/playlist` endpoint yet.
- `src/components/ui/`: ready-made pieces from shadcn/ui (buttons, cards…).
  Add more with `npx shadcn@latest add <name>`.
- `src/index.css`: colors and fonts
