import { useNavigate } from 'react-router-dom'
import { api } from '../lib/api'
import { useFlash } from '../lib/flash'
import { useTitle } from '../lib/useTitle'

export default function Create() {
  useTitle('Add Wishlist Item')
  const { flash } = useFlash()
  const navigate = useNavigate()

  async function onSubmit(event) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    const url = form.get('url').trim()
    if (!url) {
      flash('A wishlist URL is required.')
      return
    }
    try {
      const { message } = await api.addItem(url, form.get('name').trim(), form.get('site'))
      navigate('/', { state: { flash: [message] } })
    } catch (error) {
      flash(error.message)
    }
  }

  return (
    <>
      <section>
        <div>
          <p>Add item</p>
          <h2>Track a product link before the scraper starts watching it.</h2>
          <p>
            Paste the product page URL, give it a readable label, and the item will be stored in the shared
            wishlist database.
          </p>
        </div>
      </section>

      <section>
        <form method="post" onSubmit={onSubmit}>
          <label htmlFor="site">Site</label>{' '}
          <select id="site" name="site">
            <option>Surugaya</option>
            <option>Surugaya-JP</option>
          </select>{' '}
          <label htmlFor="url">Product URL</label>{' '}
          <input name="url" id="url" placeholder="https://www.suruga-ya.jp/product/detail/..." required />{' '}
          <label htmlFor="name">Display name</label>{' '}
          <input name="name" id="name" placeholder="Optional shortcut name" />{' '}
          <button type="submit">Add to Wishlist</button>
        </form>
      </section>
    </>
  )
}
