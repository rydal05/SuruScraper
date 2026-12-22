import { useEffect } from 'react'
import { Link, Outlet, useLocation, useNavigate } from 'react-router-dom'
import { api } from '../lib/api'
import { useFlash } from '../lib/flash'
import { authHome, useSession } from '../lib/session'

// Port of templates/base.html: sticky header, flash messages, page content, footer.
export default function Layout() {
  const { user, refresh } = useSession()
  const { messages } = useFlash()
  const navigate = useNavigate()
  const location = useLocation()

  // Each page used to be a full load; start every client-side navigation at the top too.
  useEffect(() => {
    window.scrollTo(0, 0)
  }, [location.key])

  async function logOut(event) {
    event.preventDefault()
    await api.logout()
    await refresh()
    navigate(authHome(true))
  }

  return (
    <div className="flex min-h-screen flex-col">
      <header className="sticky top-0 left-0 z-1000 w-full border-t-5 border-b-10 border-t-brand border-b-white bg-white shadow-[5px_5px_10px_rgba(0,0,0,0.3)]">
        <div className="grid grid-cols-[1fr_auto_1fr]">
          <div className="col-start-1 row-start-1 text-left">
            <p>hamburger here</p>
          </div>
          <div className="col-start-2 row-start-1 text-center">
            <p>SuruScraper</p>
          </div>
          <div className="col-start-3 row-start-1 text-right">
            <p>notif bell</p>
          </div>
          <nav className="col-start-2 row-start-2 space-x-1">
            <Link to="/">Home</Link>
            <Link to="/create">Add</Link>
            <Link to="/settings">Settings</Link>
            {user ? (
              <a href="/logout" onClick={logOut}>
                Log Out
              </a>
            ) : (
              <>
                <Link to="/register">Register</Link>
                <Link to="/login">Log In</Link>
              </>
            )}
          </nav>
        </div>
      </header>

      <main className="flex-1">
        {messages.map((message, index) => (
          <div key={index} className="flash">
            {message}
          </div>
        ))}
        <Outlet />
      </main>

      <footer className="w-full">
        <div className="h-[235px] w-full border-t-5 border-t-brand bg-footer-light">light grey box</div>
        <div className="h-[104px] w-full bg-footer-dark">dark gray actual bottom box</div>
      </footer>
    </div>
  )
}
