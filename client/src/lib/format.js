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

// "1st", "2nd", "3rd", "4th", "11th", "22nd"...
const ordinalRules = new Intl.PluralRules('en', { type: 'ordinal' })
const ordinalEndings = { one: 'st', two: 'nd', few: 'rd', other: 'th' }
function ordinal(number) {
  return `${number}${ordinalEndings[ordinalRules.select(number)]}`
}

// 45 -> "45", 73653 -> "73.7K", 1200000 -> "1.2M"
const compactNumber = new Intl.NumberFormat('en', { notation: 'compact', maximumFractionDigits: 1 })

// The facts behind a pick (from the engine, #96), as short pieces of text:
// ["6th closest match", "73.7K listeners", "ambient", "fits your mood"].
// Only facts the engine actually used, so nothing is made up. Empty for
// songs saved before the engine sent evidence.
export function evidenceParts(evidence) {
  if (!evidence) return []
  const parts = []
  if (evidence.match_rank) {
    parts.push(evidence.match_rank === 1 ? 'closest match' : `${ordinal(evidence.match_rank)} closest match`)
  }
  if (evidence.listeners != null) {
    parts.push(`${compactNumber.format(evidence.listeners)} ${evidence.listeners === 1 ? 'listener' : 'listeners'}`)
  }
  // Genre-only picks already say "Tagged <genre>" in their reason, so only
  // list matched genres for picks that came from a similar artist.
  if (evidence.similar_to && evidence.genres?.length) {
    parts.push(evidence.genres.join(', '))
  }
  if (evidence.mood_match) parts.push('fits your mood')
  return parts
}
