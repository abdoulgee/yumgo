import { useEffect, useRef, useState } from 'react'

/** Read-only value with a copy button — used for the invitation link. */
export default function CopyField({ value, label }) {
  const [copied, setCopied] = useState(false)
  const inputRef = useRef(null)
  const timerRef = useRef(null)

  useEffect(() => () => clearTimeout(timerRef.current), [])

  async function copy() {
    try {
      // navigator.clipboard needs a secure context; fall back to selecting.
      if (navigator.clipboard?.writeText) {
        await navigator.clipboard.writeText(value)
      } else {
        inputRef.current?.select()
        document.execCommand('copy')
      }
      setCopied(true)
      clearTimeout(timerRef.current)
      timerRef.current = setTimeout(() => setCopied(false), 2000)
    } catch {
      inputRef.current?.select()
    }
  }

  return (
    <div className="copy-field">
      {label && <span className="field-label">{label}</span>}
      <div className="copy-field-row">
        <input
          ref={inputRef}
          className="field-input mono"
          value={value}
          readOnly
          onFocus={(event) => event.target.select()}
          aria-label={label || 'Shareable link'}
        />
        <button type="button" className="btn btn--secondary copy-btn" onClick={copy}>
          {copied ? 'Copied' : 'Copy'}
        </button>
      </div>
    </div>
  )
}
