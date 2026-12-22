import { useRef } from 'react'
import { Navigate, useNavigate } from 'react-router-dom'
import AuthBox from '../components/AuthBox'
import { api } from '../lib/api'
import { useFlash } from '../lib/flash'
import { useSession } from '../lib/session'
import { useTitle } from '../lib/useTitle'

export default function Register() {
  useTitle('First-Time Register')
  const { loading, accountExists, refresh } = useSession()
  const { flash } = useFlash()
  const navigate = useNavigate()
  // Set while submitting, so the "account exists" redirect below doesn't fire (and drop the
  // flash message) when refresh() flips accountExists before our own navigate() runs.
  const justRegistered = useRef(false)

  if (loading) return null
  if (accountExists && !justRegistered.current) return <Navigate to="/login" replace />

  async function onSubmit(event) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    try {
      const { message } = await api.register(form.get('username').trim(), form.get('password'))
      justRegistered.current = true
      await refresh()
      navigate('/login', { state: { flash: [message] } })
    } catch (error) {
      flash(error.message)
    }
  }

  return (
    <AuthBox>
      <p className="flex items-center justify-center">CREATE AN ACCOUNT</p>
      <form method="post" onSubmit={onSubmit}>
        <p>
          <label htmlFor="username">Username</label>
        </p>
        <input name="username" id="username" required autoComplete="username" />

        <p>
          <label htmlFor="password">Password</label>
        </p>
        <input type="password" name="password" id="password" required autoComplete="new-password" />

        <div className="mt-5 flex items-center justify-center">
          <button type="submit" className="text-center">
            Create Account
          </button>
        </div>
      </form>
    </AuthBox>
  )
}
