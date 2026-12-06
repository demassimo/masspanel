import React from 'react';
import { createRoot } from 'react-dom/client';
import App from './app/App.jsx';
import { PanelErrorBoundary } from './components/errors/PanelErrorBoundary.jsx';
import './styles.css';
import './roles.css';
import './design.css';
import './hosting.css';
import './backup.css';
import './apps.css';
import './panel-v2.css';
import './workspace.css';
import './store-code.css';
import './drawer-scroll.css';
import './mail-security.css';
import './storage.css';

const root = document.getElementById('root');
if (!root) throw new Error('MassPanel root element is missing.');
createRoot(root).render(<PanelErrorBoundary><App /></PanelErrorBoundary>);

import './cloudflare.css';
import './settings-actions.css';
import './ui/tokens.css';
import './ui/base.css';
import './ui/layout.css';
import './ui/controls.css';
import './ui/dialogs.css';
import './ui/features.css';

import './ui/motion.css';
