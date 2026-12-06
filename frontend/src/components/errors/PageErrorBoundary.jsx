import React from 'react';

export class PageErrorBoundary extends React.Component {
  constructor(props) {
    super(props);
    this.state = { error: null };
  }

  static getDerivedStateFromError(error) {
    return { error };
  }

  componentDidCatch(error, info) {
    console.error('Panel page error:', error, info);
    const message = String(error?.message || error || '');
    if (/dynamically imported module|loading chunk|importing a module script|is not a function/i.test(message)) {
      const currentAsset = document.querySelector('script[type="module"]')?.src || 'current-build';
      const retryKey = `masspanel-runtime-retry:${currentAsset}`;
      if (!window.sessionStorage.getItem(retryKey)) {
        window.sessionStorage.setItem(retryKey, '1');
        window.location.reload();
      }
    }
  }

  componentDidUpdate(previousProps) {
    if (this.state.error && previousProps.resetKey !== this.props.resetKey) {
      this.setState({ error: null });
    }
  }

  render() {
    if (!this.state.error) return this.props.children;
    return (
      <section className="table-area page-recovery" role="alert">
        <h1>This page could not be displayed</h1>
        <p>{String(this.state.error?.message || 'An unexpected interface error occurred.')}</p>
        <div className="page-actions"><button className="secondary" type="button" onClick={() => window.location.reload()}>Reload this page</button><button className="primary" type="button" onClick={this.props.onRecover}>Back to overview</button></div>
      </section>
    );
  }
}
