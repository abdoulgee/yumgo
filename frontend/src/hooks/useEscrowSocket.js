/**
 * Live connection to an escrow chat room.
 *
 * Owns the socket lifecycle: fetch a short-lived ticket, connect, keep alive,
 * and reconnect with backoff if the link drops. Messages arriving over the
 * socket are merged into the same list the HTTP history populates.
 */

import { useCallback, useEffect, useRef, useState } from 'react'

import { BASE_URL, api } from '../api/client'

const PING_INTERVAL_MS = 25000
const MAX_RECONNECT_DELAY_MS = 15000
// Typing notices stop on their own if the sender goes quiet or disconnects.
const TYPING_TIMEOUT_MS = 4000

function socketUrl(escrowId, ticket) {
  const base = BASE_URL || window.location.origin
  const url = new URL(`/api/ws/escrows/${escrowId}`, base)
  url.protocol = url.protocol === 'https:' ? 'wss:' : 'ws:'
  url.searchParams.set('ticket', ticket)
  return url.toString()
}

export function useEscrowSocket(escrowId, { onMessage, onStatusChange } = {}) {
  const [status, setStatus] = useState('connecting') // connecting | open | closed
  const [online, setOnline] = useState([])
  const [typing, setTyping] = useState([])
  const [receipts, setReceipts] = useState([])
  const [me, setMe] = useState(null)

  const socketRef = useRef(null)
  const pingRef = useRef(null)
  const reconnectRef = useRef(null)
  const attemptsRef = useRef(0)
  const typingTimersRef = useRef(new Map())
  const closedByUsRef = useRef(false)

  // Keep the latest callbacks in refs so changing them never forces a
  // reconnect — the socket effect must depend only on the escrow id.
  const handlersRef = useRef({ onMessage, onStatusChange })
  useEffect(() => {
    handlersRef.current = { onMessage, onStatusChange }
  }, [onMessage, onStatusChange])

  const clearTypingFor = useCallback((username) => {
    setTyping((current) => current.filter((entry) => entry.username !== username))
    const timer = typingTimersRef.current.get(username)
    if (timer) {
      clearTimeout(timer)
      typingTimersRef.current.delete(username)
    }
  }, [])

  const handleTyping = useCallback(
    (frame) => {
      if (!frame.is_typing) {
        clearTypingFor(frame.username)
        return
      }
      setTyping((current) =>
        current.some((entry) => entry.username === frame.username)
          ? current
          : [...current, { username: frame.username, roleLabel: frame.role_label }]
      )

      const existing = typingTimersRef.current.get(frame.username)
      if (existing) clearTimeout(existing)
      typingTimersRef.current.set(
        frame.username,
        setTimeout(() => clearTypingFor(frame.username), TYPING_TIMEOUT_MS)
      )
    },
    [clearTypingFor]
  )

  useEffect(() => {
    if (!escrowId) return undefined

    let cancelled = false
    closedByUsRef.current = false

    function scheduleReconnect() {
      if (cancelled || closedByUsRef.current) return
      attemptsRef.current += 1
      const delay = Math.min(1000 * 2 ** (attemptsRef.current - 1), MAX_RECONNECT_DELAY_MS)
      reconnectRef.current = setTimeout(connect, delay)
    }

    async function connect() {
      if (cancelled) return
      setStatus((current) => (current === 'open' ? current : 'connecting'))

      let ticket
      try {
        const response = await api.chatTicket(escrowId)
        ticket = response.ticket
      } catch {
        // No ticket means no access (or the server is down); back off and retry.
        setStatus('closed')
        scheduleReconnect()
        return
      }
      if (cancelled) return

      const socket = new WebSocket(socketUrl(escrowId, ticket))
      socketRef.current = socket

      socket.onopen = () => {
        if (cancelled) return
        attemptsRef.current = 0
        setStatus('open')
        pingRef.current = setInterval(() => {
          if (socket.readyState === WebSocket.OPEN) {
            socket.send(JSON.stringify({ type: 'ping' }))
          }
        }, PING_INTERVAL_MS)
      }

      socket.onmessage = (event) => {
        let frame
        try {
          frame = JSON.parse(event.data)
        } catch {
          return
        }

        switch (frame.type) {
          case 'ready':
            setMe(frame.you)
            setOnline(frame.online || [])
            setReceipts(frame.receipts || [])
            break
          case 'presence':
            setOnline(frame.online || [])
            break
          case 'message':
            // A message ends whatever the sender was typing.
            if (frame.message?.sender) clearTypingFor(frame.message.sender)
            handlersRef.current.onMessage?.(frame.message)
            break
          case 'status':
            if (frame.message) handlersRef.current.onMessage?.(frame.message)
            handlersRef.current.onStatusChange?.(frame)
            break
          case 'typing':
            handleTyping(frame)
            break
          case 'read':
            setReceipts((current) => [
              ...current.filter((entry) => entry.username !== frame.username),
              {
                username: frame.username,
                role: frame.role,
                role_label: frame.role_label,
                last_read_at: frame.last_read_at,
              },
            ])
            break
          default:
            break
        }
      }

      socket.onclose = () => {
        clearInterval(pingRef.current)
        if (cancelled || closedByUsRef.current) return
        setStatus('closed')
        setOnline([])
        scheduleReconnect()
      }

      // `onerror` is always followed by `onclose`, which handles the retry.
      socket.onerror = () => {}
    }

    connect()

    return () => {
      cancelled = true
      closedByUsRef.current = true
      clearInterval(pingRef.current)
      clearTimeout(reconnectRef.current)
      typingTimersRef.current.forEach(clearTimeout)
      typingTimersRef.current.clear()
      socketRef.current?.close()
      socketRef.current = null
    }
  }, [escrowId, clearTypingFor, handleTyping])

  const send = useCallback((payload) => {
    const socket = socketRef.current
    if (socket?.readyState !== WebSocket.OPEN) return false
    socket.send(JSON.stringify(payload))
    return true
  }, [])

  const sendMessage = useCallback((body) => send({ type: 'message', body }), [send])

  const sendTyping = useCallback(
    (isTyping) => send({ type: 'typing', is_typing: isTyping }),
    [send]
  )

  const sendRead = useCallback(() => send({ type: 'read' }), [send])

  return {
    status,
    online,
    typing,
    receipts,
    me,
    sendMessage,
    sendTyping,
    sendRead,
    isConnected: status === 'open',
  }
}
