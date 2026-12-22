import { describe, expect, it } from 'vitest'
import { formatLastSeen, formatPrice } from './format'

describe('formatPrice', () => {
  it('shows N/A until a price has been scraped', () => {
    expect(formatPrice({ price: null })).toBe('N/A')
    expect(formatPrice({ price: 0 })).toBe('N/A') // legacy default
    expect(formatPrice({ price: 2500 })).toBe(2500)
  })
})

describe('formatLastSeen', () => {
  it('joins the date and time columns', () => {
    expect(formatLastSeen({ dateLastSeen: '12/22/2026', timeLastSeen: '11:10' })).toBe('12/22/2026 11:10')
  })
  it('handles never-seen and legacy rows', () => {
    expect(formatLastSeen({ dateLastSeen: 'N/A', timeLastSeen: 'N/A' })).toBe('N/A')
    expect(formatLastSeen({ dateLastSeen: '12/22/2026 11:10', timeLastSeen: 'N/A' })).toBe('12/22/2026 11:10')
  })
})
