import { create } from 'zustand'
import * as api from '@/services/auth'
import type { SenseiUser } from '@/services/auth'
import { clearSession, getSession, setSession, SIGNED_OUT_EVENT } from '@/utils/request'
import { useTaskStore } from '@/store/taskStore'
import { get_task_status } from '@/services/note'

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

const LAST_USER_KEY = 'sensei-last-user'

// Notes saved in this browser belong to whoever was signed in. When someone else
// signs in, start them with a clean history, then pull their own notes from the server.
function switchUser(user: SenseiUser) {
  const last = localStorage.getItem(LAST_USER_KEY)
  if (last && last !== user.id) useTaskStore.getState().clearTasks()
  localStorage.setItem(LAST_USER_KEY, user.id)
  void restoreHistory()
}

async function restoreHistory() {
  try {
    const ids = (await api.getMyTasks()).slice(0, 30)
    const store = useTaskStore.getState()
    const known = new Set(store.tasks.map(t => t.id))
    const current = store.currentTaskId
    let added = false
    // Oldest first, because each new entry goes to the top of the list.
    for (const id of [...ids].reverse()) {
      if (known.has(id)) continue
      const res: any = await get_task_status(id).catch(() => null)
      if (!res || res.status === 'FAILED') continue
      const meta = res.result?.audio_meta
      const formData = {
        video_url: meta?.raw_info?.webpage_url || meta?.raw_info?.original_url || '',
        platform: meta?.platform || 'youtube',
        style: 'sensei',
        model_name: 'auto',
        provider_id: 'sensei-gemini',
      }
      ;(useTaskStore.getState().addPendingTask as any)(id, formData.platform, formData)
      if (res.status === 'SUCCESS') {
        useTaskStore.getState().updateTaskContent(id, {
          status: 'SUCCESS',
          markdown: res.result.markdown,
          transcript: res.result.transcript,
          audioMeta: meta,
        } as any)
      }
      added = true
    }
    if (added) useTaskStore.getState().setCurrentTask(current)
  } catch {
    // History is a convenience; the workspace works without it.
  }
}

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
        switchUser(user)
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
    const { token, user } = await api.logIn({ email, password })
    setSession(token)
    set({ status: 'signed_in', user })
    switchUser(user)
  },

  signUp: async (email, password, name, inviteCode) => {
    const { token, user } = await api.signUp({ email, password, name, invite_code: inviteCode })
    setSession(token)
    set({ status: 'signed_in', user })
    switchUser(user)
  },

  logOut: async () => {
    await api.logOut().catch(() => undefined)
    clearSession()
    useTaskStore.getState().clearTasks()
    localStorage.removeItem(LAST_USER_KEY)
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
    const { token: session, user } = await api.resetPassword(token, password)
    setSession(session)
    set({ status: 'signed_in', user })
    switchUser(user)
  },
}))

// The API client fires this when the server rejects the session (expired or revoked).
if (typeof window !== 'undefined') {
  window.addEventListener(SIGNED_OUT_EVENT, () => {
    useAuthStore.setState({ status: 'signed_out', user: null })
  })
}
