import { createContext, useCallback, useContext, useEffect, useState } from 'react'
import { useLocation } from 'react-router-dom'

// Mirrors Flask's flash(): messages passed in navigation state (`{ state: { flash: [...] } }`)
// show on the page navigated to; flash() shows a message on the current page. Both clear
// on the next navigation.
const FlashContext = createContext(null)

export function FlashProvider({ children }) {
  const location = useLocation()
  const [messages, setMessages] = useState([])

  useEffect(() => {
    setMessages(location.state?.flash ?? [])
  }, [location.key, location.state])

  const flash = useCallback((message) => setMessages((current) => [...current, message]), [])

  return <FlashContext.Provider value={{ messages, flash }}>{children}</FlashContext.Provider>
}

export function useFlash() {
  return useContext(FlashContext)
}
