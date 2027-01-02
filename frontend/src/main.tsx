import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { BrowserRouter, Route, Routes } from 'react-router-dom'
import '@fontsource-variable/anek-telugu/standard.css'
import '@fontsource-variable/anek-devanagari/standard.css'
import '@fontsource-variable/anek-tamil/standard.css'
import '@fontsource-variable/atkinson-hyperlegible-next'
import './index.css'
import './look.css'
import './calm'
import Layout from './Layout'
import Choose from './pages/Choose'
import Landing from './pages/Landing'
import NotFound from './pages/NotFound'
import ReportPage from './pages/ReportPage'
import RunPage from './pages/RunPage'

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <BrowserRouter>
      <Routes>
        <Route index element={<Landing />} />
        <Route element={<Layout />}>
          <Route path="app" element={<Choose />} />
          <Route path="run/:id" element={<RunPage />} />
          <Route path="report/:id" element={<ReportPage />} />
          <Route path="*" element={<NotFound />} />
        </Route>
      </Routes>
    </BrowserRouter>
  </StrictMode>,
)
