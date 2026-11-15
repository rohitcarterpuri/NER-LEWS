import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import './index.css'
import App from './App'
import { queueReport, syncQueue, listQueue, setToken } from './api'

// QA hook used by scripts/cdp.py to exercise the offline queue in a real browser
;(window as any).__lews = { queueReport, syncQueue, listQueue, setToken }

createRoot(document.getElementById('root')!).render(<StrictMode><App /></StrictMode>)
