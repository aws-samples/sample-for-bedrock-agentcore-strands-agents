import { createRoot } from 'react-dom/client'
import './index.css'
import App from './App.tsx'

// Note: StrictMode removed to prevent double-invocation of effects
// which causes duplicate DCV SDK connections and "Connection limit reached" error
createRoot(document.getElementById('root')!).render(
  <App />
)
