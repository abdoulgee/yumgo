import { useState } from 'react'

import { apiUrl } from '../../api/client'
import { formatBytes, formatTime } from '../../utils/format'
import { avatarColor, initial } from '../../utils/avatar'

/** One chat entry: a system notice, or a message bubble with role and time. */
export default function MessageItem({ message, showSender }) {
  const [expanded, setExpanded] = useState(false)

  if (message.kind === 'SYSTEM') {
    return (
      <div className="chat-system">
        <span>{message.body}</span>
        <time dateTime={message.created_at}>{formatTime(message.created_at)}</time>
      </div>
    )
  }

  const mine = message.is_mine

  return (
    <div
      className={`chat-line${mine ? ' chat-line--mine' : ''}${
        showSender ? ' chat-line--lead' : ''
      }`}
    >
      {!mine &&
        (showSender ? (
          <span
            className="chat-msg-avatar"
            style={{ background: avatarColor(message.sender) }}
            aria-hidden="true"
          >
            {initial(message.sender)}
          </span>
        ) : (
          <span className="chat-msg-avatar chat-msg-avatar--blank" aria-hidden="true" />
        ))}

      <div className="chat-bubble">
        {showSender && !mine && (
          <div className="chat-sender">
            <strong style={{ color: avatarColor(message.sender) }}>{message.sender}</strong>
            <span className="chat-role">{message.sender_role_label}</span>
          </div>
        )}

        {message.kind === 'IMAGE' && message.attachment_url && (
          <button
            type="button"
            className={`chat-image${expanded ? ' is-expanded' : ''}`}
            onClick={() => setExpanded((current) => !current)}
            title={expanded ? 'Shrink' : 'Expand'}
          >
            <img
              src={apiUrl(message.attachment_url)}
              alt={message.attachment_name || 'Attached image'}
              loading="lazy"
            />
          </button>
        )}

        {message.body && <div className="chat-body">{message.body}</div>}

        {message.kind === 'IMAGE' && (
          <div className="chat-attachment-meta small muted">
            {message.attachment_name} · {formatBytes(message.attachment_size)}
          </div>
        )}

        <time className="chat-time" dateTime={message.created_at}>
          {formatTime(message.created_at)}
        </time>
      </div>
    </div>
  )
}
