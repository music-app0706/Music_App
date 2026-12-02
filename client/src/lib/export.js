// Turns a playlist into a CSV or text file and downloads it.

const CSV_COLUMNS = ['Number', 'Song', 'Artist', 'Album', 'Reason', 'MusicBrainz link']

// Makes one value safe to put in a CSV cell.
function csvCell(value) {
  let text = String(value ?? '')
  // Spreadsheets run anything starting with = + - @ as a formula. Song names
  // come from MusicBrainz, which anyone can edit, so put a ' in front to
  // make sure they're shown as plain text.
  if (/^[=+\-@\t\r]/.test(text)) {
    text = `'${text}`
  }
  // Wrap in quotes if it has a comma, quote or line break. Quotes inside
  // are doubled, which is how CSV writes them.
  if (/[",\n\r]/.test(text)) {
    text = `"${text.replaceAll('"', '""')}"`
  }
  return text
}

export function playlistToCsv(tracks) {
  const rows = tracks.map((track, index) => [
    index + 1,
    track.recording_name,
    track.artist_name,
    track.release_name,
    track.reason,
    `https://musicbrainz.org/recording/${track.recording_mbid}`,
  ])
  return [CSV_COLUMNS, ...rows].map((row) => row.map(csvCell).join(',')).join('\r\n') + '\r\n'
}

// A plain list you can paste into notes or a message:
//   1. Burial - Archangel
//      Similar to Four Tet
export function playlistToText(tracks) {
  const lines = tracks.map(
    (track, index) =>
      `${index + 1}. ${track.artist_name} - ${track.recording_name}\n   ${track.reason}`,
  )
  return `My SideStream playlist\n\n${lines.join('\n\n')}\n`
}

// Saves text as a file in the browser's downloads.
export function downloadFile(filename, content, type) {
  // For CSV, the \uFEFF at the start tells Excel the file is UTF-8, so names
  // with accents (like Sigur Rós) show correctly.
  const parts = type === 'text/csv' ? ['\uFEFF', content] : [content]
  const blob = new Blob(parts, { type: `${type};charset=utf-8` })
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = filename
  link.click()
  // Free the memory once the download has started.
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}

// Like "sidestream-playlist-2026-12-02".
export function exportFilename() {
  const today = new Date().toLocaleDateString('en-CA') // YYYY-MM-DD, local time
  return `sidestream-playlist-${today}`
}
