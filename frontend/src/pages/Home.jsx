import Button from '../components/Button'
import { site, trust, formatNumber } from '../config/site'
import {
  ShieldCheck,
  Handshake,
  Wallet,
  Truck,
  SplitRelease,
  Lock,
  Scale,
  Tag,
  Eye,
  Check,
  Headset,
  Bolt,
} from '../components/Icons'

const STEPS = [
  {
    icon: Handshake,
    title: 'Agree the terms',
    body: 'Buyer and seller settle on the item, the price and the inspection window before anything moves.',
  },
  {
    icon: Wallet,
    title: 'Buyer pays in full',
    body: `The buyer sends 100% of the amount to a ${site.name} address. An Escrow Admin confirms the deposit before anything ships.`,
  },
  {
    icon: Truck,
    title: 'Seller delivers',
    body: 'With the funds confirmed and held, the seller ships the goods or transfers the asset.',
  },
  {
    icon: SplitRelease,
    title: 'Released in two halves',
    body: 'The buyer releases 50% on receipt, then the final 50% once satisfied. If something is wrong, our dispute team steps in.',
  },
]

const FEATURES = [
  {
    icon: Lock,
    title: 'Funds held, not spent',
    body: 'Escrowed crypto sits in segregated wallets. It is never lent, staked or used for operations — simply held until the deal resolves.',
  },
  {
    icon: Scale,
    title: 'Disputes decided on evidence',
    body: 'Both sides submit their case against the terms agreed up front. Nothing is released until a decision is made.',
  },
  {
    icon: Tag,
    title: 'One clear fee',
    body: 'A flat percentage charged on release. No listing fees, no monthly minimum, nothing deducted if the deal is cancelled.',
  },
  {
    icon: Eye,
    title: 'Every step on the record',
    body: 'Each state change is logged and visible to both parties, so the balance held and what happens next are never in doubt.',
  },
  {
    icon: Bolt,
    title: 'No KYC to get started',
    body: 'A username, an email and a password. No phone verification and no document upload to open an account.',
  },
  {
    icon: Headset,
    title: 'Real people on disputes',
    body: 'A dispute team reviews the agreed terms alongside what was delivered — funds stay put until the case is settled.',
  },
]

const COINS = ['Bitcoin', 'Ethereum', 'USDT', 'USDC', 'Tron']

const REVIEWS = [
  {
    stars: 5,
    body: `First time buying hardware from a stranger online. ${site.name} held the funds until it arrived and worked — released it in two clicks. Exactly what escrow should feel like.`,
    name: 'Marcus T.',
    meta: 'Buyer · Hardware',
  },
  {
    stars: 5,
    body: 'As a seller I finally stopped worrying about chargebacks. The buyer funds up front, I ship, I get paid. The staged release keeps everyone honest.',
    name: 'Lena K.',
    meta: 'Seller · Digital goods',
  },
  {
    stars: 5,
    body: `Had one dispute in three years and the team actually read the terms we agreed. Decision was fair and the money never moved until it was settled.`,
    name: 'Devon R.',
    meta: 'Buyer · Collectibles',
  },
]

function Stat({ value, label }) {
  return (
    <div className="stat">
      <div className="stat-value">{value}</div>
      <div className="stat-label">{label}</div>
    </div>
  )
}

function Stars({ count }) {
  return (
    <div className="review-stars" aria-label={`${count} out of 5 stars`}>
      {'★'.repeat(count)}
      {'☆'.repeat(5 - count)}
    </div>
  )
}

