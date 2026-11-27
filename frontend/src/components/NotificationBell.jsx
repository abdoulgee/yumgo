import { useCallback, useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'

import { api } from '../api/client'
import { timeAgo } from '../utils/format'

// Polling, not a socket: the notification feed is not worth a second
// connection, and a minute of staleness on a badge costs nothing.
const POLL_MS = 60000

export default function NotificationBell() {
  const [feed, setFeed] = useState({ items: [], unread: 0 })
  const [open, setOpen] = useState(false)
  const containerRef = useRef(null)

  const load = useCallback(async (signal) => {
    try {
      setFeed(await api.notifications({ limit: 12 }, signal))
    } catch {
      // A failed poll is not worth surfacing; the next one will retry.
    }
  }, [])

  useEffect(() => {
    const controller = new AbortController()
    load(controller.signal)
    const timer = setInterval(() => load(), POLL_MS)
    return () => {
      controller.abort()
      clearInterval(timer)
    }
  }, [load])

  // Close when clicking away or pressing Escape.
  useEffect(() => {
    if (!open) return undefined

    function onPointerDown(event) {
      if (!containerRef.current?.contains(event.target)) setOpen(false)
    }
    function onKeyDown(event) {
      if (event.key === 'Escape') setOpen(false)
    }

    document.addEventListener('mousedown', onPointerDown)
    document.addEventListener('keydown', onKeyDown)
    return () => {
      document.removeEventListener('mousedown', onPointerDown)
      document.removeEventListener('keydown', onKeyDown)
    }
  }, [open])

  async function toggle() {
    const next = !open
    setOpen(next)
    if (next && feed.unread > 0) {
      await api.markNotificationsRead().catch(() => {})
      setFeed((current) => ({ ...current, unread: 0 }))
    }
  }

  return (
    <div className="bell" ref={containerRef}>
      <button
        type="button"
        className="bell-button"
        onClick={toggle}
        aria-expanded={open}
        aria-haspopup="true"
        aria-label={
          feed.unread > 0 ? `Notifications, ${feed.unread} unread` : 'Notifications'
        }
      >
        <span aria-hidden="true">🔔</span>
        {feed.unread > 0 && (
          <span className="bell-count">{feed.unread > 9 ? '9+' : feed.unread}</span>
        )}
      </button>

      {open && (
        <div className="bell-panel" role="menu">
          <div className="bell-head">Notifications</div>

          {feed.items.length === 0 ? (
            <div className="empty-state small">Nothing yet.</div>
          ) : (
            <ul className="bell-list">
              {feed.items.map((item) => {
                const content = (
                  <>
                    <div className="bell-title">{item.title}</div>
                    {item.body && <div className="bell-body small">{item.body}</div>}
                    <div className="bell-time small muted">{timeAgo(item.created_at)}</div>
                  </>
                )
                return (
                  <li key={item.id} className={item.read_at ? undefined : 'is-unread'}>
                    {item.escrow_id ? (
                      <Link to={`/escrows/${item.escrow_id}`} onClick={() => setOpen(false)}>
                        {content}
                      </Link>
                    ) : (
                      <div className="bell-static">{content}</div>
                    )}
                  </li>
                )
              })}
            </ul>
          )}
        </div>
      )}
    </div>
  )
}
