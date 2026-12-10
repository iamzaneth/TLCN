import type { ReactNode } from 'react'
import { Masthead } from '../../components/ui/Workspace'
import './adminWorkspace.css'

const links = [
  { href: '/admin', label: 'Chất lượng không khí' },
  { href: '/admin/operations', label: 'Vận hành nguồn' },
  { href: '/admin/emissions', label: 'Phát thải' },
  { href: '/admin/exceedances', label: 'Vượt ngưỡng' },
  { href: '/admin/exceedances/qcvn', label: 'Quy chuẩn QCVN' },
]

export function AdminShell({ path, children }: { path: string; children: ReactNode }) {
  const current = links.some(link => link.href === path) ? path : '/admin'
  return <div className="admin-shell">
    <Masthead section="Quản trị" />
    <nav className="admin-navigation" aria-label="Khu vực quản trị">
      <div className="shell-width">
        {links.map(link => <a key={link.href} href={link.href} aria-current={current === link.href ? 'page' : undefined}>{link.label}</a>)}
      </div>
    </nav>
    {children}
  </div>
}
