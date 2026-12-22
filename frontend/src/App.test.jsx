import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, describe, expect, it, vi } from 'vitest'
import App from './App'
import { FlashProvider } from './lib/flash'
import { SessionProvider } from './lib/session'

// Route table: "METHOD /path" -> [status, body]
function mockApi(routes) {
  globalThis.fetch = vi.fn(async (url, { method = 'GET' } = {}) => {
    const [status, body] = routes[`${method} ${url}`] ?? [404, { error: 'Not found.' }]
    return { ok: status < 400, status, json: async () => body }
  })
}

function renderAt(path) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <SessionProvider>
        <FlashProvider>
          <App />
        </FlashProvider>
      </SessionProvider>
    </MemoryRouter>,
  )
}

afterEach(() => vi.restoreAllMocks())

describe('App', () => {
  it('sends visitors to first-time register when no account exists', async () => {
    mockApi({ 'GET /api/auth/session': [200, { account_exists: false, user: null }] })
    renderAt('/')
    expect(await screen.findByText('CREATE AN ACCOUNT')).toBeInTheDocument()
  })

  it('sends visitors to login once an account exists', async () => {
    mockApi({ 'GET /api/auth/session': [200, { account_exists: true, user: null }] })
    renderAt('/settings')
    expect(await screen.findByText('SIGN IN')).toBeInTheDocument()
  })

  it('shows login errors as flash messages', async () => {
    mockApi({
      'GET /api/auth/session': [200, { account_exists: true, user: null }],
      'POST /api/auth/login': [401, { error: 'Incorrect password.' }],
    })
    renderAt('/login')
    await userEvent.type(await screen.findByLabelText('Username'), 'me')
    await userEvent.type(screen.getByLabelText('Password'), 'nope')
    await userEvent.click(screen.getByRole('button', { name: 'Log In' }))
    expect(await screen.findByText('Incorrect password.')).toBeInTheDocument()
  })

  it('lists wishlist items for a logged-in user', async () => {
    mockApi({
      'GET /api/auth/session': [200, { account_exists: true, user: { id: 1, username: 'me' } }],
      'GET /api/items': [
        200,
        { items: [{ id: 3, name: 'Figure', url: 'https://example.test/p/3', price: 1200, dateLastSeen: 'N/A' }] },
      ],
    })
    renderAt('/')
    expect(await screen.findByText('Figure')).toBeInTheDocument()
    expect(screen.getByText('1 items')).toBeInTheDocument()
    expect(screen.getByText('Log Out')).toBeInTheDocument()
  })

  it('adds an item from the Home page and shows the inferred site', async () => {
    mockApi({
      'GET /api/auth/session': [200, { account_exists: true, user: { id: 1, username: 'me' } }],
      'GET /api/items': [200, { items: [] }],
      'POST /api/items': [201, { message: 'Wishlist item added from suruga-ya.jp.', site: 'jp' }],
    })
    renderAt('/')
    await userEvent.type(await screen.findByLabelText('Product URL'), 'https://www.suruga-ya.jp/product/detail/1')
    await userEvent.click(screen.getByRole('button', { name: 'Add to Wishlist' }))
    expect(await screen.findByText('Wishlist item added from suruga-ya.jp.')).toBeInTheDocument()
    expect(screen.getByLabelText('Product URL')).toHaveValue('')
    const [, init] = fetch.mock.calls.find(([url, opts]) => url === '/api/items' && opts?.method === 'POST')
    expect(JSON.parse(init.body)).toEqual({ url: 'https://www.suruga-ya.jp/product/detail/1' })
  })

  it('no longer has an Add page', async () => {
    mockApi({
      'GET /api/auth/session': [200, { account_exists: true, user: { id: 1, username: 'me' } }],
      'GET /api/items': [200, { items: [] }],
    })
    renderAt('/create')
    expect(await screen.findByText('Scrape Now')).toBeInTheDocument()
    expect(screen.queryByRole('link', { name: 'Add' })).not.toBeInTheDocument()
  })
})
