/**
 * Inline SVG icons. Kept in one file, stroke-based and currentColor, so they
 * inherit text colour and add no network requests (the brief forbids webfonts
 * and icon libraries — the page must paint instantly).
 */

const base = {
  width: '1em',
  height: '1em',
  viewBox: '0 0 24 24',
  fill: 'none',
  stroke: 'currentColor',
  strokeWidth: 1.8,
  strokeLinecap: 'round',
  strokeLinejoin: 'round',
  'aria-hidden': true,
}

export function ShieldCheck(props) {
  return (
    <svg {...base} {...props}>
      <path d="M12 3l7 3v5c0 4.5-3 8.2-7 10-4-1.8-7-5.5-7-10V6l7-3z" />
      <path d="M9 12l2 2 4-4" />
    </svg>
  )
}

export function Handshake(props) {
  return (
    <svg {...base} {...props}>
      <path d="M3 12l3-3 4 3 2-2 2 2 4-3 3 3" />
      <path d="M12 12l2 2a1.5 1.5 0 0 0 2-2l-2-2" />
      <path d="M6 9v6M18 9v6" />
    </svg>
  )
}

export function Wallet(props) {
  return (
    <svg {...base} {...props}>
      <rect x="3" y="6" width="18" height="13" rx="2" />
      <path d="M3 10h18" />
      <circle cx="16.5" cy="14.5" r="1.2" />
    </svg>
  )
}

export function Truck(props) {
  return (
    <svg {...base} {...props}>
      <path d="M3 7h11v9H3z" />
      <path d="M14 10h4l3 3v3h-7z" />
      <circle cx="7" cy="18" r="1.6" />
      <circle cx="17.5" cy="18" r="1.6" />
    </svg>
  )
}

export function SplitRelease(props) {
  return (
    <svg {...base} {...props}>
      <path d="M12 4v6" />
      <path d="M12 10L7 16M12 10l5 6" />
      <circle cx="7" cy="18" r="2" />
      <circle cx="17" cy="18" r="2" />
      <circle cx="12" cy="4" r="1.4" />
    </svg>
  )
}

export function Lock(props) {
  return (
    <svg {...base} {...props}>
      <rect x="5" y="11" width="14" height="9" rx="2" />
      <path d="M8 11V8a4 4 0 0 1 8 0v3" />
      <path d="M12 15v2" />
    </svg>
  )
}

export function Scale(props) {
  return (
    <svg {...base} {...props}>
      <path d="M12 4v16M6 20h12" />
      <path d="M12 6l-6 2 3 5a3 3 0 0 1-6 0l3-5" />
      <path d="M12 6l6 2-3 5a3 3 0 0 0 6 0l-3-5" />
    </svg>
  )
}

export function Tag(props) {
  return (
    <svg {...base} {...props}>
      <path d="M4 4h7l9 9-7 7-9-9V4z" />
      <circle cx="8" cy="8" r="1.4" />
    </svg>
  )
}

export function Bolt(props) {
  return (
    <svg {...base} {...props}>
      <path d="M13 3L5 13h6l-1 8 8-11h-6l1-7z" />
    </svg>
  )
}

export function Eye(props) {
  return (
    <svg {...base} {...props}>
      <path d="M2 12s3.5-6 10-6 10 6 10 6-3.5 6-10 6-10-6-10-6z" />
      <circle cx="12" cy="12" r="2.5" />
    </svg>
  )
}

export function Check(props) {
  return (
    <svg {...base} {...props}>
      <path d="M20 6L9 17l-5-5" />
    </svg>
  )
}

export function Headset(props) {
  return (
    <svg {...base} {...props}>
      <path d="M4 13v-1a8 8 0 0 1 16 0v1" />
      <rect x="3" y="13" width="4" height="6" rx="1.5" />
      <rect x="17" y="13" width="4" height="6" rx="1.5" />
      <path d="M20 19a4 4 0 0 1-4 3h-2" />
    </svg>
  )
}
