import { site, trust } from '../config/site'
import { ShieldCheck, Lock, Scale, Eye } from './Icons'

const POINTS = [
  {
    icon: ShieldCheck,
    title: 'Funds held safely',
    body: 'The buyer’s crypto sits in a segregated escrow wallet until the deal is done.',
  },
  {
    icon: Lock,
    title: 'Never lent or staked',
    body: 'Escrowed funds are held, not spent. They only move when both sides are satisfied.',
  },
  {
    icon: Scale,
    title: 'Fair dispute resolution',
    body: 'If something goes wrong, a real team decides on the evidence and the agreed terms.',
  },
  {
    icon: Eye,
    title: 'Nothing hidden',
    body: 'Every state change is logged and visible to both parties from start to finish.',
  },
]

/** Reassurance rail shown beside the login / register forms. */
export default function AuthAside({ heading }) {
  return (
    <div className="auth-aside">
      <span className="eyebrow">{trust.since}</span>
      <h2>{heading}</h2>
      <p className="muted">
        {site.name} has held the middle of buyer–seller crypto deals for {trust.years}, rated{' '}
        {trust.score} across {trust.reviews}.
      </p>

      <ul className="auth-points">
        {POINTS.map((p) => {
          const Icon = p.icon
          return (
            <li key={p.title}>
              <Icon />
              <span>
                <strong>{p.title}.</strong> {p.body}
              </span>
            </li>
          )
        })}
      </ul>
    </div>
  )
}
