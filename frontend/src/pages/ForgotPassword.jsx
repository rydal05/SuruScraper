import { Navigate, useNavigate } from 'react-router-dom'
import { api } from '../lib/api'
import { useFlash } from '../lib/flash'
import { useSession } from '../lib/session'
import { useTitle } from '../lib/useTitle'

export default function ForgotPassword() {
  useTitle('Forgot Password')
  const { loading, accountExists } = useSession()
  const { flash } = useFlash()
  const navigate = useNavigate()

  if (loading) return null
  if (!accountExists) return <Navigate to="/register" replace />

  async function onSubmit(event) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    try {
      const { message } = await api.forgotPassword(form.get('username').trim())
      navigate('/login', { state: { flash: [message] } })
    } catch (error) {
      flash(error.message)
    }
  }

  return (
    <section>
      <div>
        <p>Recovery</p>
        <h2>Reset access without leaving the app.</h2>
        <p>
          The current flow generates a temporary password and shows it in the UI. You can later swap this for
          email delivery or a logging hook.
        </p>
      </div>
      <form method="post" onSubmit={onSubmit}>
        <label htmlFor="username">Username</label> <input name="username" id="username" required autoComplete="username" />{' '}
        <button type="submit">Generate Temporary Password</button>
      </form>
    </section>
  )
}
