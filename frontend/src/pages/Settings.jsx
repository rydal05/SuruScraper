import { useEffect, useState } from 'react'
import { api } from '../lib/api'
import { useFlash } from '../lib/flash'
import { useTitle } from '../lib/useTitle'

export default function Settings() {
  useTitle('Settings')
  const { flash } = useFlash()
  const [settings, setSettings] = useState(null)

  useEffect(() => {
    api
      .settings()
      .then((data) => setSettings(data.settings))
      .catch((error) => flash(error.message))
  }, [flash])

  const update = (event) => setSettings({ ...settings, [event.target.name]: event.target.value })

  async function save(event) {
    event.preventDefault()
    try {
      const data = await api.saveSettings(settings)
      setSettings(data.settings)
      flash(data.message)
    } catch (error) {
      flash(error.message)
    }
  }

  async function importSeed(event) {
    event.preventDefault()
    try {
      flash((await api.importSeed()).message)
    } catch (error) {
      flash(error.message)
    }
  }

  return (
    <>
      <section>
        <div>
          <p>Settings</p>
          <h2>Shape notifications, scan cadence, and theme.</h2>
          <p>
            The selections here are stored in your session for now. That keeps the page useful immediately and
            leaves room for a persistent settings table later.
          </p>
        </div>
      </section>

      <section>
        {settings && (
          <form method="post" onSubmit={save}>
            <label htmlFor="notification">Notification target</label>{' '}
            <select id="notification" name="notification" value={settings.notification} onChange={update}>
              <option value="web">Web page</option>
              <option value="email">Email</option>
              <option value="discord">Discord</option>
              <option value="logs">Docker logs</option>
            </select>{' '}
            <label htmlFor="scan_interval">Scan interval</label>{' '}
            <select id="scan_interval" name="scan_interval" value={settings.scan_interval} onChange={update}>
              <option value="hourly">Hourly</option>
              <option value="every_30_minutes">Every 30 minutes</option>
              <option value="daily">Daily</option>
            </select>{' '}
            <label htmlFor="scan_time">Scan time</label>{' '}
            <input id="scan_time" name="scan_time" value={settings.scan_time} onChange={update} placeholder="XX:00" />{' '}
            <label htmlFor="theme">Theme</label>{' '}
            <select id="theme" name="theme" value={settings.theme} onChange={update}>
              <option value="dark">Dark</option>
              <option value="light">Light</option>
            </select>{' '}
            <button type="submit">Save Settings</button>
          </form>
        )}
      </section>

      <section className="mt-[18px]">
        <div>
          <div>
            <p>Seed import</p>
            <h3>Load wishlist links from data/seed.txt</h3>
            <p>This uses the current seed file and inserts any new links into the shared wishlist table.</p>
          </div>
          <form method="post" onSubmit={importSeed}>
            <button type="submit">Import from Seed</button>
          </form>
        </div>
      </section>
    </>
  )
}
