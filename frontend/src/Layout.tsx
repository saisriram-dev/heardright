import { Link, Outlet } from 'react-router-dom'
import CalmButton from './CalmButton'
import WakingNotice from './WakingNotice'
import Background from './Background'

export default function Layout() {
  return (
    <>
      <Background />
      <a
        href="#main"
        className="sr-only focus:not-sr-only focus:fixed focus:top-3 focus:left-3 focus:z-50 focus:bg-ink focus:px-4 focus:py-3 focus:text-paper"
      >
        Skip to content
      </a>
      <header className="site-header">
        <nav aria-label="Main">
          <Link to="/" className="brand">
            HeardRight
          </Link>
          <Link to="/app" className="pill">
            Test a page
          </Link>
        </nav>
        <CalmButton />
      </header>
      <WakingNotice />
      <main id="main" tabIndex={-1} className="px-6 py-12 outline-none focus-visible:shadow-none">
        <Outlet />
      </main>
    </>
  )
}
