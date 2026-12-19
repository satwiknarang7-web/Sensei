import request from '@/utils/request'

export interface SenseiUser {
  id: string
  email: string
  name: string
  is_admin: boolean
  has_gemini_key: boolean
  can_generate: boolean
  uses_shared_key: boolean
  usage: {
    generations_today: number
    generations_limit: number
    chat_today: number
    chat_limit: number
    storage_bytes: number
    storage_limit_bytes: number
    unlimited: boolean
  }
}

export interface SenseiStatus {
  signup_mode: 'open' | 'invite' | 'closed'
  signup_needs_invite: boolean
  password_reset_email?: boolean
}

interface AuthResult {
  user: SenseiUser
}

const quiet = { suppressToast: true }

export const getSenseiStatus = (): Promise<SenseiStatus> => request.get('/sensei/status', quiet)

export const signUp = (body: {
  email: string
  password: string
  name?: string
  invite_code?: string
}): Promise<AuthResult> => request.post('/auth/signup', body, quiet)

export const logIn = (body: { email: string; password: string }): Promise<AuthResult> =>
  request.post('/auth/login', body, quiet)

export const logOut = (): Promise<void> => request.post('/auth/logout', {}, quiet)

export const getMe = (): Promise<SenseiUser> => request.get('/auth/me', quiet)

export const saveGeminiKey = (api_key: string): Promise<SenseiUser> =>
  request.put('/account/gemini_key', { api_key }, { ...quiet, timeout: 45000 })

export const removeGeminiKey = (): Promise<void> => request.delete('/account/gemini_key', quiet)

export const changePassword = (current_password: string, new_password: string): Promise<void> =>
  request.post('/auth/password', { current_password, new_password }, quiet)


export const forgotPassword = (email: string): Promise<void> =>
  request.post('/auth/forgot_password', { email }, { ...quiet, timeout: 30000 })

export const resetPassword = (token: string, password: string): Promise<AuthResult> =>
  request.post('/auth/reset_password', { token, password }, quiet)

export const makeResetLink = (email: string): Promise<{ link: string; expires_in_hours: number }> =>
  request.post('/owner/reset_link', { email }, quiet)

/** Download everything Sensei keeps about me, as a JSON file (a plain link, so the browser saves it). */
export function downloadMyData() {
  const base = (import.meta.env.VITE_API_BASE_URL || '/api').replace(/\/$/, '')
  const a = document.createElement('a')
  a.href = `${base}/account/export`
  a.rel = 'noopener'
  document.body.appendChild(a)
  a.click()
  a.remove()
}

export const deleteMyAccount = (password: string): Promise<void> =>
  request.post('/account/delete', { password }, quiet)
