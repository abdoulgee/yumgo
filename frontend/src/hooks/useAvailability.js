import { useEffect, useState } from 'react'

import { api } from '../api/client'

/**
 * Debounced "is this username/email already taken?" check.
 *
 * Returns 'idle' | 'checking' | 'available' | 'taken'. Skips the request
 * entirely when the value is locally invalid, so the form's own validation
 * message is the one the user sees.
 */
export function useAvailability(field, value, { enabled = true, delay = 450 } = {}) {
  const [status, setStatus] = useState('idle')

  useEffect(() => {
    if (!enabled || value.trim().length < 3) {
      setStatus('idle')
      return
    }

    setStatus('checking')
    const controller = new AbortController()

    const timer = setTimeout(async () => {
      try {
        const result = await api.checkAvailability(field, value.trim(), controller.signal)
        setStatus(result.available ? 'available' : 'taken')
      } catch (error) {
        // An aborted request just means the user kept typing.
        if (error.name !== 'AbortError') setStatus('idle')
      }
    }, delay)

    return () => {
      clearTimeout(timer)
      controller.abort()
    }
  }, [field, value, enabled, delay])

  return status
}
