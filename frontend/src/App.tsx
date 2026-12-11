import { ChatAccessContext } from './services/chatAccess'
import { AdminShell } from './pages/admin/AdminNavigation'
import { Masthead, PageHeader, Panel } from './components/ui/Workspace'
import { lazy, Suspense, useCallback, useEffect, useMemo, useRef, useState, useSyncExternalStore } from 'react'
import { useAuth } from './auth/AuthProvider'
import { AuthPage } from './auth/AuthPages'
import { PageLoading } from './components/ui/PageLoading'
import { installClientNavigation, navigateTo } from './services/navigation'
import { RetainedRoutes } from './components/RetainedRoutes'
import { subscribeWorkspaceRoute } from './services/workspaceActivity'

const Chatbot = lazy(() => import('./components/Chatbot').then(module => ({ default: module.Chatbot })))
const loadPublic = () => import('./features/live/PublicMonitoring')
const loadAdmin = () => import('./pages/admin/AdminWorkspace')
const loadExpert = () => import('./features/expert/ExpertWorkspace')
const PublicMonitoring = lazy(loadPublic)
const ProvinceDetail = lazy(() => import('./pages/ProvinceDetail'))
const StationDetail = lazy(() => import('./pages/StationDetail'))
const AdminWorkspace = lazy(loadAdmin)
const ExpertBrowsing = lazy(() => import('./features/expert/ExpertBrowsing'))
const ExpertWorkspace = lazy(loadExpert)
const ExpertShell = lazy(() => import('./features/expert/ExpertShell').then(module => ({ default: module.ExpertShell })))

const ExceedanceDashboard = lazy(() => import('./features/exceedances/ExceedanceDashboard'))
const RegulatoryDashboard = lazy(() => import('./features/exceedances/RegulatoryDashboard'))

function dashboardForPath(route: string, identity: string) {
  const url = new URL(route, location.origin), pathname = url.pathname
  const path = pathname.replace(/\/+$/, '') || '/'
  const province = path.match(/^\/(?:(admin)\/)?province\/([a-zA-Z0-9_-]+)$/)
  if (province) {
    const detail = <ProvinceDetail key={path} role={province[1] ?? 'user'} code={province[2]} />
    return province[1] ? <AdminShell path={path}>{detail}</AdminShell> : <><Masthead />{detail}</>
  }
  const station = path.match(/^\/(?:(admin)\/)?station$/)
  if (station) {
    const detail = <StationDetail key={path} role={station[1] ?? 'user'} />
    return station[1] ? <AdminShell path={path}>{detail}</AdminShell> : <><Masthead />{detail}</>
  }
  if (path === '/admin/exceedances') return <AdminShell path={path}><RegulatoryDashboard /></AdminShell>
  if (path === '/admin/exceedances/qcvn') return <AdminShell path={path}><ExceedanceDashboard role="admin" /></AdminShell>
  if (['/admin', '/admin/emissions', '/admin/operations'].includes(path)) return <AdminShell path={path}><AdminWorkspace key={identity} path={path} /></AdminShell>
  if (path === '/') return <PublicMonitoring />
  if (path === '/expert/live') return <ExpertBrowsing mode="live" />
  if (path === '/expert/history') return <ExpertBrowsing mode="history" />
  if (path === '/expert/station') return <ExpertBrowsing mode="station" />
  if (path === '/expert/exceedances') return <ExpertShell active="exceedances"><RegulatoryDashboard role="expert" /></ExpertShell>
  if (path === '/expert/standards' || path === '/expert/exceedances/qcvn') return <ExpertShell active="standards"><ExceedanceDashboard role="expert" /></ExpertShell>
  const expertProvince = path.match(/^\/expert\/province\/([a-zA-Z0-9_-]+)$/)
  if (expertProvince) return <ExpertBrowsing mode="province" code={expertProvince[1]} />
  if (path === '/expert' || path.startsWith('/expert/')) return <ExpertWorkspace />
  return (
    <><Masthead /><main className="mx-auto grid min-h-screen max-w-xl place-content-center gap-4 px-6 text-center">
      <h1 className="text-2xl font-semibold text-heading">Không tìm thấy trang</h1>
      <p className="text-sm text-muted">Đường dẫn này không thuộc dashboard quản lý hoặc dashboard người dùng.</p>
      <nav className="flex justify-center gap-3" aria-label="Chọn dashboard">
        <a className="rounded-lg bg-accent px-4 py-2 text-sm font-medium text-surface" href="/admin">Trang quản lý</a>
        <a className="rounded-lg border border-border bg-surface px-4 py-2 text-sm font-medium text-secondary" href="/">Về trang chủ</a>
      </nav>
    </main></>
  )
}

