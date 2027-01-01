import { Component } from 'react'

// Without this, a bug in one screen would turn the whole page white. Now the user sees what to do next.
export default class ErrorBoundary extends Component {
  constructor(props) {
    super(props)
    this.state = { error: null }
  }
  static getDerivedStateFromError(error) {
    return { error }
  }
  componentDidCatch(error, info) {
    console.error('UI error:', error, info && info.componentStack)
  }
  render() {
    if (!this.state.error) return this.props.children
    return (
      <main className="auth-wrap" role="alert" data-testid="error-boundary">
        <h2>😕 Something went wrong on this screen</h2>
        <p>
          Your saved data is safe. Reload the page and try again. If it keeps happening, tell the project team what you
          were doing.
        </p>
        <div className="row">
          <button className="primary" onClick={() => window.location.reload()}>
            Reload the page
          </button>
          <button onClick={() => this.setState({ error: null })}>Try to continue</button>
        </div>
        <p className="muted small">
          Technical detail: {String(this.state.error && this.state.error.message).slice(0, 200)}
        </p>
      </main>
    )
  }
}
