import './App.css'
import { lazy, Suspense, useEffect } from 'react'
import { BrowserRouter, HashRouter, Navigate, Routes, Route, useNavigate } from 'react-router-dom'
import toast from 'react-hot-toast'
import { useTaskPolling } from '@/hooks/useTaskPolling.ts'
import { useCheckBackend } from '@/hooks/useCheckBackend.ts'
import { systemCheck } from '@/services/system.ts'
import BackendInitDialog from '@/components/BackendInitDialog'
import StartupBanner from '@/components/SystemDiagnostic/StartupBanner'
import BackendHealthIndicator from '@/components/BackendHealth/BackendHealthIndicator'
import Index from '@/pages/Index.tsx'
import { HomePage } from './pages/HomePage/Home.tsx'
import LandingPage from '@/pages/Landing'
import AuthPage from '@/pages/Auth'
import { ForgotPasswordPage, ResetPasswordPage } from '@/pages/Auth/PasswordReset'
import AccountPage from '@/pages/Account'
import { useAuthStore } from '@/store/authStore'
import { NEED_KEY_EVENT } from '@/utils/request'

// 非首屏页面使用 React.lazy 按需加载
const Onboarding = lazy(() => import('@/pages/Onboarding'))
const SettingPage = lazy(() => import('./pages/SettingPage/index.tsx'))

// 桌面端首启引导守卫：未完成 onboarding 时强制跳到 /onboarding
function OnboardingGuard({ children }: { children: React.ReactNode }) {
  const isTauri = typeof window !== 'undefined' && '__TAURI_INTERNALS__' in window
  // 仅在 Tauri 桌面端拦截；纯 web 端不打扰用户
  if (!isTauri) return <>{children}</>
  if (localStorage.getItem('bilinote-onboarded') !== '1') return <Navigate to="/onboarding" replace />
  return <>{children}</>
}
const Model = lazy(() => import('@/pages/SettingPage/Model.tsx'))
const ProviderForm = lazy(() => import('@/components/Form/modelForm/Form.tsx'))
const Monitor = lazy(() => import('@/pages/SettingPage/Monitor.tsx'))
const Downloader = lazy(() => import('@/pages/SettingPage/Downloader.tsx'))
const DownloaderForm = lazy(() => import('@/components/Form/DownloaderForm/Form.tsx'))
const TranscriberPage = lazy(() => import('@/pages/SettingPage/transcriber.tsx'))
const NotFoundPage = lazy(() => import('@/pages/NotFoundPage'))

function FullPageLoading() {
  return (
    <div className="sensei-paper flex h-screen items-center justify-center text-neutral-500">Loading…</div>
  )
}

// SENSEI: pages that need an account. Signed-out visitors go to the login page.
function RequireAuth({ children, admin = false }: { children: React.ReactNode; admin?: boolean }) {
  const status = useAuthStore(s => s.status)
  const user = useAuthStore(s => s.user)
  if (status === 'checking') return <FullPageLoading />
  if (status !== 'signed_in' || !user) return <Navigate to="/login" replace />
  if (admin && !user.is_admin) return <Navigate to="/app" replace />
  return <>{children}</>
}

// Login, sign-up and the landing page send signed-in users straight to their notes.
function GuestOnly({ children }: { children: React.ReactNode }) {
  const status = useAuthStore(s => s.status)
  if (status === 'signed_in') return <Navigate to="/app" replace />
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
    if (status === 'signed_out' && /^\/(app|account|settings)/.test(window.location.pathname)) {
      navigate('/login', { replace: true })
    }
  }, [status, navigate])
  return null
}

function App() {
  useTaskPolling(3000) // 每 3 秒轮询一次
  // SENSEI: starts waking the backend while the visitor reads the landing page.
  const { loading, initialized, failed, lastError, retry } = useCheckBackend()
  const bootstrap = useAuthStore(s => s.bootstrap)

  // 在后端初始化完成后执行系统检查
  useEffect(() => {
    if (initialized) {
      bootstrap()
      systemCheck().catch(() => undefined)
    }
  }, [initialized, bootstrap])

  // 桌面端使用 HashRouter 避免刷新 404；Web 端继续使用 BrowserRouter
  const isTauri = typeof window !== 'undefined' && '__TAURI_INTERNALS__' in window
  const Router = isTauri ? HashRouter : BrowserRouter

  // Everything except the landing page waits for the backend (a free server may be asleep).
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
    <>
      <StartupBanner />
      {initialized && <BackendHealthIndicator />}
      <Router>
        <SenseiEvents />
        <Suspense fallback={<FullPageLoading />}>
          <Routes>
            <Route path="/" element={isTauri ? <Navigate to="/app" replace /> : <GuestOnly><LandingPage /></GuestOnly>} />
            <Route path="/login" element={backendGate(<GuestOnly><AuthPage mode="login" /></GuestOnly>)} />
            <Route path="/signup" element={backendGate(<GuestOnly><AuthPage mode="signup" /></GuestOnly>)} />
            <Route path="/forgot-password" element={backendGate(<GuestOnly><ForgotPasswordPage /></GuestOnly>)} />
            <Route path="/reset-password" element={backendGate(<ResetPasswordPage />)} />
            <Route path="/account" element={backendGate(<RequireAuth><AccountPage /></RequireAuth>)} />
            <Route path="/onboarding" element={<Onboarding />} />
            <Route path="/app" element={backendGate(<RequireAuth><OnboardingGuard><Index /></OnboardingGuard></RequireAuth>)}>
              <Route index element={<HomePage />} />
            </Route>
            <Route path="/settings" element={backendGate(<RequireAuth admin><SettingPage /></RequireAuth>)}>
              <Route index element={<Navigate to="model" replace />} />
              <Route path="model" element={<Model />}>
                <Route path="new" element={<ProviderForm isCreate />} />
                <Route path=":id" element={<ProviderForm />} />
              </Route>
              <Route path="download" element={<Downloader />}>
                <Route path=":id" element={<DownloaderForm />} />
              </Route>
              <Route path="transcriber" element={<TranscriberPage />} />
              <Route path="monitor" element={<Monitor />}></Route>
              <Route path="*" element={<NotFoundPage />} />
            </Route>
            <Route path="*" element={<NotFoundPage />} />
          </Routes>
        </Suspense>
      </Router>
    </>
  )
}

export default App
