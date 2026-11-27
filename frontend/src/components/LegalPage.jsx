import { Link } from 'react-router-dom'

import { site } from '../config/site'
import { formatDate } from '../utils/format'

/**
 * Shared shell for Terms, Privacy and the Crypto Payment Policy.
 *
 * `sections` is a list of `{ heading, body }`, where `body` is an array of
 * paragraphs or JSX. Keeping the three documents on one component means the
 * effective date and the cross-links stay consistent between them.
 */
export default function LegalPage({ title, summary, updated, sections }) {
  return (
    <div className="section">
      <div className="wrap">
        <nav className="breadcrumb small">
          <Link to="/">Home</Link>
          <span aria-hidden="true">›</span>
          <span className="muted">{title}</span>
        </nav>

        <article className="legal">
          <h1>{title}</h1>
          <p className="legal-meta small muted">
            {site.name} &middot; Effective {formatDate(updated)}
          </p>
          {summary && <p className="legal-summary">{summary}</p>}

          <nav className="legal-toc" aria-label="On this page">
            <ol>
              {sections.map((section, index) => (
                <li key={section.heading}>
                  <a href={`#s${index + 1}`}>{section.heading}</a>
                </li>
              ))}
            </ol>
          </nav>

          {sections.map((section, index) => (
            <section key={section.heading} id={`s${index + 1}`}>
              <h2>
                {index + 1}. {section.heading}
              </h2>
              {section.body.map((paragraph, paragraphIndex) => (
                <div key={paragraphIndex}>{paragraph}</div>
              ))}
            </section>
          ))}

          <hr />
          <p className="small muted">
            Questions about this document? Email{' '}
            <a href={`mailto:${site.supportEmail}`}>{site.supportEmail}</a> or use the{' '}
            <Link to="/contact">contact form</Link>.
          </p>
        </article>
      </div>
    </div>
  )
}
