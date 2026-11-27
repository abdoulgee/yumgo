import LegalPage from '../../components/LegalPage'
import { site } from '../../config/site'

export default function Terms() {
  return (
    <LegalPage
      title="Terms of Service"
      updated="2026-01-15"
      summary={`These terms govern your use of ${site.name}. In plain terms: we hold crypto between a buyer and a seller, we release it when the buyer says so, and we decide disputes on the evidence both sides give us.`}
      sections={[
        {
          heading: 'What Yumgo does',
          body: [
            <p key="1">
              {site.name} is an escrow service. A buyer deposits the agreed amount with us, the
              seller delivers, and the buyer instructs us to release the funds. We are a neutral
              third party to the transaction and not a party to the underlying trade.
            </p>,
            <p key="2">
              We do not verify the goods or services being traded, we do not guarantee that a
              seller will deliver, and we do not provide investment, tax or legal advice.
            </p>,
          ],
        },
        {
          heading: 'Eligibility',
          body: [
            <p key="1">
              You must be at least 18 and legally able to enter a contract. You must not use
              {' '}{site.name} where doing so breaks the law that applies to you, and you must not
              use it to trade anything illegal, stolen, or prohibited by our policies.
            </p>,
          ],
        },
        {
          heading: 'Your account',
          body: [
            <p key="1">
              You are responsible for what happens under your account, including keeping your
              password secret. Tell us immediately if you think someone else has access.
            </p>,
            <p key="2">
              We may suspend an account where we reasonably believe it is being used for fraud,
              to break the law, or in breach of these terms. Where we can, we will say why.
            </p>,
          ],
        },
        {
          heading: 'How funds are held and released',
          body: [
            <p key="1">
              Funds are held for the parties, not on our own account. We do not lend, stake or
              otherwise use escrowed funds. See the{' '}
              <a href="/crypto-payment-policy">Crypto Payment Policy</a> for exactly how deposits
              and releases work.
            </p>,
            <p key="2">
              Releases are made in two halves on the buyer&rsquo;s instruction. An instruction to
              release cannot be withdrawn once given.
            </p>,
          ],
        },
        {
          heading: 'Fees',
          body: [
            <p key="1">
              Our fee is a flat percentage of the escrow amount, charged on release, and agreed
              between buyer and seller before the escrow starts. Network fees are separate and
              are paid by whoever sends the transfer.
            </p>,
          ],
        },
        {
          heading: 'Disputes',
          body: [
            <p key="1">
              If the parties disagree, funds stay in escrow. Both sides may submit evidence, and
              we decide on the terms agreed at the start against what was actually delivered.
              Our decision is final as far as the escrow is concerned; it does not affect any
              rights you have outside this platform.
            </p>,
          ],
        },
        {
          heading: 'Prohibited use',
          body: [
            <p key="1">
              You must not use {site.name} to launder money, finance terrorism, evade sanctions,
              or trade in stolen goods, weapons, controlled substances, or anything else
              prohibited by law. We report where we are legally required to.
            </p>,
            <p key="2">
              Attempting to move a deal off-platform to avoid escrow, or pressuring the other
              party to release funds early, may result in suspension.
            </p>,
          ],
        },
        {
          heading: 'Limits on our liability',
          body: [
            <p key="1">
              We are liable for failing to handle escrowed funds as described here. We are not
              liable for the quality, legality or delivery of what is being traded, for losses
              caused by you sending funds to the wrong address or network, or for losses arising
              from your own account being compromised.
            </p>,
            <p key="2">
              Nothing here limits liability that cannot be limited by law.
            </p>,
          ],
        },
        {
          heading: 'Changes to these terms',
          body: [
            <p key="1">
              We may update these terms. Material changes will be notified in the app before they
              take effect. Escrows already in progress continue under the terms in force when
              they were created.
            </p>,
          ],
        },
      ]}
    />
  )
}
