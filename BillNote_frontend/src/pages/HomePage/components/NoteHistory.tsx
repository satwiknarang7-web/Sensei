import { useTaskStore } from '@/store/taskStore'
import { ScrollArea } from '@/components/ui/scroll-area.tsx'
import { cn } from '@/lib/utils.ts'
import { Trash } from 'lucide-react'
import PinyinMatch from 'pinyin-match'
import Fuse from 'fuse.js'

import {FC, useState, useEffect, useMemo} from 'react'

interface NoteHistoryProps {
  onSelect: (taskId: string) => void
  selectedId: string | null
}

const NoteHistory: FC<NoteHistoryProps> = ({ onSelect, selectedId }) => {
  const tasks = useTaskStore(state => state.tasks)
  const removeTask = useTaskStore(state => state.removeTask)
  // 确保baseURL没有尾部斜杠
  const baseURL = (String(import.meta.env.VITE_API_BASE_URL || '/api')).replace(/\/$/, '')
  const [rawSearch, setRawSearch] = useState('')
  const [search, setSearch] = useState('')
  const fuse = useMemo(() => new Fuse(tasks, {
    keys: ['audioMeta.title'],
    threshold: 0.4 // 匹配精度（越低越严格）
  }), [tasks])
  useEffect(() => {
    const timer = setTimeout(() => {
      if (rawSearch === '') return
      setSearch(rawSearch)
    }, 300) // 300ms 防抖

    return () => clearTimeout(timer)
  }, [rawSearch])
  const filteredTasks = search.trim()
      ? fuse.search(search).map(result => result.item)
      : tasks
  if (filteredTasks.length === 0) {
    return (
        <>
          <div className="mb-2">
            <input
                type="text"
                placeholder="Search notes..."
                className="w-full rounded-lg border border-neutral-200 bg-white/80 px-3 py-1.5 text-sm outline-none placeholder:text-neutral-400 focus:border-[var(--color-seal)]/50"
                value={search}
                onChange={e => setSearch(e.target.value)}
            />
          </div>
          <div className="rounded-xl border border-dashed border-neutral-300 px-3 py-8 text-center">
            <p className="text-sm text-neutral-500">No notes yet</p>
            <p className="mt-1 text-xs text-neutral-400">Your notes will appear here.</p>
          </div>
        </>

    )
  }


  return (
    <>
      <div className="mb-2">
        <input
            type="text"
            placeholder="Search notes..."
            className="w-full rounded-lg border border-neutral-200 bg-white/80 px-3 py-1.5 text-sm outline-none placeholder:text-neutral-400 focus:border-[var(--color-seal)]/50"
            value={search}
            onChange={e => setSearch(e.target.value)}
        />
      </div>
      <div className="@container flex flex-col gap-1.5">
        {filteredTasks.map(task => {
          const selected = selectedId === task.id
          const title = task.audioMeta.title || 'Untitled notes'
          const cover = task.audioMeta.cover_url
            ? task.platform === 'local'
              ? task.audioMeta.cover_url
              : `${baseURL}/image_proxy?url=${encodeURIComponent(task.audioMeta.cover_url)}`
            : ''
          const working = task.status !== 'SUCCESS' && task.status !== 'FAILED'
          return (
            <div
              key={task.id}
              onClick={() => onSelect(task.id)}
              title={title}
              className={cn(
                'group relative flex cursor-pointer gap-3 rounded-xl border p-2.5 transition',
                selected
                  ? 'border-[var(--color-seal)]/30 bg-white shadow-sm'
                  : 'border-transparent hover:border-neutral-200 hover:bg-white/70'
              )}
            >
              {selected && <span className="absolute top-3 bottom-3 left-0 w-0.5 rounded-full bg-[var(--color-seal)]" />}
              <div className="hidden h-11 w-16 shrink-0 overflow-hidden rounded-lg bg-neutral-200 @min-[14rem]:block">
                {cover ? (
                  <img src={cover} alt="" loading="lazy" className="h-full w-full object-cover" />
                ) : null}
              </div>
              <div className="min-w-0 flex-1 pr-5">
                <p className="line-clamp-2 text-[13px] leading-snug font-medium text-neutral-800">{title}</p>
                <p className="mt-1 flex items-center gap-1.5 text-[11px] text-neutral-500">
                  <span
                    className={cn(
                      'h-1.5 w-1.5 rounded-full',
                      task.status === 'SUCCESS' && 'bg-emerald-500',
                      task.status === 'FAILED' && 'bg-[var(--color-seal)]',
                      working && 'animate-pulse bg-amber-500'
                    )}
                  />
                  {task.status === 'SUCCESS' ? 'Ready' : task.status === 'FAILED' ? 'Failed' : 'Working…'}
                </p>
              </div>
              <button
                type="button"
                aria-label="Delete notes"
                title="Delete"
                onClick={e => {
                  e.stopPropagation()
                  if (window.confirm('Delete these notes from your history?')) removeTask(task.id)
                }}
                className="absolute top-2 right-2 rounded-md p-1 text-neutral-400 opacity-0 transition group-hover:opacity-100 hover:bg-neutral-100 hover:text-[var(--color-seal)] focus:opacity-100"
              >
                <Trash className="h-3.5 w-3.5" />
              </button>
            </div>
          )
        })}
      </div>
    </>
  )
}

export default NoteHistory
