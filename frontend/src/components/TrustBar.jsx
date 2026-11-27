import { site, trust } from '../config/site'

/** Dark strip under the header carrying the operating-history figures. */
export default function TrustBar() {
  return (
    <div className="trustbar">
      <div className="wrap trustbar-inner">
        <span>
          <strong>{trust.years}</strong> of escrow experience
        </span>
        <span>{trust.since}</span>
        <span>
          <strong>{trust.score}</strong> from {trust.reviews}
        </span>
        <span className="visually-hidden">
          {site.name} has operated since {site.foundedYear}.
        </span>
      </div>
    </div>
  )
}
