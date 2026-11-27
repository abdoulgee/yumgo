import { timeAgo } from '../../utils/format'

/** Who is in the room, who is online now, and where each has read up to. */
export default function PresenceBar({ members, online, receipts }) {
  const onlineNames = new Set(online.map((person) => person.username))
  const receiptFor = (username) =>
    receipts.find((receipt) => receipt.username === username)?.last_read_at

  return (
    <div className="presence">
      <ul className="presence-list">
        {members.map((member) => {
          const isOnline = onlineNames.has(member.username)
          const readAt = receiptFor(member.username)

          return (
            <li key={member.role} className="presence-person">
              <span
                className={`presence-dot${isOnline ? ' is-online' : ''}`}
                aria-hidden="true"
              />
              <span className="presence-name">{member.username}</span>
              <span className="presence-role">{member.role_label}</span>
              <span className="presence-state small muted">
                {isOnline ? 'online' : readAt ? `read ${timeAgo(readAt)}` : 'offline'}
              </span>
            </li>
          )
        })}
      </ul>
    </div>
  )
}
