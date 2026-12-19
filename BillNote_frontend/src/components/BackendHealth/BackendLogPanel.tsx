import { useEffect, useRef, useState } from 'react'
import type { LogEntry, BackendStatus } from './useBackendEvents'

interface Props {
  status: BackendStatus
  exitCode: number | null
  logs: LogEntry[]
  health: 'green' | 'yellow' | 'red' | 'unknown'
  onRestart: () => Promise<void>
  onCopyLogs: () => Promise<boolean>
  onClose: () => void
}

const BackendLogPanel = ({ status, exitCode, logs, health, onRestart, onCopyLogs, onClose }: Props) => {
  const [restarting, setRestarting] = useState(false)
  const [copied, setCopied] = useState(false)
  const scrollRef = useRef<HTMLDivElement>(null)

  // 新日志进来自动滚到底
  useEffect(() => {
    if (scrollRef.current)
      scrollRef.current.scrollTop = scrollRef.current.scrollHeight
  }, [logs])

  async function handleRestart() {
    setRestarting(true)
    try { await onRestart() }
    catch { /* errors already in log via useBackendEvents */ }
    finally { setRestarting(false) }
  }

  async function handleCopy() {
    const ok = await onCopyLogs()
    setCopied(ok)
    setTimeout(() => setCopied(false), 1500)
  }

  return (
    <>
      {/* 半透明遮罩 */}
      <div className="fixed inset-0 z-[9998] bg-black/20" onClick={onClose} />

      <aside className="fixed right-0 bottom-0 top-0 z-[9999] flex w-[480px] max-w-[90vw] flex-col border-l bg-white shadow-2xl">
        <header className="flex items-center justify-between border-b px-4 py-3">
          <div>
            <h2 className="text-base font-semibold">Backend status</h2>
            <div className="mt-0.5 text-xs text-gray-500">
              {status === 'terminated'
                ? `Stopped (exit code ${exitCode ?? 'unknown'})`
                : health === 'red'
                  ? 'Running but not responding'
                  : health === 'yellow'
                    ? 'Running; some system checks failed'
                    : 'Running normally'}
            </div>
          </div>
          <button className="rounded p-1 text-gray-500 hover:bg-gray-100" onClick={onClose}>✕</button>
        </header>

        <div className="flex items-center gap-2 border-b px-4 py-2">
          <button
            className="rounded bg-blue-600 px-3 py-1 text-sm text-white hover:bg-blue-700 disabled:opacity-50"
            disabled={restarting}
            onClick={handleRestart}
          >
            {restarting ? 'Restarting…' : 'Restart backend'}
          </button>
          <button
            className="rounded bg-gray-100 px-3 py-1 text-sm text-gray-700 hover:bg-gray-200"
            onClick={handleCopy}
          >
            {copied ? 'Copied ✓' : 'Copy logs'}
          </button>
          <span className="ml-auto text-xs text-gray-400">
            Last {logs.length} lines
          </span>
        </div>

        <div
          ref={scrollRef}
          className="flex-1 overflow-auto bg-gray-900 p-3 font-mono text-xs text-gray-100"
        >
          {logs.length === 0 ? (
            <div className="text-gray-500 italic">No log output yet</div>
          ) : (
            logs.map((l, i) => (
              <div
                key={`${l.ts}-${i}`}
                className={`whitespace-pre-wrap break-all leading-snug ${l.level === 'error' ? 'text-red-300' : 'text-gray-100'}`}
              >
                <span className="mr-2 text-gray-500">
                  {new Date(l.ts).toISOString().slice(11, 19)}
                </span>
                {l.text}
              </div>
            ))
          )}
        </div>

        <footer className="border-t px-4 py-2 text-xs text-gray-500">
          If the backend stops or hangs, click Restart backend. If that does not help, copy the logs into a GitHub issue.
        </footer>
      </aside>
    </>
  )
}

export default BackendLogPanel
