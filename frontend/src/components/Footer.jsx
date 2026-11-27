import { Link } from 'react-router-dom'

import { site, trust } from '../config/site'
import logoUrl from '../../letter-y.png'

export default function Footer() {
  const year = new Date().getFullYear()

  return (
    <footer className="footer">
      <div className="wrap">
        <div className="footer-cols">
          <div>
            <span className="footer-brand">
              <img src={logoUrl} alt="" aria-hidden="true" />
              <span>{site.name}</span>
            </span>
            <p>
              {site.tagline}. {trust.since} — {trust.years} of holding buyer and seller funds
              safely, rated {trust.score} across {trust.reviews}.
            </p>
          </div>

          <div>
            <h4>Platform</h4>
            <ul>
              <li>
                <Link to="/#how-it-works">How it works</Link>
              </li>
              <li>
                <Link to="/#fees">Fees</Link>
              </li>
              <li>
                <Link to="/#faq">FAQ</Link>
              </li>
              <li>
                <Link to="/crypto-payment-policy">Crypto Payment Policy</Link>
              </li>
            </ul>
          </div>

          <div>
            <h4>Account</h4>
            <ul>
              <li>
                <Link to="/register">Create account</Link>
              </li>
              <li>
                <Link to="/login">Log in</Link>
              </li>
              <li>
                <Link to="/dashboard">Dashboard</Link>
              </li>
            </ul>
          </div>

          <div>
            <h4>Support</h4>
            <ul>
              <li>
                <a href={`mailto:${site.supportEmail}`}>{site.supportEmail}</a>
              </li>
              <li>
                <Link to="/crypto-payment-policy">Payment help</Link>
              </li>
              <li>
                <Link to="/contact">Contact</Link>
              </li>
              <li>
                <Link to="/terms">Terms of Service</Link>
              </li>
              <li>
                <Link to="/privacy">Privacy Policy</Link>
              </li>
            </ul>
          </div>
        </div>

        <div className="footer-legal">
          <span>
            &copy; {site.foundedYear}&ndash;{year} {site.name}. All rights reserved.
          </span>
          <span>Escrow services involve risk. Read the terms before funding a transaction.</span>
        </div>
      </div>
    </footer>
  )
}
