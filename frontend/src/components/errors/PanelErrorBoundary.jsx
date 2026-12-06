import React from 'react';

export class PanelErrorBoundary extends React.Component {
  constructor(props) {
    super(props);
    this.state = { hasError: false, message: '' };
  }

  static getDerivedStateFromError(error) {
    return { hasError: true, message: String(error?.message || 'Panel initialization failed.') };
  }

  componentDidCatch(error, info) {
    console.error('Panel render error:', error, info);
  }

  render() {
    if (this.state.hasError) {
      return (
        <div
          className="loading"
          style={{
            justifyContent: 'center',
            alignItems: 'center',
            minHeight: '100vh',
            flexDirection: 'column',
            gap: '10px',
          }}
        >
          <h1>MassPanel error</h1>
          <p>There was an issue rendering the panel.</p>
          <small>{this.state.message}</small>
          <button className="primary" type="button" onClick={() => window.location.reload()}>
            Reload panel
          </button>
        </div>
      );
    }
    return this.props.children;
  }
}
