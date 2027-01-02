import { Link, Outlet } from 'react-router-dom'
import WakingNotice from './WakingNotice'

export default function Layout() {
  return (
    <>
      <a
        href="#main"
        className="sr-only focus:not-sr-only focus:fixed focus:top-3 focus:left-3 focus:z-50 focus:bg-ink focus:px-4 focus:py-3 focus:text-paper"
      >
        Skip to content
      </a>
      <header className="border-b-2 border-ink px-6 py-4">
        <nav aria-label="Main" className="flex flex-wrap gap-6">
          <Link to="/" className="font-bold">
            HeardRight
          </Link>
          <Link to="/app" className="underline underline-offset-4">
            Test a page
          </Link>
        </nav>
      </header>
      <WakingNotice />
      <main id="main" tabIndex={-1} className="px-6 py-12 outline-none focus-visible:shadow-none">
        <Outlet />
      </main>
    </>
  )
}
