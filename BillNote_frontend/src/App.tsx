import './App.css'
import { lazy, Suspense, useEffect } from 'react'
import { BrowserRouter, Navigate, Routes, Route, useNavigate } from 'react-router-dom'
import toast from 'react-hot-toast'
import { useCheckBackend } from '@/hooks/useCheckBackend.ts'
import BackendInitDialog from '@/components/BackendInitDialog'
import LandingPage from '@/pages/Landing'
import AuthPage from '@/pages/Auth'
import { ForgotPasswordPage, ResetPasswordPage } from '@/pages/Auth/PasswordReset'
import { useAuthStore } from '@/store/authStore'
import { NEED_KEY_EVENT } from '@/utils/request'

const NotebooksPage = lazy(() => import('@/pages/Notebooks'))
const NotebookPage = lazy(() => import('@/pages/Notebook'))
const AccountPage = lazy(() => import('@/pages/Account'))
const OwnerPage = lazy(() => import('@/pages/Owner'))
const NotFoundPage = lazy(() => import('@/pages/NotFoundPage'))

function FullPageLoading() {
  return (
    <div className="sensei-paper flex h-screen items-center justify-center text-neutral-500">Loading…</div>
  )
}

// Pages that need an account. Signed-out visitors go to the login page.
function RequireAuth({ children }: { children: React.ReactNode }) {
  const status = useAuthStore(s => s.status)
  const user = useAuthStore(s => s.user)
  if (status === 'checking') return <FullPageLoading />
  if (status !== 'signed_in' || !user) return <Navigate to="/login" replace />
  return <>{children}</>
}

// The owner dashboard: owners only (the server checks too).
function RequireOwner({ children }: { children: React.ReactNode }) {
  const user = useAuthStore(s => s.user)
  if (!user?.is_admin) return <Navigate to="/notebooks" replace />
  return <>{children}</>
}

// Login, sign-up and the landing page send signed-in students straight to their notebooks.
function GuestOnly({ children }: { children: React.ReactNode }) {
  const status = useAuthStore(s => s.status)
  if (status === 'signed_in') return <Navigate to="/notebooks" replace />
  return <>{children}</>
}

// Listens for app-wide events from the API client that need navigation.
function SenseiEvents() {
  const navigate = useNavigate()
  const status = useAuthStore(s => s.status)
  useEffect(() => {
    const needKey = () => {
      toast('Add your free Gemini key first', { icon: '🔑' })
      navigate('/account')
    }
    window.addEventListener(NEED_KEY_EVENT, needKey)
    return () => window.removeEventListener(NEED_KEY_EVENT, needKey)
  }, [navigate])
  useEffect(() => {
    if (status === 'signed_out' && /^\/(notebooks|account)/.test(window.location.pathname)) {
      navigate('/login', { replace: true })
    }
  }, [status, navigate])
  return null
}

function App() {
  // Starts waking the backend while the visitor reads the landing page (a free server may be asleep).
  const { loading, initialized, failed, lastError, retry } = useCheckBackend()
  const bootstrap = useAuthStore(s => s.bootstrap)

  useEffect(() => {
    if (initialized) bootstrap()
  }, [initialized, bootstrap])

  const backendGate = (children: React.ReactNode) =>
    initialized ? (
      children
    ) : (
      <>
        <div className="sensei-paper h-screen" />
        <BackendInitDialog open={loading} failed={failed} lastError={lastError} onRetry={retry} />
      </>
    )

  return (
    <BrowserRouter>
      <SenseiEvents />
      <Suspense fallback={<FullPageLoading />}>
        <Routes>
          <Route path="/" element={<GuestOnly><LandingPage /></GuestOnly>} />
          <Route path="/login" element={backendGate(<GuestOnly><AuthPage mode="login" /></GuestOnly>)} />
          <Route path="/signup" element={backendGate(<GuestOnly><AuthPage mode="signup" /></GuestOnly>)} />
          <Route path="/forgot-password" element={backendGate(<GuestOnly><ForgotPasswordPage /></GuestOnly>)} />
          <Route path="/reset-password" element={backendGate(<ResetPasswordPage />)} />
          <Route path="/notebooks" element={backendGate(<RequireAuth><NotebooksPage /></RequireAuth>)} />
          <Route path="/notebooks/:id" element={backendGate(<RequireAuth><NotebookPage /></RequireAuth>)} />
          <Route path="/account" element={backendGate(<RequireAuth><AccountPage /></RequireAuth>)} />
          <Route path="/owner" element={backendGate(<RequireAuth><RequireOwner><OwnerPage /></RequireOwner></RequireAuth>)} />
          {/* Old addresses from v1 */}
          <Route path="/app/*" element={<Navigate to="/notebooks" replace />} />
          <Route path="/settings/*" element={<Navigate to="/account" replace />} />
          <Route path="*" element={<NotFoundPage />} />
        </Routes>
      </Suspense>
    </BrowserRouter>
  )
}

export default App
