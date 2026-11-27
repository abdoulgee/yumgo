import LegalPage from '../../components/LegalPage'
import { site } from '../../config/site'

export default function PaymentPolicy() {
  return (
    <LegalPage
      title="Crypto Payment Policy"
      updated="2026-01-15"
      summary="Exactly how money moves through an escrow: what you send, when, who confirms it, and what happens if something goes wrong."
      sections={[
        {
          heading: 'Supported currencies and networks',
          body: [
            <p key="1">
              We accept BTC on Bitcoin, ETH and USDC on Ethereum, and USDT on either Ethereum
              (ERC20) or Tron (TRC20). The network is shown next to the address every time one is
              displayed.
            </p>,
            <p key="2">
              <strong>
                Funds sent on a network we did not ask for cannot be recovered.
              </strong>{' '}
              This is a property of the blockchains involved, not a policy choice.
            </p>,
          ],
        },
        {
          heading: 'Pay the full amount, once',
          body: [
            <p key="1">
              The buyer sends <strong>100% of the escrow amount in a single transfer</strong>.
              Partial payments and multiple transfers cannot be matched to an escrow
              automatically and will delay confirmation while we sort them out by hand.
            </p>,
            <p key="2">
              Network fees are paid by the sender and must not be deducted from the amount. If
              the amount that arrives is short, the escrow stays unfunded.
            </p>,
          ],
        },
        {
          heading: 'Confirmation is manual',
          body: [
            <p key="1">
              After sending, the buyer marks the payment as sent. An Escrow Admin then checks the
              receiving wallet and either confirms or rejects the deposit. The escrow only becomes
              active on confirmation &mdash; a seller should not deliver before then.
            </p>,
            <p key="2">
              If we cannot find the payment, the deposit is rejected with a reason and the escrow
              returns to awaiting funding so the buyer can try again or contact support.
            </p>,
          ],
        },
        {
          heading: 'Release in two halves',
          body: [
            <p key="1">
              Once delivery is agreed, an Escrow Admin pays the seller the{' '}
              <strong>first 50%</strong> and records it. The remaining balance stays in escrow
              and is shown on the escrow page. When both sides are satisfied, the Admin pays the{' '}
              <strong>final 50%</strong> and the escrow completes.
            </p>,
            <p key="2">
              We hold the funds, so we make every payout. A recorded release cannot be withdrawn.
              Where the amount does not divide evenly, the remainder goes with the final half, so
              the two releases always add up to exactly the amount deposited.
            </p>,
          ],
        },
        {
          heading: 'Who can do what',
          body: [
            <ul key="1">
              <li>Only the <strong>buyer</strong> declares that a payment has been sent.</li>
              <li>
                Only an <strong>Escrow Admin</strong> confirms a deposit, pays the seller, and
                closes an escrow.
              </li>
              <li>
                Neither the buyer nor the seller can release funds or end an escrow. If you
                disagree about delivery, raise it in the escrow chat and an Admin will decide.
              </li>
            </ul>,
          ],
        },
        {
          heading: 'Refunds',
          body: [
            <p key="1">
              Where an escrow is cancelled after funding, the unreleased balance is returned to
              the buyer&rsquo;s nominated address, less network fees. Amounts already released to
              the seller are not reversible by us.
            </p>,
          ],
        },
        {
          heading: 'Mistakes we cannot fix',
          body: [
            <p key="1">
              We cannot recover funds sent to the wrong address, sent on the wrong network, sent
              without a required memo, or sent after an escrow has expired or been cancelled.
              Check the address, the network and the amount before you send.
            </p>,
          ],
        },
        {
          heading: 'Segregation',
          body: [
            <p key="1">
              Escrowed funds are held separately from {site.name}&rsquo;s operating funds. They
              are not lent, staked, or used to meet our own obligations. Every deposit and release
              is recorded in a payment log visible to both parties.
            </p>,
          ],
        },
      ]}
    />
  )
}
