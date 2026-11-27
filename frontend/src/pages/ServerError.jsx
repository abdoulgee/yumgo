import Button from '../components/Button'
import Panel from '../components/Panel'
import { site } from '../config/site'

/** Rendered by the error boundary when something in the app throws. */
export default function ServerError({ requestId, onRetry }) {
  return (
    <div className="section">
      <div className="wrap">
        <Panel title="Something went wrong" narrow>
          <p>
            An unexpected error stopped this page from loading. Nothing you were doing has been
            lost &mdash; escrow funds and messages are unaffected.
          </p>

          {requestId && (
            <>
              <p className="small muted">Quote this reference if you contact support:</p>
              <p className="mono error-reference">{requestId}</p>
            </>
          )}

          <div className="admin-actions">
            {onRetry && <Button onClick={onRetry}>Try again</Button>}
            <Button to="/dashboard" variant="secondary">
              Back to My Escrows
            </Button>
          </div>

          <p className="field-hint">
            If this keeps happening, email{' '}
            <a href={`mailto:${site.supportEmail}`}>{site.supportEmail}</a>.
          </p>
        </Panel>
      </div>
    </div>
  )
}
