import { useEffect, useLayoutEffect, useRef, useState } from 'react'

import MessageItem from './MessageItem'
import { formatDayHeading, isNewDay } from '../../utils/format'

// Treat "within 80px of the bottom" as reading the newest messages.
const AT_BOTTOM_THRESHOLD = 80

/**
 * Scrolling transcript.
 *
 * Auto-scrolls on new messages only when the reader is already at the bottom,
 * so arriving chatter never yanks them away from older history they are
 * reading. Loading an older page preserves the scroll position.
 */
export default function MessageList({ messages, hasMore, loadingMore, onLoadMore }) {
  const containerRef = useRef(null)
  const [atBottom, setAtBottom] = useState(true)
  const previousCountRef = useRef(0)
  const previousHeightRef = useRef(0)

  function handleScroll() {
    const element = containerRef.current
    if (!element) return
    const distance = element.scrollHeight - element.scrollTop - element.clientHeight
    setAtBottom(distance <= AT_BOTTOM_THRESHOLD)
  }

  // Keep the viewport steady when older messages are prepended.
  useLayoutEffect(() => {
    const element = containerRef.current
    if (!element) return

    const grew = messages.length > previousCountRef.current
    const prepended = grew && previousHeightRef.current && !atBottom

    if (prepended) {
      element.scrollTop = element.scrollHeight - previousHeightRef.current
    } else if (atBottom) {
      element.scrollTop = element.scrollHeight
    }

    previousCountRef.current = messages.length
    previousHeightRef.current = element.scrollHeight
  }, [messages, atBottom])

  useEffect(() => {
    const element = containerRef.current
    if (element) element.scrollTop = element.scrollHeight
    // Jump to the newest message on first paint only.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  return (
    <div className="chat-scroll" ref={containerRef} onScroll={handleScroll}>
      {hasMore && (
        <div className="chat-load-more">
          <button
            type="button"
            className="btn btn--secondary btn--small"
            onClick={onLoadMore}
            disabled={loadingMore}
          >
            {loadingMore ? 'Loading…' : 'Load earlier messages'}
          </button>
        </div>
      )}

      {messages.length === 0 && (
        <div className="empty-state">
          <p>No messages yet.</p>
          <p className="small">Agree the terms here before any funds move.</p>
        </div>
      )}

      {messages.map((message, index) => {
        const previous = messages[index - 1]
        const dayBreak = isNewDay(previous?.created_at, message.created_at)
        // Repeat the sender's name only when it changes.
        const showSender = !previous || previous.sender !== message.sender || dayBreak

        return (
          <div key={message.id}>
            {dayBreak && (
              <div className="chat-day">
                <span>{formatDayHeading(message.created_at)}</span>
              </div>
            )}
            <MessageItem message={message} showSender={showSender} />
          </div>
        )
      })}

      {!atBottom && (
        <button
          type="button"
          className="chat-jump"
          onClick={() => {
            const element = containerRef.current
            if (element) element.scrollTop = element.scrollHeight
            setAtBottom(true)
          }}
        >
          Jump to latest ↓
        </button>
      )}
    </div>
  )
}
