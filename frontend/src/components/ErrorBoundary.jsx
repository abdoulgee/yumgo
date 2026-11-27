import { Component } from 'react'

import ServerError from '../pages/ServerError'

/**
 * Catches render errors so a single broken component does not leave the user
 * staring at a blank page.
 *
 * React has no hook equivalent for this, so it stays a class.
 */
export default class ErrorBoundary extends Component {
  constructor(props) {
    super(props)
    this.state = { hasError: false }
  }

  static getDerivedStateFromError() {
    return { hasError: true }
  }

  componentDidCatch(error, info) {
    // Nothing is shipped anywhere in this build; the console is where a
    // developer will look, and the user gets a readable page either way.
    console.error('Unhandled UI error:', error, info)
  }

  render() {
    if (this.state.hasError) {
      return <ServerError onRetry={() => this.setState({ hasError: false })} />
    }
    return this.props.children
  }
}
