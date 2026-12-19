import request from '@/utils/request'

export type SourceKind = 'youtube' | 'pdf' | 'text' | 'web'
export type WorkStatus = 'queued' | 'processing' | 'ready' | 'failed' | 'cancelled'

export interface NotebookSummary {
  id: string
  title: string
  emoji: string | null
  source_count: number
  created_at: string
  updated_at: string
}

export interface Source {
  id: string
  notebook_id: string
  kind: SourceKind
  title: string
  url: string | null
  status: WorkStatus
  progress: string | null
  error: string | null
  duration_seconds: number | null
  pages: number | null
  selected: boolean
  cover: string | null
  channel: string | null
  video_id: string | null
  queue_position: number | null
  size_bytes: number
  created_at: string
  updated_at: string
}

export interface Segment {
  start: number
  end: number
  text: string
}

export interface SourceFigure {
  id: string
  t: number
  caption: string | null
  has_image: boolean
  description: string
}

export interface SourceDetail extends Source {
  content: {
    segments?: Segment[]
    sections?: { title: string; start: number; end: number }[]
    pages?: { page: number; text: string }[]
    text?: string
    final_url?: string
  }
  figures: SourceFigure[]
}

export interface Output {
  id: string
  notebook_id: string
  kind: 'notes' | 'flashcards' | 'quiz' | 'mindmap'
  title: string
  status: WorkStatus
  error: string | null
  source_ids: string[]
  queue_position: number | null
  created_at: string
}

export interface OutputDetail extends Output {
  content: string | null
}

export interface NotebookDetail {
  id: string
  title: string
  emoji: string | null
  created_at: string
  updated_at: string
  sources: Source[]
  outputs: Output[]
}

// Errors are shown by the page itself (e.g. inside the Add source dialog), not as a global toast.
const quiet = { suppressToast: true }

export const listNotebooks = (): Promise<NotebookSummary[]> => request.get('/notebooks')
export const createNotebook = (title?: string): Promise<NotebookSummary> =>
  request.post('/notebooks', { title }, quiet)
export const getNotebook = (id: string): Promise<NotebookDetail> => request.get(`/notebooks/${id}`, quiet)
export const renameNotebook = (id: string, title: string, emoji?: string) =>
  request.patch(`/notebooks/${id}`, { title, emoji })
export const deleteNotebook = (id: string) => request.delete(`/notebooks/${id}`)

export const addYouTube = (notebookId: string, url: string): Promise<Source> =>
  request.post(`/notebooks/${notebookId}/sources/youtube`, { url }, quiet)
export const addWebPage = (notebookId: string, url: string): Promise<Source> =>
  request.post(`/notebooks/${notebookId}/sources/web`, { url }, quiet)
export const addText = (notebookId: string, title: string, text: string): Promise<Source> =>
  request.post(`/notebooks/${notebookId}/sources/text`, { title, text }, quiet)
export const addPdf = (notebookId: string, file: File): Promise<Source> => {
  const form = new FormData()
  form.append('file', file)
  return request.post(`/notebooks/${notebookId}/sources/pdf`, form, { ...quiet, timeout: 120000 })
}

export const getSource = (id: string): Promise<SourceDetail> => request.get(`/sources/${id}`)
export const updateSource = (id: string, patch: { title?: string; selected?: boolean }): Promise<Source> =>
  request.patch(`/sources/${id}`, patch)
export const cancelSource = (id: string): Promise<Source> => request.post(`/sources/${id}/cancel`)
export const retrySource = (id: string): Promise<Source> => request.post(`/sources/${id}/retry`)
export const deleteSource = (id: string) => request.delete(`/sources/${id}`)

export type OutputKind = Output['kind']

export const makeOutput = (notebookId: string, kind: OutputKind, sourceIds?: string[]): Promise<Output> =>
  request.post(`/notebooks/${notebookId}/outputs/${kind}`, { source_ids: sourceIds })
export const makeNotes = (notebookId: string, sourceIds?: string[]) => makeOutput(notebookId, 'notes', sourceIds)
export const getProgress = (outputId: string): Promise<Record<string, any>> =>
  request.get(`/outputs/${outputId}/progress`, quiet)
export const saveProgress = (outputId: string, data: Record<string, any>) =>
  request.put(`/outputs/${outputId}/progress`, { data }, quiet)

/** Where a card, question or mind-map topic came from (same shape as a chat citation). */
export interface StudyCite {
  source_id: string
  title: string
  kind: string
  t?: number
  video_id?: string
  page?: number
}
export interface Flashcard { front: string; back: string; cite: StudyCite | null }
export interface QuizQuestion { question: string; choices: string[]; answer: number; explanation: string; cite: StudyCite | null }
export interface MindMapData {
  title: string
  topics: { label: string; cite: StudyCite | null; subtopics: { label: string; points: string[]; cite: StudyCite | null }[] }[]
}

export const OUTPUT_LABELS: Record<OutputKind, string> = {
  notes: 'Study notes', flashcards: 'Flashcards', quiz: 'Quiz', mindmap: 'Mind map',
}
export const getOutput = (id: string): Promise<OutputDetail> => request.get(`/outputs/${id}`)
export const deleteOutput = (id: string) => request.delete(`/outputs/${id}`)

export const isWorking = (s: { status: WorkStatus }) => s.status === 'queued' || s.status === 'processing'

export function ordinal(n: number) {
  const rest = n % 100
  if (rest >= 11 && rest <= 13) return `${n}th`
  return `${n}${({ 1: 'st', 2: 'nd', 3: 'rd' } as Record<number, string>)[n % 10] || 'th'}`
}

export function fmtTime(seconds: number) {
  const s = Math.max(0, Math.floor(seconds || 0))
  const h = Math.floor(s / 3600)
  const m = Math.floor((s % 3600) / 60)
  const sec = s % 60
  return h ? `${h}:${String(m).padStart(2, '0')}:${String(sec).padStart(2, '0')}` : `${String(m).padStart(2, '0')}:${String(sec).padStart(2, '0')}`
}

export function timeAgo(iso: string) {
  const diff = (Date.now() - new Date(iso).getTime()) / 1000
  if (diff < 60) return 'just now'
  if (diff < 3600) return `${Math.floor(diff / 60)} min ago`
  if (diff < 86400) return `${Math.floor(diff / 3600)} h ago`
  if (diff < 86400 * 7) return `${Math.floor(diff / 86400)} d ago`
  return new Date(iso).toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric' })
}
