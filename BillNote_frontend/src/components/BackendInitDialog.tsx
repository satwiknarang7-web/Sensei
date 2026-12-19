import { Dialog, DialogContent, DialogHeader, DialogTitle } from '@/components/ui/dialog'
import { Button } from '@/components/ui/button'
import { AlertTriangle, Loader2, RotateCcw } from 'lucide-react'

interface Props {
  /** Still waiting for the server. */
  open: boolean
  /** Gave up waiting. */
  failed?: boolean
  lastError?: string | null
  onRetry?: () => void
}

/** Shown while the free server wakes up (it sleeps after a while without visitors). */
export default function BackendInitDialog({ open, failed = false, lastError = null, onRetry }: Props) {
  return (
    <Dialog open={open || failed}>
      <DialogContent className="max-w-sm bg-[#fffaf1] [&>button]:hidden" onPointerDownOutside={e => e.preventDefault()}>
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2 font-display text-xl">
            {failed ? <AlertTriangle className="h-5 w-5 text-[var(--color-seal)]" /> : <Loader2 className="h-5 w-5 animate-spin text-[var(--color-seal)]" />}
            {failed ? 'Sensei is not answering' : 'Waking Sensei up…'}
          </DialogTitle>
        </DialogHeader>
        {failed ? (
          <div className="space-y-4 text-sm text-neutral-600">
            <p>The server didn't wake up in time. It may be restarting; please try again in a minute.</p>
            {lastError && <p className="rounded-lg bg-neutral-100 p-2 font-mono text-xs text-neutral-500">{lastError}</p>}
            <Button onClick={onRetry} className="sensei-seal w-full">
              <RotateCcw className="mr-2 h-4 w-4" /> Try again
            </Button>
          </div>
        ) : (
          <p className="text-sm text-neutral-600">
            The free server sleeps when nobody is using it. Waking it takes up to a minute or two.
          </p>
        )}
      </DialogContent>
    </Dialog>
  )
}
