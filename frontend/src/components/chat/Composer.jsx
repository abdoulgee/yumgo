import { useEffect, useRef, useState } from 'react'

import { ACCEPTED_IMAGE_TYPES, MAX_IMAGE_BYTES } from '../../config/escrow'
import { formatBytes } from '../../utils/format'

// Only re-announce typing this often, rather than on every keystroke.
const TYPING_PING_MS = 2500

/** Message box with image attachment and typing notifications. */
export default function Composer({ disabled, onSend, onUpload, onTyping, error }) {
  const [body, setBody] = useState('')
  const [file, setFile] = useState(null)
  const [fileError, setFileError] = useState('')
  const [busy, setBusy] = useState(false)

  const fileInputRef = useRef(null)
  const textareaRef = useRef(null)
  const lastTypingRef = useRef(0)
  const stopTypingRef = useRef(null)

  useEffect(() => () => clearTimeout(stopTypingRef.current), [])

  function announceTyping() {
    const now = Date.now()
    if (now - lastTypingRef.current > TYPING_PING_MS) {
      lastTypingRef.current = now
      onTyping?.(true)
    }
    clearTimeout(stopTypingRef.current)
    stopTypingRef.current = setTimeout(() => {
      lastTypingRef.current = 0
      onTyping?.(false)
    }, TYPING_PING_MS)
  }

  function chooseFile(event) {
    const selected = event.target.files?.[0]
    setFileError('')
    if (!selected) {
      setFile(null)
      return
    }
    if (selected.size > MAX_IMAGE_BYTES) {
      setFileError(`Images must be ${formatBytes(MAX_IMAGE_BYTES)} or smaller.`)
      setFile(null)
      event.target.value = ''
      return
    }
    setFile(selected)
  }

  function clearFile() {
    setFile(null)
    setFileError('')
    if (fileInputRef.current) fileInputRef.current.value = ''
  }

  async function submit(event) {
    event.preventDefault()
    if (busy || disabled) return

    const text = body.trim()
    if (!text && !file) return

    setBusy(true)
    setFileError('')
    try {
      if (file) {
        await onUpload(file, text)
        clearFile()
      } else {
        await onSend(text)
      }
      setBody('')
      clearTimeout(stopTypingRef.current)
      lastTypingRef.current = 0
      onTyping?.(false)
      textareaRef.current?.focus()
    } catch (uploadError) {
      setFileError(uploadError.message)
    } finally {
      setBusy(false)
    }
  }

  function handleKeyDown(event) {
    // Enter sends; Shift+Enter starts a new line.
    if (event.key === 'Enter' && !event.shiftKey) {
      event.preventDefault()
      submit(event)
    }
  }

  return (
    <form className="composer" onSubmit={submit}>
      {(error || fileError) && <div className="composer-error small">{fileError || error}</div>}

      {file && (
        <div className="composer-attachment small">
          <span>
            📎 {file.name} · {formatBytes(file.size)}
          </span>
          <button type="button" className="link-btn" onClick={clearFile}>
            Remove
          </button>
        </div>
      )}

      <div className="composer-row">
        <label className="composer-attach" title="Attach an image">
          <span aria-hidden="true">📎</span>
          <span className="visually-hidden">Attach an image</span>
          <input
            ref={fileInputRef}
            type="file"
            accept={ACCEPTED_IMAGE_TYPES}
            onChange={chooseFile}
            disabled={disabled || busy}
          />
        </label>

        <textarea
          ref={textareaRef}
          className="composer-input"
          rows={1}
          value={body}
          placeholder={file ? 'Add a caption (optional)…' : 'Write a message…'}
          maxLength={4000}
          disabled={disabled || busy}
          onChange={(event) => {
            setBody(event.target.value)
            announceTyping()
          }}
          onKeyDown={handleKeyDown}
        />

        <button
          type="submit"
          className="btn composer-send"
          disabled={disabled || busy || (!body.trim() && !file)}
        >
          {busy ? '…' : 'Send'}
        </button>
      </div>
    </form>
  )
}
