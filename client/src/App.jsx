import { ThemeToggle } from '@/components/ThemeToggle'
import { MakePlaylistPage } from '@/pages/MakePlaylistPage'
import { SharedPlaylistPage } from '@/pages/SharedPlaylistPage'

// A share link looks like /p/x7Kq2m3Lp9A. Returns the code, or null for
// any other address (which shows the main page).
function sharedPlaylistId() {
  const match = window.location.pathname.match(/^\/p\/([A-Za-z0-9_-]+)\/?$/)
  return match ? match[1] : null
}

export default function App() {
  const sharedId = sharedPlaylistId()

  return (
    <main className="mx-auto flex min-h-svh max-w-2xl flex-col gap-8 px-4 py-12">
      <header className="flex items-start justify-between gap-4">
        <h1 className="text-3xl font-semibold tracking-tight">
          <a href="/">SideStream</a>
        </h1>
        <ThemeToggle />
      </header>

      {sharedId ? <SharedPlaylistPage playlistId={sharedId} /> : <MakePlaylistPage />}
    </main>
  )
}