export default function Home() {
  return (
    <>
      {/* --- Hero --- */}
      <section className="hero">
        <div className="wrap">
          <div className="hero-grid">
            <div>
              <span className="hero-badge">{trust.since}</span>
              <h1>Crypto deals that close, or your money comes back.</h1>
              <p className="hero-sub">
                {site.name} holds the buyer&rsquo;s crypto until the seller delivers. Neither side
                has to go first, and neither side can walk away with both the goods and the money.
              </p>
              <div className="hero-actions">
                <Button to="/register">Create a free account</Button>
                <Button to="/login" variant="secondary">
                  Log in
                </Button>
              </div>
              <p className="hero-note">
                <ShieldCheck style={{ color: 'var(--accent)', width: 16, height: 16 }} />
                No KYC. No phone number. Funds held in segregated wallets.
              </p>

              <div className="coins" aria-label="Supported cryptocurrencies">
                {COINS.map((c) => (
                  <span className="coin-chip" key={c}>
                    <span className="coin-dot" aria-hidden="true" />
                    {c}
                  </span>
                ))}
              </div>
            </div>

            <div className="hero-visual">
              <div className="flowcard" role="img" aria-label="Example escrow moving through its stages">
                <div className="flowcard-head">
                  <strong>Escrow #YMG-4821</strong>
                  <span className="flowcard-secured">
                    <Lock style={{ width: 14, height: 14 }} />
                    Secured
                  </span>
                </div>

                <div className="flowstep is-done">
                  <span className="flowstep-icon">
                    <Check />
                  </span>
                  <div>
                    <div className="flowstep-title">Buyer funded escrow</div>
                    <div className="flowstep-meta">Deposit confirmed by Escrow Admin</div>
                  </div>
                </div>

                <div className="flowstep is-done">
                  <span className="flowstep-icon">
                    <Check />
                  </span>
                  <div>
                    <div className="flowstep-title">Seller delivered</div>
                    <div className="flowstep-meta">Item marked shipped &amp; received</div>
                  </div>
                </div>

                <div className="flowstep">
                  <span className="flowstep-icon">
                    <SplitRelease />
                  </span>
                  <div>
                    <div className="flowstep-title">Release in two halves</div>
                    <div className="flowstep-meta">50% on receipt · 50% once satisfied</div>
                  </div>
                </div>

                <div className="flowcard-amount">
                  <span>Amount held</span>
                  <strong>1.20 BTC</strong>
                </div>
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* --- Assurance strip --- */}
      <div className="assurance">
        <div className="wrap assurance-inner">
          <span className="assurance-item">
            <ShieldCheck /> Segregated escrow wallets
          </span>
          <span className="assurance-item">
            <Scale /> Evidence-based dispute resolution
          </span>
          <span className="assurance-item">
            <Eye /> Every state change logged
          </span>
          <span className="assurance-item">
            <Lock /> Funds never lent or staked
          </span>
        </div>
      </div>

      {/* --- Stats --- */}
      <section className="section">
        <div className="wrap">
          <div className="stats stats--4">
            <Stat value={trust.years} label="In operation" />
            <Stat value={site.foundedYear} label="Trading since" />
            <Stat value={formatNumber(site.reviewCount)} label="Reviews" />
            <Stat value={trust.score} label="Average rating" />
          </div>
        </div>
      </section>

      {/* --- How it works --- */}
      <section className="section section--alt" id="how-it-works">
        <div className="wrap">
          <div className="section-head">
            <span className="eyebrow">How it works</span>
            <h2>Four steps. The money only moves when both sides are satisfied.</h2>
            <p>
              No one has to trust a stranger — they only have to trust the process, which has run the
              same way {trust.since.toLowerCase()}.
            </p>
          </div>

          <div className="grid grid--4">
            {STEPS.map((step, index) => {
              const Icon = step.icon
              return (
                <div className="step" key={step.title}>
                  <span className="step-icon">
                    <Icon />
                  </span>
                  <h3>
                    {index + 1}. {step.title}
                  </h3>
                  <p>{step.body}</p>
                </div>
              )
            })}
          </div>
        </div>
      </section>

      {/* --- Why Yumgo --- */}
      <section className="section" id="fees">
        <div className="wrap">
          <div className="section-head">
            <span className="eyebrow">Why {site.name}</span>
            <h2>Built so the right party ends up with the money</h2>
            <p>Everything about the platform is arranged around one job: holding funds safely until a deal is genuinely done.</p>
          </div>

          <div className="grid grid--3">
            {FEATURES.map((f) => {
              const Icon = f.icon
              return (
                <div className="step" key={f.title}>
                  <span className="step-icon">
                    <Icon />
                  </span>
                  <h3>{f.title}</h3>
                  <p>{f.body}</p>
                </div>
              )
            })}
          </div>
        </div>
      </section>

      {/* --- Testimonials --- */}
      <section className="section section--alt" id="reviews">
        <div className="wrap">
          <div className="section-head">
            <span className="eyebrow">What traders say</span>
            <h2>Rated {trust.score} across {trust.reviews}</h2>
            <p>Buyers and sellers who let {site.name} hold the middle of the deal.</p>
          </div>

          <div className="reviews">
            {REVIEWS.map((r) => (
              <div className="review" key={r.name}>
                <Stars count={r.stars} />
                <p className="review-body">&ldquo;{r.body}&rdquo;</p>
                <div className="review-foot">
                  <span className="review-avatar" aria-hidden="true">
                    {r.name.charAt(0)}
                  </span>
                  <div>
                    <div className="review-name">{r.name}</div>
                    <div className="review-meta">{r.meta}</div>
                  </div>
                </div>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* --- FAQ --- */}
      <section className="section" id="faq">
        <div className="wrap">
          <div className="section-head">
            <span className="eyebrow">FAQ</span>
            <h2>Frequently asked questions</h2>
            <p>The questions we have answered most often over the years.</p>
          </div>

          <div className="faq">
            {FAQS.map((item) => (
              <details key={item.q}>
                <summary>{item.q}</summary>
                <div className="faq-answer">
                  <p>{item.a}</p>
                </div>
              </details>
            ))}
          </div>
        </div>
      </section>

      {/* --- Closing call to action --- */}
      <section className="section">
        <div className="wrap">
          <div className="cta-band">
            <h2>Ready to trade safely?</h2>
            <p>
              Join the buyers and sellers who have rated us {trust.score} across {trust.reviews}. Open
              an account and start your first escrow in minutes.
            </p>
            <Button to="/register" variant="secondary">
              Create your free account
            </Button>
          </div>
        </div>
      </section>
    </>
  )
}

const FAQS = [
  {
    q: `How long has ${site.name} been operating?`,
    a: `${trust.since}. That is ${trust.years} of continuous operation as a crypto escrow service, across ${formatNumber(site.reviewCount)} reviews from buyers and sellers.`,
  },
  {
    q: 'Which cryptocurrencies do you support?',
    a: 'Bitcoin, Ethereum and the major stablecoins on Ethereum and Tron. The full list, with network options, is shown when you open a transaction.',
  },
  {
    q: 'How does payment actually work?',
    a: `You send the full amount to the ${site.name} address shown for your currency, in one transfer. An Escrow Admin verifies the deposit by hand and marks the escrow active. When you have the goods you release the first 50%, and the final 50% once you are satisfied. The balance still held is shown on the escrow at every stage.`,
  },
  {
    q: 'Why is the release split into two halves?',
    a: 'It gives both sides a staged commitment. The seller sees good faith as soon as the goods arrive, and the buyer keeps leverage until everything is as agreed. Neither half can be released by the seller.',
  },
  {
    q: 'What does escrow cost?',
    a: 'A flat percentage of the transaction value, taken only when funds are released. Buyer and seller agree who pays the fee before the transaction starts. There is no charge for opening or cancelling.',
  },
  {
    q: 'What happens if there is a dispute?',
    a: 'Funds stay in escrow. Both sides submit evidence, and our dispute team reviews the agreed terms alongside what was delivered. Nothing is released until the case is decided.',
  },
  {
    q: 'Do I need to verify my identity?',
    a: 'No. Registration takes a username, an email address and a password. There is no phone verification and no KYC document upload to open an account.',
  },
  {
    q: 'Can I cancel a transaction?',
    a: 'Either party can cancel at any point before the deposit is confirmed. Once the platform is holding funds, cancelling is handled by an Escrow Admin, because it means arranging a refund.',
  },
  {
    q: 'How do I know my funds are safe?',
    a: `Escrowed funds are held separately from operating funds and are never lent out. Every state change is logged and visible to both sides, which is how we have run since ${site.foundedYear}.`,
  },
]
