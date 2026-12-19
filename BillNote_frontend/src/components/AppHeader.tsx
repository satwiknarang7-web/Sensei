import { ReactNode } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { LogOut, ShieldCheck, UserRound } from 'lucide-react'
import SenseiBrand from '@/components/SenseiBrand'
import { useAuthStore } from '@/store/authStore'

/** The bar at the top of every signed-in page. `children` go between the brand and the account links. */
export default function AppHeader({ children }: { children?: ReactNode }) {
  const user = useAuthStore(s => s.user)
  const logOut = useAuthStore(s => s.logOut)
  const navigate = useNavigate()

  return (
    <header className="sticky top-0 z-30 border-b border-black/5 bg-[var(--color-paper)]/90 backdrop-blur">
      <div className="flex h-14 items-center gap-3 px-3 sm:px-5">
        <SenseiBrand to="/notebooks" size="sm" className="shrink-0" compact={!!children} />
        <div className="flex min-w-0 flex-1 items-center gap-2">{children}</div>
        <nav className="flex shrink-0 items-center gap-1 text-sm">
          {user?.is_admin && (
            <Link
              to="/owner"
              className="inline-flex items-center gap-1.5 rounded-lg px-2.5 py-1.5 font-medium text-neutral-600 hover:bg-black/5 hover:text-neutral-900"
              title="Owner dashboard"
            >
              <ShieldCheck className="h-4 w-4" />
              <span className="hidden lg:inline">Owner</span>
            </Link>
          )}
          <Link
            to="/account"
            className="inline-flex items-center gap-1.5 rounded-lg px-2.5 py-1.5 font-medium text-neutral-600 hover:bg-black/5 hover:text-neutral-900"
            title="Account"
          >
            <UserRound className="h-4 w-4" />
            <span className="hidden max-w-[10rem] truncate md:inline">{user?.name || user?.email || 'Account'}</span>
          </Link>
          <button
            type="button"
            onClick={async () => {
              await logOut()
              navigate('/login', { replace: true })
            }}
            className="inline-flex items-center gap-1.5 rounded-lg px-2.5 py-1.5 font-medium text-neutral-600 hover:bg-black/5 hover:text-neutral-900"
            title="Log out"
          >
            <LogOut className="h-4 w-4" />
            <span className="hidden lg:inline">Log out</span>
          </button>
        </nav>
      </div>
    </header>
  )
}
