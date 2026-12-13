import React from 'react'
import ReactDOM from 'react-dom/client'
import App from './App.tsx'
import './index.css'
import { connectWebSocket, disconnectWebSocket } from './store/jasperStore'

ReactDOM.createRoot(document.getElementById('root')!).render(
  <React.StrictMode>
    <App />
  </React.StrictMode>,
)

// Register Service Worker (PWA)
if ('serviceWorker' in navigator) {
  window.addEventListener('load', () => {
    navigator.serviceWorker.register('/sw.js')
      .then((reg) => {
        console.log('[JASPER] SW registered:', reg.scope);
      })
      .catch((err) => {
        console.log('[JASPER] SW registration failed:', err);
      });
  });
}

// Connect WebSocket on app load
connectWebSocket();

// Cleanup on page unload
window.addEventListener('beforeunload', () => {
  disconnectWebSocket();
});
