import { createContext, useCallback, useContext, useEffect, useState } from 'react'
import { api } from './api'

const SessionContext = createContext(null)

export function SessionProvider({ children }) {
  const [state, setState] = useState({ loading: true, accountExists: false, user: null })

  const refresh = useCallback(async () => {
    try {
      const data = await api.session()
      setState({ loading: false, accountExists: data.account_exists, user: data.user })
    } catch {
      setState({ loading: false, accountExists: false, user: null })
    }
  }, [])

  useEffect(() => {
    refresh()
  }, [refresh])

  return <SessionContext.Provider value={{ ...state, refresh }}>{children}</SessionContext.Provider>
}

export function useSession() {
  return useContext(SessionContext)
}

// Where an unauthenticated visitor belongs: the one-time register page until an account exists.
export function authHome(accountExists) {
  return accountExists ? '/login' : '/register'
}
