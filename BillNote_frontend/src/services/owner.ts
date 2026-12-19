import request from '@/utils/request'

const quiet = { suppressToast: true }

export interface Overview {
  people: { accounts: number; max_accounts: number; active_today: number; paused: number }
  content: { notebooks: number; sources: number; study_tools: number; chat_messages: number; my_notes: number }
  today: { generations: number; chat: number; shared_key_generations: number; shared_key_limit: number; failed_jobs_24h: number }
  queue: Record<string, { queued: number; running: number }>
  storage: { content_bytes: number; database_bytes: number | null; database_limit_bytes: number | null; database_kind: string }
  setup: {
    signup_mode: 'open' | 'invite' | 'closed'
    invite_code_set: boolean
    server_key_set: boolean
    proxy_secret_set: boolean
    owner_emails: number
    password_reset_email: boolean
  }
}

export interface OwnerUser {
  id: string
  email: string
  name: string | null
  created_at: string
  last_seen_at: string | null
  paused: boolean
  is_owner: boolean
  has_gemini_key: boolean
  notebooks: number
  storage_bytes: number
  generations_today: number
  chat_today: number
}

export interface Limit { name: string; value: number; default: number; min: number; max: number; description: string }
export interface LimitsData { limits: Limit[]; signup_mode: 'open' | 'invite' | 'closed' }

export const getOverview = (): Promise<Overview> => request.get('/owner/overview', quiet)
export const listUsers = (q: string, page = 0): Promise<{ users: OwnerUser[]; total: number; page: number; page_size: number }> =>
  request.get('/owner/users', { params: { q, page }, ...quiet })
export const pauseUser = (id: string, paused: boolean) => request.post(`/owner/users/${id}/pause`, { paused })
export const deleteUser = (id: string) => request.delete(`/owner/users/${id}`)
export const getLimits = (): Promise<LimitsData> => request.get('/owner/limits', quiet)
export const saveLimits = (values: Record<string, number | string>): Promise<LimitsData> =>
  request.put('/owner/limits', { values })
