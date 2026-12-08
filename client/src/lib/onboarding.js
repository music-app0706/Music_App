// Remembers whether someone has seen "How SideStream works", so it only
// shows on their first visit. Saved in this browser only.

import { useState } from 'react'

const STORAGE_KEY = 'sidestream-onboarding-done'

function readDone() {
  try {
    return localStorage.getItem(STORAGE_KEY) === 'yes'
  } catch {
    // Storage can be blocked (like in private windows). Then it shows
    // every visit, which is fine.
    return false
  }
}

// Returns [show, hide, reopen].
export function useOnboarding() {
  const [show, setShow] = useState(() => !readDone())

  function hide() {
    setShow(false)
    try {
      localStorage.setItem(STORAGE_KEY, 'yes')
    } catch {
      // Can't save it. It just shows again next visit.
    }
  }

  return [show, hide, () => setShow(true)]
}
