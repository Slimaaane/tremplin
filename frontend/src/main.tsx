import { QueryClientProvider } from '@tanstack/react-query'
import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { BrowserRouter } from 'react-router-dom'
import { cache } from './api'
import App from './App'
import { Messages } from './composants/base'
import './styles.css'

createRoot(document.getElementById('racine')!).render(
  <StrictMode>
    <QueryClientProvider client={cache}>
      <BrowserRouter>
        <Messages><App /></Messages>
      </BrowserRouter>
    </QueryClientProvider>
  </StrictMode>,
)
