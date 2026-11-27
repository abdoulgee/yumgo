import { useEffect } from 'react'
import { useLocation } from 'react-router-dom'

/**
 * Client-side navigation keeps the old scroll position, which is wrong when
 * moving between pages. Restores the top on route change, and honours `#hash`
 * links (used by the footer to reach landing-page sections).
 */
export default function ScrollToTop() {
  const { pathname, hash } = useLocation()

  useEffect(() => {
    if (hash) {
      const target = document.querySelector(hash)
      if (target) {
        target.scrollIntoView({ block: 'start' })
        return
      }
    }
    window.scrollTo(0, 0)
  }, [pathname, hash])

  return null
}
