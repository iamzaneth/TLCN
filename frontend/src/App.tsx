import { lazy, Suspense, useEffect, useSyncExternalStore } from 'react'
import { useAuth } from './auth/AuthProvider'
import { AuthPage } from './auth/AuthPages'
import { AccountBar } from './auth/AccountBar'

const DashboardModes = lazy(() => import('./features/live/DashboardModes').then(m => ({ default: m.DashboardModes })))
const ProvinceDetail = lazy(() => import('./pages/ProvinceDetail'))
const StationDetail = lazy(() => import('./pages/StationDetail'))
const AdminEmissions = lazy(() => import('./pages/admin/AdminEmissions'))
const AdminOperations = lazy(() => import('./pages/admin/AdminOperations'))

const ExceedanceDashboard = lazy(() => import('./features/exceedances/ExceedanceDashboard'))

function dashboardForPath(pathname: string) {
  const path = pathname.replace(/\/+$/, '') || '/'
  const province = path.match(/^\/(user|admin)\/province\/([a-zA-Z0-9_-]+)$/)
  if (province) return <ProvinceDetail role={province[1]} code={province[2]} />
  const station = path.match(/^\/(user|admin)\/station$/)
  if (station) return <StationDetail role={station[1]} />
  if (path === '/user/exceedances' || path === '/admin/exceedances') return <ExceedanceDashboard admin={path.startsWith('/admin')} />
  if (path === '/admin') return <DashboardModes admin />
  if (path === '/' || path === '/user') return <DashboardModes />
  if (path === '/expert') return <main className="mx-auto max-w-4xl p-8"><h1 className="text-2xl font-semibold text-heading">Khu vực chuyên gia</h1><p className="mt-4 text-muted">Các chức năng phân tích chuyên sâu đang được phát triển.</p></main>
  if (path === '/admin/emissions') return <AdminEmissions />
  if (path === '/admin/operations') return <AdminOperations />
  return (
    <main className="mx-auto grid min-h-screen max-w-xl place-content-center gap-4 px-6 text-center">
      <h1 className="text-2xl font-semibold text-heading">Không tìm thấy trang</h1>
      <p className="text-sm text-muted">Đường dẫn này không thuộc dashboard quản lý hoặc dashboard người dùng.</p>
      <nav className="flex justify-center gap-3" aria-label="Chọn dashboard">
        <a className="rounded-lg bg-accent px-4 py-2 text-sm font-medium text-surface" href="/admin">Trang quản lý</a>
        <a className="rounded-lg border border-border bg-surface px-4 py-2 text-sm font-medium text-secondary" href="/user">Trang người dùng</a>
      </nav>
    </main>
  )
}

function LoginRedirect() {
  useEffect(() => { window.location.replace('/login') }, [])
  return <p role="status" className="p-8">Đang chuyển đến trang đăng nhập…</p>
}

const subscribe = (listener: () => void) => { window.addEventListener('popstate', listener); return () => window.removeEventListener('popstate', listener) }
export default function App() {
  const pathname = useSyncExternalStore(subscribe, () => window.location.pathname, () => '/')
  const auth = useAuth()
  const path = pathname.replace(/\/+$/, '') || '/'
  if (path === '/login' || path === '/signup') return <AuthPage signup={path === '/signup'} />
  const required = path === '/admin' || path.startsWith('/admin/') ? 'admin' : path === '/expert' || path.startsWith('/expert/') ? 'expert' : null
  if (required && auth.loading) return <p role="status" className="p-8">Đang kiểm tra quyền truy cập…</p>
  if (required && !auth.isAuthenticated) return <LoginRedirect />
  if (required && (auth.role === 'user' || (required === 'admin' && auth.role !== 'admin'))) return <main className="p-8"><h1>403 — Không có quyền truy cập</h1><a className="text-accent underline" href="/user">Trang người dùng</a></main>
  return (<><AccountBar />
    <Suspense
      fallback={
        <p role="status" className="p-8 text-muted">
          Đang tải dashboard…
        </p>
      }
    >
      {dashboardForPath(pathname)}
    </Suspense></>
  )
}
