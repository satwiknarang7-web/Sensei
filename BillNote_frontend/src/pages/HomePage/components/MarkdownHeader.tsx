'use client'

import { useEffect, useState } from 'react'
import { Copy, Download, BrainCircuit, MessageSquare, FileText, Check } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Select, SelectContent, SelectItem, SelectTrigger } from '@/components/ui/select'
import { Tooltip, TooltipContent, TooltipProvider, TooltipTrigger } from '@/components/ui/tooltip'

interface VersionNote {
  ver_id: string
  model_name?: string
  style?: string
  created_at?: string
}

interface NoteHeaderProps {
  currentTask?: {
    markdown: VersionNote[] | string
  }
  isMultiVersion: boolean
  currentVerId: string
  setCurrentVerId: (id: string) => void
  modelName: string
  style: string
  noteStyles: { value: string; label: string }[]
  onCopy: () => void
  onDownload: () => void
  createAt?: string | Date
  setShowTranscribe: (show: boolean) => void
  showChat?: false | 'half' | 'full'
  setShowChat?: (mode: false | 'half' | 'full') => void
}

export function MarkdownHeader({
  currentTask,
  isMultiVersion,
  currentVerId,
  setCurrentVerId,
  modelName,
  style,
  noteStyles,
  onCopy,
  onDownload,
  createAt,
  showTranscribe,
  setShowTranscribe,
  showChat,
  setShowChat,
  viewMode,
  setViewMode,
}: NoteHeaderProps) {
  const [copied, setCopied] = useState(false)

  useEffect(() => {
    let timer: NodeJS.Timeout
    if (copied) {
      timer = setTimeout(() => setCopied(false), 2000)
    }
    return () => clearTimeout(timer)
  }, [copied])

  const handleCopy = () => {
    onCopy()
    setCopied(true)
  }

  const styleName = noteStyles.find(v => v.value === style)?.label || style

  const reversedMarkdown: VersionNote[] = Array.isArray(currentTask?.markdown)
    ? [...currentTask!.markdown].reverse()
    : []

  const formatDate = (date: string | Date | undefined) => {
    if (!date) return ''
    const d = typeof date === 'string' ? new Date(date) : date
    if (isNaN(d.getTime())) return ''
    return d
      .toLocaleString('en-US', {
        month: 'short',
        day: 'numeric',
        year: 'numeric',
        hour: 'numeric',
        minute: '2-digit',
      })
  }

  return (
    <div className="sticky top-0 z-10 flex flex-wrap items-center justify-between gap-x-4 gap-y-2 border-b border-neutral-200 bg-[#fffdf8]/95 px-1 pt-1 pb-3 backdrop-blur-sm">
      {/* 左侧区域：版本 + 标签 + 创建时间 */}
      <div className="flex min-w-0 flex-wrap items-center gap-2">
        {isMultiVersion && (currentTask?.markdown?.length || 0) > 1 && (
          <Select value={currentVerId} onValueChange={setCurrentVerId}>
            <SelectTrigger className="h-7 w-auto gap-2 rounded-full border-neutral-200 bg-white px-3 text-xs">
              <div className="flex items-center">
                {(() => {
                  const idx = currentTask?.markdown.findIndex(v => v.ver_id === currentVerId)
                  return idx !== -1 ? `Version ${(currentTask?.markdown.length || 0) - idx}` : ''
                })()}
              </div>
            </SelectTrigger>

            <SelectContent>
              {(currentTask?.markdown || []).map((v, idx) => {
                                return (
                  <SelectItem key={v.ver_id} value={v.ver_id}>
                    {`Version ${(currentTask?.markdown.length || 0) - idx}`}
                  </SelectItem>
                )
              })}
            </SelectContent>
          </Select>
        )}

        <span className="inline-flex items-center rounded-full bg-[var(--color-seal)]/10 px-2.5 py-0.5 text-xs font-medium text-[var(--color-seal)]">
          {styleName}
        </span>
        {modelName && (
          <span className="inline-flex items-center rounded-full border border-neutral-200 bg-white px-2.5 py-0.5 text-xs text-neutral-600">
            {modelName === 'auto' ? 'Gemini' : modelName}
          </span>
        )}
        {createAt && <span className="text-xs text-neutral-500">{formatDate(createAt)}</span>}
      </div>

      {/* 右侧操作按钮 */}
      <div className="flex flex-wrap items-center gap-0.5">
        <TooltipProvider>
          <Tooltip>
            <TooltipTrigger asChild>
              <Button
                onClick={() => {
                  setViewMode(viewMode == 'preview' ? 'map' : 'preview')
                }}
                variant="ghost"
                size="sm"
                className="h-8 px-2.5 text-neutral-600 hover:bg-[var(--color-seal)]/10 hover:text-[var(--color-seal)]"
              >
                <BrainCircuit className="mr-1.5 h-4 w-4" />
                <span className="text-sm">{viewMode == 'preview' ? 'Mind map' : 'Notes'}</span>
              </Button>
            </TooltipTrigger>
            <TooltipContent>Mind map</TooltipContent>
          </Tooltip>
        </TooltipProvider>
        <TooltipProvider>
          <Tooltip>
            <TooltipTrigger asChild>
              <Button onClick={handleCopy} variant="ghost" size="sm" className="h-8 px-2.5 text-neutral-600 hover:bg-[var(--color-seal)]/10 hover:text-[var(--color-seal)]">
                {copied ? <Check className="mr-1.5 h-4 w-4" /> : <Copy className="mr-1.5 h-4 w-4" />}
                <span className="text-sm">{copied ? 'Copied' : 'Copy'}</span>
              </Button>
            </TooltipTrigger>
            <TooltipContent>Copy notes</TooltipContent>
          </Tooltip>
        </TooltipProvider>

        <TooltipProvider>
          <Tooltip>
            <TooltipTrigger asChild>
              <Button onClick={onDownload} variant="ghost" size="sm" className="h-8 px-2.5 text-neutral-600 hover:bg-[var(--color-seal)]/10 hover:text-[var(--color-seal)]">
                <Download className="mr-1.5 h-4 w-4" />
                <span className="text-sm">Export</span>
              </Button>
            </TooltipTrigger>
            <TooltipContent>Download as a Markdown file</TooltipContent>
          </Tooltip>
        </TooltipProvider>
        <TooltipProvider>
          <Tooltip>
            <TooltipTrigger asChild>
              <Button
                onClick={() => {
                  setShowTranscribe(!showTranscribe)
                }}
                variant="ghost"
                size="sm"
                className="h-8 px-2.5 text-neutral-600 hover:bg-[var(--color-seal)]/10 hover:text-[var(--color-seal)]"
              >
                <FileText className="mr-1.5 h-4 w-4" />
                <span className="text-sm">Transcript</span>
              </Button>
            </TooltipTrigger>
            <TooltipContent>Show transcript</TooltipContent>
          </Tooltip>
        </TooltipProvider>
        {setShowChat && (
          <TooltipProvider>
            <Tooltip>
              <TooltipTrigger asChild>
                <Button
                  onClick={() => setShowChat(showChat ? false : 'half')}
                  variant={showChat ? 'default' : 'ghost'}
                  size="sm"
                  className={showChat ? 'h-8 px-2.5' : 'h-8 px-2.5 text-neutral-600 hover:bg-[var(--color-seal)]/10 hover:text-[var(--color-seal)]'}
                >
                  <MessageSquare className="mr-1.5 h-4 w-4" />
                  <span className="text-sm">Ask AI</span>
                </Button>
              </TooltipTrigger>
              <TooltipContent>Ask questions about these notes</TooltipContent>
            </Tooltip>
          </TooltipProvider>
        )}
      </div>
    </div>
  )
}
