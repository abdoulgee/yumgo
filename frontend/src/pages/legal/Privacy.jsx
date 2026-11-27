import LegalPage from '../../components/LegalPage'
import { site } from '../../config/site'

export default function Privacy() {
  return (
    <LegalPage
      title="Privacy Policy"
      updated="2026-01-15"
      summary={`What ${site.name} collects, why, and how long we keep it. We ask for very little: no identity documents, no phone number, and no KYC to open an account.`}
      sections={[
        {
          heading: 'What we collect',
          body: [
            <ul key="1">
              <li>
                <strong>Account details</strong> — username, email address, and a bcrypt hash of
                your password. We never store the password itself.
              </li>
              <li>
                <strong>Escrow records</strong> — titles, descriptions, amounts, currencies and
                status history for escrows you take part in.
              </li>
              <li>
                <strong>Messages and attachments</strong> — the chat in each escrow, including
                images you upload.
              </li>
              <li>
                <strong>Payment records</strong> — the transaction references, addresses and
                hashes recorded against an escrow.
              </li>
              <li>
                <strong>Technical data</strong> — IP address, browser user agent and request
                timestamps, kept in server logs and against sessions.
              </li>
            </ul>,
            <p key="2">
              We do not ask for identity documents, a phone number, or a home address to open an
              account.
            </p>,
          ],
        },
        {
          heading: 'Why we hold it',
          body: [
            <p key="1">
              To run escrows, to let the parties and the Escrow Admin see what was agreed, to
              settle disputes, to detect fraud and abuse, and to meet legal obligations. The
              escrow chat and status history exist specifically so a dispute can be decided on a
              record neither party can quietly edit.
            </p>,
          ],
        },
        {
          heading: 'Who can see it',
          body: [
            <p key="1">
              Within an escrow, the buyer, the seller and the Escrow Admin can see the terms, the
              chat and the payment log. Nobody outside that escrow can, and the API refuses
              requests from non-members.
            </p>,
            <p key="2">
              Our staff can see escrow content when investigating a dispute, a report, or a
              payment. Staff actions that change anything are recorded in an audit log.
            </p>,
          ],
        },
        {
          heading: 'How long we keep it',
          body: [
            <p key="1">
              Escrow records, chat transcripts and payment logs are retained permanently as part
              of the financial and dispute record. Server logs are kept for a rolling 90 days.
              Expired sessions are deleted automatically.
            </p>,
          ],
        },
        {
          heading: 'Your choices',
          body: [
            <p key="1">
              You can ask for a copy of your data, ask us to correct it, or ask us to close your
              account. Closing an account does not remove escrow records that other people are
              party to, or that we are required to keep &mdash; those stay, because they are also
              the counterparty&rsquo;s record of a transaction.
            </p>,
            <p key="2">
              Email <a href={`mailto:${site.supportEmail}`}>{site.supportEmail}</a> to make a
              request.
            </p>,
          ],
        },
        {
          heading: 'Cookies',
          body: [
            <p key="1">
              We set two cookies, both strictly necessary: a session cookie that keeps you signed
              in, and a matching token used to protect against cross-site request forgery. We use
              no advertising or analytics cookies and no third-party trackers.
            </p>,
          ],
        },
        {
          heading: 'Security',
          body: [
            <p key="1">
              Passwords are hashed with bcrypt. Sessions are short-lived and rotate on use, so a
              stolen session token stops working quickly. Uploaded images are served only to
              members of the escrow they belong to. We serve the site over HTTPS.
            </p>,
            <p key="2">
              No system is perfect. If you find a vulnerability, please report it to{' '}
              <a href={`mailto:${site.supportEmail}`}>{site.supportEmail}</a> rather than
              disclosing it publicly, and we will work with you on it.
            </p>,
          ],
        },
      ]}
    />
  )
}
