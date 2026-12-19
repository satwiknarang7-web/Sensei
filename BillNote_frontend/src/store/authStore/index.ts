import { create } from 'zustand'
import * as api from '@/services/auth'
import type { SenseiUser } from '@/services/auth'
import { clearSession, getSession, setSession, SIGNED_OUT_EVENT } from '@/utils/request'
type AuthStatus = 'checking' | 'signed_out' | 'signed_in'

interface AuthState {
  status: AuthStatus
  user: SenseiUser | null
  /** Check the saved session with the backend (called once at startup). */
  bootstrap: () => Promise<void>
  logIn: (email: string, password: string) => Promise<void>
  signUp: (email: string, password: string, name: string, inviteCode: string) => Promise<void>
  logOut: () => Promise<void>
  refresh: () => Promise<void>
  setUser: (user: SenseiUser) => void
  resetPassword: (token: string, password: string) => Promise<void>
}

// v1 kept a copy of notes in this browser; drop it (notes now live in notebooks on the server).
for (const key of ['sensei-last-user', 'task-storage', 'bilinote-onboarded']) localStorage.removeItem(key)
indexedDB?.deleteDatabase?.('keyval-store') // where v1 saved notes (idb-keyval's default store)

export const useAuthStore = create<AuthState>()((set, get) => ({
  status: getSession() ? 'checking' : 'signed_out',
  user: null,

  bootstrap: async () => {
    if (!getSession()) {
      set({ status: 'signed_out', user: null })
      return
    }
    // Only a 401 means the session is gone. A sleeping or restarting server gives
    // network errors: keep the session and try again.
    for (let attempt = 0; attempt < 6; attempt++) {
      try {
        const user = await api.getMe()
        set({ status: 'signed_in', user })
        return
      } catch (err: any) {
        if (err?.code === 401 || !getSession()) {
          clearSession()
          set({ status: 'signed_out', user: null })
          return
        }
        await new Promise(r => setTimeout(r, 3000 * (attempt + 1)))
      }
    }
    set({ status: 'signed_out', user: null })
  },

  logIn: async (email, password) => {
    const { user } = await api.logIn({ email, password })
    setSession()
    set({ status: 'signed_in', user })
  },

  signUp: async (email, password, name, inviteCode) => {
    const { user } = await api.signUp({ email, password, name, invite_code: inviteCode })
    setSession()
    set({ status: 'signed_in', user })
  },

  logOut: async () => {
    await api.logOut().catch(() => undefined)
    clearSession()
    set({ status: 'signed_out', user: null })
  },

  refresh: async () => {
    if (get().status !== 'signed_in') return
    try {
      set({ user: await api.getMe() })
    } catch {
      /* a 401 is handled by the signed-out event */
    }
  },

  setUser: user => set({ user }),

  resetPassword: async (token, password) => {
    const { user } = await api.resetPassword(token, password)
    setSession()
    set({ status: 'signed_in', user })
  },
}))

// The API client fires this when the server rejects the session (expired or revoked).
if (typeof window !== 'undefined') {
  window.addEventListener(SIGNED_OUT_EVENT, () => {
    useAuthStore.setState({ status: 'signed_out', user: null })
  })
}
