import Button from '../components/Button'
import Panel from '../components/Panel'

export default function NotFound() {
  return (
    <div className="section">
      <div className="wrap">
        <Panel title="Page not found" narrow>
          <p>The page you asked for does not exist, or it has moved.</p>
          <Button to="/">Back to home</Button>
        </Panel>
      </div>
    </div>
  )
}
