import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import "./App.css"
import { routerProvider } from './routes'

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    { routerProvider() }
  </StrictMode>,
)
