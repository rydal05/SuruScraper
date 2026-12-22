// Price is NULL until the first successful scrape (older databases default it to 0).
export function formatPrice(item) {
  return item.price === null || item.price === undefined || item.price === 0 ? 'N/A' : item.price
}

// "Last seen" = last time the item was in stock: date and time live in separate columns.
export function formatLastSeen(item) {
  const date = item.dateLastSeen
  if (!date || date === 'N/A') return 'N/A'
  const time = item.timeLastSeen
  return time && time !== 'N/A' ? `${date} ${time}` : date
}
