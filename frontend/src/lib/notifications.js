// Browser notification helper, ported from the old server/static/webnotif.js stub.
export function requestNotificationPermission() {
  return Notification.requestPermission().then((perm) => {
    if (perm === 'granted') {
      new Notification('Example Notification', {}) // Allegedly web and phone compatible.
    }
    return perm
  })
}

// TODO: Event listener for when automatic scan begins
// TODO: Event listener for when automatic scan ends

// Ideally should read from config.ini to see what settings user has configured
