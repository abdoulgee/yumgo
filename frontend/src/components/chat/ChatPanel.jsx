/**
 * The escrow conversation.
 *
 * History comes over HTTP, live traffic over the WebSocket, and both feed one
 * message list keyed by id so a message never appears twice.
 */

import { useCallback, useEffect, useRef, useState } from 'react'

import Composer from './Composer'
import MessageList from './MessageList'
import PresenceBar from './PresenceBar'
import { api } from '../../api/client'
import { CLOSED_STATUSES } from '../../config/escrow'
import { useEscrowSocket } from '../../hooks/useEscrowSocket'
import { avatarColor, initial } from '../../utils/avatar'

/** Merge messages by id and keep them ordered oldest-first. */
function mergeMessages(current, incoming) {
  const byId = new Map(current.map((message) => [message.id, message]))
  for (const message of incoming) byId.set(message.id, message)
  return Array.from(byId.values()).sort(
    (a, b) => new Date(a.created_at) - new Date(b.created_at)
  )
}

export default function ChatPanel({ escrow, onStatusChange, showHead = true }) {
  const escrowId = escrow.id

  const [messages, setMessages] = useState([])
  const [loading, setLoading] = useState(true)
  const [loadingMore, setLoadingMore] = useState(false)
  const [cursor, setCursor] = useState(null)
  const [hasMore, setHasMore] = useState(false)
  const [error, setError] = useState('')

  // Marking read is debounced so a burst of arrivals is one request.
  const readTimerRef = useRef(null)
  // Tracks whether the socket has ever been open, so we only re-sync history
  // on a genuine *reconnect* (an offline/inactive gap) — not the first open.
  const hasBeenOpenRef = useRef(false)

  const addMessage = useCallback((message) => {
    if (!message) return
    setMessages((current) => {
      if (current.some((existing) => existing.id === message.id)) return current
      return [...current, message]
    })
  }, [])

  const socket = useEscrowSocket(escrowId, {
    onMessage: addMessage,
    onStatusChange,
  })

  // Load the most recent page whenever the room changes.
  useEffect(() => {
    let cancelled = false
    const controller = new AbortController()

    setLoading(true)
    setError('')

    api
      .getMessages(escrowId, { limit: 50 }, controller.signal)
      .then((history) => {
        if (cancelled) return
        setMessages(history.items)
        setCursor(history.next_before)
        setHasMore(history.has_more)
      })
      .catch((loadError) => {
        if (!cancelled && loadError.name !== 'AbortError') setError(loadError.message)
      })
      .finally(() => {
        if (!cancelled) setLoading(false)
      })

    return () => {
      cancelled = true
      controller.abort()
    }
  }, [escrowId])

  // Re-sync on reconnect. History is only fetched once on mount, and the
  // socket delivers messages *live*; anything sent while a member was offline
  // (a dropped link, a backgrounded tab, a closed laptop) would otherwise
  // never appear until a full page reload. When the socket comes back after
  // having been open before, re-pull the latest page and merge in anything
  // missed, de-duplicated by id.
  useEffect(() => {
    if (socket.status !== 'open') return undefined
    if (!hasBeenOpenRef.current) {
      // First successful connection — mount's history load already covers it.
      hasBeenOpenRef.current = true
      return undefined
    }

    let cancelled = false
    const controller = new AbortController()
    api
      .getMessages(escrowId, { limit: 50 }, controller.signal)
      .then((history) => {
        if (cancelled) return
        // If the initial load had failed we start empty, so seed the "older"
        // cursor too; otherwise leave it alone so a reader who has paged back
        // into history is not reset.
        setMessages((current) => {
          if (current.length === 0) {
            setCursor(history.next_before)
            setHasMore(history.has_more)
          }
          return mergeMessages(current, history.items)
        })
      })
      .catch(() => {
        // A failed re-sync is non-fatal; live traffic still flows and the next
        // reconnect (or a reload) will catch up.
      })

    return () => {
      cancelled = true
      controller.abort()
    }
  }, [socket.status, escrowId])

  // Anything visible counts as read; tell the server once things settle.
  useEffect(() => {
    if (loading || messages.length === 0) return undefined

    clearTimeout(readTimerRef.current)
    readTimerRef.current = setTimeout(() => {
      if (!socket.sendRead()) {
        // Socket not up — fall back to the HTTP endpoint.
        api.markRead(escrowId).catch(() => {})
      }
    }, 600)

    return () => clearTimeout(readTimerRef.current)
  }, [messages, loading, escrowId, socket])

  async function loadEarlier() {
    if (!cursor || loadingMore) return
    setLoadingMore(true)
    try {
      const older = await api.getMessages(escrowId, { limit: 50, before: cursor })
      setMessages((current) => {
        const known = new Set(current.map((message) => message.id))
        return [...older.items.filter((message) => !known.has(message.id)), ...current]
      })
      setCursor(older.next_before)
      setHasMore(older.has_more)
    } catch (loadError) {
      setError(loadError.message)
    } finally {
      setLoadingMore(false)
    }
  }

  async function sendText(body) {
    if (!socket.sendMessage(body)) {
      throw new Error('Not connected. Your message was not sent — please retry in a moment.')
    }
  }

  async function sendImage(file, caption) {
    // Uploads go over HTTP; the server broadcasts the result to the room.
    const message = await api.uploadImage(escrowId, file, caption)
    addMessage(message)
  }

  const typingNames = socket.typing.map((entry) => entry.username)
  const closed = CLOSED_STATUSES.includes(escrow.status)

  const members = escrow.members || []
  const onlineNames = new Set(socket.online.map((person) => person.username))
  const onlineCount = members.filter((member) => onlineNames.has(member.username)).length

  return (
    <div className="panel chat">
      {showHead && (
        <div className="chat-topbar">
          <div className="chat-avatars">
            {members.slice(0, 3).map((member) => (
              <span
                key={member.role}
                className={`chat-avatar${onlineNames.has(member.username) ? ' is-online' : ''}`}
                style={{ background: avatarColor(member.username) }}
                title={`${member.username} · ${member.role_label}`}
              >
                {initial(member.username)}
              </span>
            ))}
          </div>
          <div className="chat-topbar-main">
            <div className="chat-topbar-title">Escrow chat</div>
            <div className="chat-topbar-sub">
              {onlineCount > 0 ? `${onlineCount} online` : 'No one online'} ·{' '}
              {members.length} participant{members.length === 1 ? '' : 's'}
            </div>
          </div>
          <span className={`chat-conn${socket.status === 'open' ? ' is-live' : ''}`}>
            <span className="chat-conn-dot" aria-hidden="true" />
            {socket.status === 'open'
              ? 'Live'
              : socket.status === 'connecting'
                ? 'Connecting…'
                : 'Reconnecting…'}
          </span>
        </div>
      )}

      <PresenceBar
        members={escrow.members}
        online={socket.online}
        receipts={socket.receipts}
      />

      {loading ? (
        <div className="empty-state">Loading messages&hellip;</div>
      ) : (
        <MessageList
          messages={messages}
          hasMore={hasMore}
          loadingMore={loadingMore}
          onLoadMore={loadEarlier}
        />
      )}

      <div className="chat-typing small muted" aria-live="polite">
        {typingNames.length === 1 && `${typingNames[0]} is typing…`}
        {typingNames.length > 1 && `${typingNames.join(', ')} are typing…`}
      </div>

      {closed ? (
        <div className="chat-closed small muted">
          This escrow is {escrow.status_label.toLowerCase()}. The transcript is kept as a
          permanent record, but no new messages can be sent.
        </div>
      ) : (
        <Composer
          disabled={!socket.isConnected}
          onSend={sendText}
          onUpload={sendImage}
          onTyping={socket.sendTyping}
          error={error || (!socket.isConnected ? 'Reconnecting to the chat…' : '')}
        />
      )}
    </div>
  )
}
