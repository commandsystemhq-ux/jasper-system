/**
 * main.jsx — Application entry point.
 *
 * HashRouter is used on purpose: the built `dist/` can be opened from any
 * static host (GitHub Pages, a Python http.server, file://) without
 * server-side rewrite rules, because the route lives after the `#`.
 */
import React from 'react';
import { createRoot } from 'react-dom/client';
import { HashRouter } from 'react-router-dom';
import App from './App.jsx';
import './styles/index.css';

createRoot(document.getElementById('root')).render(
  <React.StrictMode>
    <HashRouter>
      <App />
    </HashRouter>
  </React.StrictMode>,
);
