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

- `src/App.jsx`: the page
- `src/api.js`: talks to the backend
- `src/components/ui/`: ready-made pieces from shadcn/ui (buttons, cards…).
  Add more with `npx shadcn@latest add <name>`.
- `src/index.css`: colors and fonts