function LoginRedirect() {
  useEffect(() => { navigateTo('/login', true) }, [])
  return <PageLoading message="Đang chuyển đến trang đăng nhập…" />
}

export default function App() {
  const route = useSyncExternalStore(subscribeWorkspaceRoute, () => window.location.pathname + window.location.search, () => '/')
  const pathname = route.split('?')[0]
  useEffect(() => installClientNavigation(), [])
  const auth = useAuth()
  useEffect(() => {
    const connection = (navigator as Navigator & { connection?: { saveData?: boolean; effectiveType?: string } }).connection
    if (connection?.saveData || connection?.effectiveType?.endsWith('2g')) return
    const preload = (event: Event) => {
      const link = event.target instanceof Element ? event.target.closest<HTMLAnchorElement>('a[href]') : null
      if (!link || link.origin !== location.origin || link.pathname === location.pathname) return
      const loader = link.pathname === '/' ? loadPublic
        : link.pathname === '/admin' && auth.role === 'admin' ? loadAdmin
        : link.pathname === '/expert' && (auth.role === 'admin' || auth.role === 'expert') ? loadExpert : null
      if (loader) void loader().catch(() => {})
    }
    document.addEventListener('pointerover', preload)
    document.addEventListener('focusin', preload)
    return () => {
      document.removeEventListener('pointerover', preload)
      document.removeEventListener('focusin', preload)
    }
  }, [auth.role])
  const path = pathname.replace(/\/+$/, '') || '/'
  if (path === '/login') return <AuthPage />
  const required = path === '/admin' || path.startsWith('/admin/') ? 'admin' : path === '/expert' || path.startsWith('/expert/') ? 'expert' : null
  if (required && auth.loading) return <PageLoading message="Đang khôi phục phiên đăng nhập…" />
  if (required && !auth.isAuthenticated) return <LoginRedirect />
  if (required && (auth.role === 'user' || (required === 'admin' && auth.role !== 'admin'))) return <>
    <Masthead />
    <main className="auth-main"><Panel>
      <PageHeader title="403 — Không có quyền truy cập" description="Tài khoản hiện tại chưa được cấp quyền vào khu vực này." />
      <a className="text-accent underline underline-offset-4" href="/">Về bản đồ quan trắc</a>
    </Panel></main>
  </>
  const identity = `${auth.user?.id ?? ''}:${auth.role ?? ''}`
  return <ApplicationWorkspace key={identity} identity={identity} route={route} authenticated={auth.isAuthenticated} />
}

function ApplicationWorkspace({ identity, route, authenticated }: { identity: string; route: string; authenticated: boolean }) {
  const [chatOpen, setChatOpen] = useState(false)
  const [chatVisited, setChatVisited] = useState(false)
  const chatTrigger = useRef<HTMLButtonElement>(null)
  const toggleChat = useCallback((trigger: HTMLButtonElement) => {
    chatTrigger.current = trigger
    setChatVisited(true)
    setChatOpen(open => !open)
  }, [])
  const closeChat = useCallback(() => {
    setChatOpen(false)
    const button = chatTrigger.current
    if (button?.isConnected && !button.closest('[hidden], [inert]')) button.focus({ preventScroll: true })
  }, [])
  const renderRoute = useCallback((url: string) => dashboardForPath(url, identity), [identity])
  const chatAccess = useMemo(() => authenticated ? { open: chatOpen, toggle: toggleChat } : null, [authenticated, chatOpen, toggleChat])
  return <ChatAccessContext value={chatAccess}>
    <RetainedRoutes route={route} render={renderRoute} />
    {authenticated && chatVisited && <Suspense fallback={null}><Chatbot open={chatOpen} onClose={closeChat} /></Suspense>}
  </ChatAccessContext>
}
