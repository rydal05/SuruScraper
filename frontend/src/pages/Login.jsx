import { Link, Navigate, useNavigate } from 'react-router-dom'
import AuthBox from '../components/AuthBox'
import { api } from '../lib/api'
import { useFlash } from '../lib/flash'
import { useSession } from '../lib/session'
import { useTitle } from '../lib/useTitle'

export default function Login() {
  useTitle('Log In')
  const { loading, accountExists, refresh } = useSession()
  const { flash } = useFlash()
  const navigate = useNavigate()

  if (loading) return null
  if (!accountExists) return <Navigate to="/register" replace />

  async function onSubmit(event) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    try {
      await api.login(form.get('username').trim(), form.get('password'))
      await refresh()
      navigate('/')
    } catch (error) {
      flash(error.message)
    }
  }

  return (
    <AuthBox>
      <form method="post" onSubmit={onSubmit}>
        <p className="flex items-center justify-center">SIGN IN</p>

        <label className="mt-5 flex" htmlFor="username">
          Username
        </label>
        <input className="flex" name="username" id="username" required autoComplete="username" />

        <label className="mt-5 flex" htmlFor="password">
          Password
        </label>
        <input
          className="flex"
          type="password"
          name="password"
          id="password"
          required
          autoComplete="current-password"
        />

        <div className="mt-5 flex items-center justify-center">
          <button type="submit" className="text-center">
            Log In
          </button>
        </div>
      </form>

      <div>
        <Link to="/forgot-password">Forgot your password?</Link>
      </div>
    </AuthBox>
  )
}
