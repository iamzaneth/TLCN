import { lazy, Suspense, useEffect, useSyncExternalStore } from 'react'
import { useAuth } from './auth/AuthProvider'
import { AuthPage } from './auth/AuthPages'
import { PageLoading } from './components/ui/PageLoading'

const DashboardModes = lazy(() => import('./features/live/DashboardModes').then(m => ({ default: m.DashboardModes })))
const ProvinceDetail = lazy(() => import('./pages/ProvinceDetail'))
const StationDetail = lazy(() => import('./pages/StationDetail'))
const AdminEmissions = lazy(() => import('./pages/admin/AdminEmissions'))
const ExpertBrowsing = lazy(() => import('./features/expert/ExpertBrowsing'))
const ExpertWorkspace = lazy(() => import('./features/expert/ExpertWorkspace'))
const AdminOperations = lazy(() => import('./pages/admin/AdminOperations'))

const ExceedanceDashboard = lazy(() => import('./features/exceedances/ExceedanceDashboard'))

function dashboardForPath(pathname: string) {
  const path = pathname.replace(/\/+$/, '') || '/'
  const province = path.match(/^\/(?:(admin)\/)?province\/([a-zA-Z0-9_-]+)$/)
  if (province) return <ProvinceDetail role={province[1] ?? 'user'} code={province[2]} />
  const station = path.match(/^\/(?:(admin)\/)?station$/)
  if (station) return <StationDetail role={station[1] ?? 'user'} />
  if (path === '/admin/exceedances') return <ExceedanceDashboard admin />
  if (path === '/admin') return <DashboardModes admin />
  if (path === '/') return <DashboardModes />
  if (path === '/expert/live') return <ExpertBrowsing mode="live" />
  if (path === '/expert/history') return <ExpertBrowsing mode="history" />
  if (path === '/expert/station') return <ExpertBrowsing mode="station" />
  const expertProvince = path.match(/^\/expert\/province\/([a-zA-Z0-9_-]+)$/)
  if (expertProvince) return <ExpertBrowsing mode="province" code={expertProvince[1]} />
  if (path === '/expert' || path.startsWith('/expert/')) return <ExpertWorkspace />
  if (path === '/admin/emissions') return <AdminEmissions />
  if (path === '/admin/operations') return <AdminOperations />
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
  useEffect(() => { window.location.replace('/login') }, [])
  return <PageLoading message="Đang chuyển đến trang đăng nhập…" />
}

const subscribe = (listener: () => void) => { window.addEventListener('popstate', listener); return () => window.removeEventListener('popstate', listener) }
export default function App() {
  const pathname = useSyncExternalStore(subscribe, () => window.location.pathname, () => '/')
  const auth = useAuth()
  const path = pathname.replace(/\/+$/, '') || '/'
  if (path === '/login') return <AuthPage />
  const required = path === '/admin' || path.startsWith('/admin/') ? 'admin' : path === '/expert' || path.startsWith('/expert/') ? 'expert' : null
  if (required && auth.loading) return <PageLoading message="Đang khôi phục phiên đăng nhập…" />
  if (required && !auth.isAuthenticated) return <LoginRedirect />
  if (required && (auth.role === 'user' || (required === 'admin' && auth.role !== 'admin'))) return <main className="p-8"><h1>403 — Không có quyền truy cập</h1><a className="text-accent underline" href="/">Về trang chủ</a></main>
  return (<>
    <Suspense
      fallback={
        <PageLoading message="Đang tải dashboard…" />
      }
    >
      {dashboardForPath(pathname)}
    </Suspense></>
  )
}
