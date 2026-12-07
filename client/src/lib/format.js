// Small helpers that turn data into text for the page.

// The link someone can open to see this playlist, like https://…/p/x7Kq2m3Lp9A
export function shareUrl(playlistId) {
  return `${window.location.origin}/p/${playlistId}`
}

// "Burial", "Burial and Four Tet", "Burial, Four Tet and Bonobo"
export function joinNames(names) {
  if (names.length <= 1) return names.join('')
  return `${names.slice(0, -1).join(', ')} and ${names.at(-1)}`
}

// Picks the message to show for an error.
export function errorMessage(error) {
  if (error.name === 'TimeoutError') {
    return 'This took too long. Please try again.'
  }
  // When the endpoint explains what went wrong (like "We couldn't find any
  // of those artists" or "Try again, or name an artist you like"), show
  // its own words.
  if (error.detail && error.detail !== 'Not Found') {
    return error.detail
  }
  return 'Something went wrong on our side. Please try again.'
}
