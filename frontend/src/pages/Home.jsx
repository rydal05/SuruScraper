import { useCallback, useEffect, useState } from 'react'
import { api } from '../lib/api'
import { useFlash } from '../lib/flash'
import { useSession } from '../lib/session'
import { formatLastSeen, formatPrice } from '../lib/format'
import { useTitle } from '../lib/useTitle'

export default function Home() {
  useTitle('Home')
  const { flash } = useFlash()
  const { refresh } = useSession()
  const [items, setItems] = useState([])
  const [scraping, setScraping] = useState(false)
  const [newUrl, setNewUrl] = useState('')
  const [adding, setAdding] = useState(false)

  const load = useCallback(async () => {
    try {
      setItems((await api.items()).items)
    } catch (error) {
      if (error.status === 401) refresh()
      else flash(error.message)
    }
  }, [flash, refresh])

  useEffect(() => {
    load()
  }, [load])

  async function scrapeNow(event) {
    event.preventDefault()
    setScraping(true)
    try {
      flash((await api.scrapeNow()).message)
    } catch (error) {
      flash(error.message)
    } finally {
      setScraping(false)
      load()
    }
  }

  async function addItem(event) {
    event.preventDefault()
    const url = newUrl.trim()
    if (!url) {
      flash('A wishlist URL is required.')
      return
    }
    setAdding(true)
    try {
      flash((await api.addItem(url)).message)
      setNewUrl('')
      load()
    } catch (error) {
      flash(error.message)
    } finally {
      setAdding(false)
    }
  }

  async function remove(id) {
    try {
      flash((await api.deleteItem(id)).message)
    } catch (error) {
      flash(error.message)
    }
    load()
  }

  return (
    <>
      <section>
        <div>
          <form method="post" onSubmit={scrapeNow}>
            <button type="submit" disabled={scraping}>
              {scraping ? 'Scraping…' : 'Scrape Now'}
            </button>
          </form>
        </div>
      </section>

      <section>
        <form method="post" onSubmit={addItem}>
          <label htmlFor="url">Product URL</label>{' '}
          <input
            name="url"
            id="url"
            value={newUrl}
            onChange={(event) => setNewUrl(event.target.value)}
            placeholder="https://www.suruga-ya.jp/product/detail/..."
            required
          />{' '}
          <button type="submit" disabled={adding}>
            Add to Wishlist
          </button>
        </form>
      </section>

      <section>
        <article>
          <header>
            <span> {items.length} items</span>
          </header>
          <div>
            <table>
              <thead>
                <tr>
                  <th>Name</th>
                  <th>URL</th>
                  <th>Price</th>
                  <th>Last seen</th>
                  <th></th>
                </tr>
              </thead>
              <tbody>
                {items.length === 0 ? (
                  <tr>
                    <td colSpan={6}>No wishlist entries yet. Add a product URL above to seed the tracker.</td>
                  </tr>
                ) : (
                  items.map((item) => (
                    <tr key={item.id}>
                      <td>
                        <strong>{item.name}</strong>
                      </td>
                      <td>
                        <a href={item.url} target="_blank" rel="noreferrer">
                          {item.url}
                        </a>
                      </td>
                      <td>{formatPrice(item)}</td>
                      <td title={item.lastChecked ? `Last checked ${item.lastChecked}` : 'Not checked yet'}>
                        {formatLastSeen(item)}
                      </td>
                      <td>
                        <button type="button" onClick={() => remove(item.id)}>
                          Remove
                        </button>
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </article>
      </section>
    </>
  )
}
