import { Chatbot } from './components/Chatbot'
import { lazy, useEffect, useSyncExternalStore } from 'react'
import { useAuth } from './auth/AuthProvider'
import { AuthPage } from './auth/AuthPages'
import { PageLoading } from './components/ui/PageLoading'
import { installClientNavigation, navigateTo } from './services/navigation'
import { RetainedRoutes } from './components/RetainedRoutes'
import { subscribeWorkspaceRoute } from './services/workspaceActivity'

const DashboardModes = lazy(() => import('./features/live/DashboardModes').then(m => ({ default: m.DashboardModes })))
const ProvinceDetail = lazy(() => import('./pages/ProvinceDetail'))
const StationDetail = lazy(() => import('./pages/StationDetail'))
const AdminWorkspace = lazy(() => import('./pages/admin/AdminWorkspace'))
const ExpertBrowsing = lazy(() => import('./features/expert/ExpertBrowsing'))
const ExpertWorkspace = lazy(() => import('./features/expert/ExpertWorkspace'))
const ExpertShell = lazy(() => import('./features/expert/ExpertShell').then(module => ({ default: module.ExpertShell })))

const ExceedanceDashboard = lazy(() => import('./features/exceedances/ExceedanceDashboard'))
const RegulatoryDashboard = lazy(() => import('./features/exceedances/RegulatoryDashboard'))

function dashboardForPath(route: string, identity: string) {
  const url = new URL(route, location.origin), pathname = url.pathname
  const path = pathname.replace(/\/+$/, '') || '/'
  const province = path.match(/^\/(?:(admin)\/)?province\/([a-zA-Z0-9_-]+)$/)
  if (province) return <ProvinceDetail key={path} role={province[1] ?? 'user'} code={province[2]} />
  const station = path.match(/^\/(?:(admin)\/)?station$/)
  if (station) return <StationDetail key={path} role={station[1] ?? 'user'} />
  if (path === '/admin/exceedances') return <RegulatoryDashboard />
  if (path === '/admin/exceedances/qcvn') return <ExceedanceDashboard role="admin" />
  if (['/admin', '/admin/emissions', '/admin/operations'].includes(path)) return <AdminWorkspace key={identity} path={path} />
  if (path === '/') return <DashboardModes />
  if (path === '/expert/live') return <ExpertBrowsing mode="live" />
  if (path === '/expert/history') return <ExpertBrowsing mode="history" />
  if (path === '/expert/station') return <ExpertBrowsing mode="station" />
  if (path === '/expert/exceedances') return <ExpertShell active="exceedances"><RegulatoryDashboard role="expert" /></ExpertShell>
  if (path === '/expert/standards' || path === '/expert/exceedances/qcvn') return <ExpertShell active="standards"><ExceedanceDashboard role="expert" /></ExpertShell>
  const expertProvince = path.match(/^\/expert\/province\/([a-zA-Z0-9_-]+)$/)
  if (expertProvince) return <ExpertBrowsing mode="province" code={expertProvince[1]} />
  if (path === '/expert' || path.startsWith('/expert/')) return <ExpertWorkspace />
  return (
    <main className="mx-auto grid min-h-screen max-w-xl place-content-center gap-4 px-6 text-center">
      <h1 className="text-2xl font-semibold text-heading">Không tìm thấy trang</h1>
      <p className="text-sm text-muted">Đường dẫn này không thuộc dashboard quản lý hoặc dashboard người dùng.</p>
      <nav className="flex justify-center gap-3" aria-label="Chọn dashboard">
        <a className="rounded-lg bg-accent px-4 py-2 text-sm font-medium text-surface" href="/admin">Trang quản lý</a>
        <a className="rounded-lg border border-border bg-surface px-4 py-2 text-sm font-medium text-secondary" href="/">Về trang chủ</a>
      </nav>
    </main>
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
  const path = pathname.replace(/\/+$/, '') || '/'
  if (path === '/login') return <AuthPage />
  const required = path === '/admin' || path.startsWith('/admin/') ? 'admin' : path === '/expert' || path.startsWith('/expert/') ? 'expert' : null
  if (required && auth.loading) return <PageLoading message="Đang khôi phục phiên đăng nhập…" />
  if (required && !auth.isAuthenticated) return <LoginRedirect />
  if (required && (auth.role === 'user' || (required === 'admin' && auth.role !== 'admin'))) return <main className="p-8"><h1>403 — Không có quyền truy cập</h1><a className="text-accent underline" href="/">Về trang chủ</a></main>
  const identity = `${auth.user?.id ?? ''}:${auth.role ?? ''}`
  return <><RetainedRoutes key={identity} route={route} render={url => dashboardForPath(url, identity)} />{auth.isAuthenticated && <Chatbot key={identity} />}</>
}
