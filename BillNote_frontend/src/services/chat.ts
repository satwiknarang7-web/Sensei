import request from '@/utils/request'
import type { SourceKind } from '@/services/notebooks'

/** Where one citation chip in an answer points. */
export interface Citation {
  n: number
  source_id: string
  title: string
  kind: SourceKind
  t?: number
  video_id?: string | null
  page?: number
}

export interface ChatMessage {
  id: string
  role: 'user' | 'assistant'
  content: string
  citations: Citation[]
  created_at: string
}

export interface UserNote {
  id: string
  notebook_id: string
  title: string
  body: string
  created_at: string
  updated_at: string
}

const quiet = { suppressToast: true }

export const getChat = (notebookId: string): Promise<ChatMessage[]> =>
  request.get(`/notebooks/${notebookId}/chat`)

// Answers over long sources can take a while; the site's proxy allows a minute.
export const askChat = (notebookId: string, message: string): Promise<{ question: ChatMessage; answer: ChatMessage }> =>
  request.post(`/notebooks/${notebookId}/chat`, { message }, { ...quiet, timeout: 65000 })

export const clearChat = (notebookId: string) => request.delete(`/notebooks/${notebookId}/chat`)

export const getSuggestions = (notebookId: string): Promise<string[]> =>
  request.get(`/notebooks/${notebookId}/chat/suggestions`, { ...quiet, timeout: 30000 })

export const listNotes = (notebookId: string): Promise<UserNote[]> => request.get(`/notebooks/${notebookId}/notes`)

export const createNote = (notebookId: string, title: string, body: string): Promise<UserNote> =>
  request.post(`/notebooks/${notebookId}/notes`, { title, body })

export const updateNote = (noteId: string, patch: { title?: string; body?: string }): Promise<UserNote> =>
  request.patch(`/notes/${noteId}`, patch, quiet)

export const deleteNote = (noteId: string) => request.delete(`/notes/${noteId}`)

/**
 * An answer's citation chips point at `#cite-N`, which only means something next to that answer.
 * For a saved note, turn them into links that still work on their own: video moments become YouTube
 * links (the notebook plays them on the page), other sources become plain labels.
 */
export function portableAnswer(msg: ChatMessage): string {
  return msg.content.replace(/\[([^\]]*)\]\(#cite-(\d+)\)/g, (_all, label: string, index: string) => {
    const cite = msg.citations[Number(index)]
    if (cite?.video_id && cite.t !== undefined) {
      const short = cite.title.length > 28 ? `${cite.title.slice(0, 27).trim()}…` : cite.title
      const time = label.split(' · ')[1] || ''
      return `[▶ ${short} · ${time}](https://www.youtube.com/watch?v=${cite.video_id}&t=${cite.t}s)`
    }
    if (cite) return `*(${cite.title}${cite.page ? `, p.${cite.page}` : ''})*`
    return label
  })
}

/** A short title for a saved answer: the question it answered. */
export function noteTitle(question: string | undefined) {
  const q = (question || '').trim().replace(/\s+/g, ' ')
  return q ? (q.length > 80 ? `${q.slice(0, 77)}…` : q) : 'Saved answer'
}
