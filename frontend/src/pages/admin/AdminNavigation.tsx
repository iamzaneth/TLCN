export function AdminNavigation({ active }: { active: 'air' | 'emissions' | 'operations' }) {
  return <nav aria-label="Khu vực quản trị" className="mb-5 flex flex-wrap gap-2 border-b border-border pb-3">
    {([{ id: 'air', label: 'Tổng quan điều hành', href: '/admin' }, { id: 'emissions', label: 'Phân tích phát thải', href: '/admin/emissions' }, { id: 'operations', label: 'Giám sát vận hành', href: '/admin/operations' }] as const).map(item =>
      <a key={item.id} href={item.href} aria-current={item.id === active ? 'page' : undefined} className="inline-flex min-h-10 items-center rounded-lg px-4 text-sm font-medium text-muted hover:bg-accent-soft hover:text-accent aria-[current=page]:bg-accent aria-[current=page]:text-surface focus-visible:outline-2 focus-visible:outline-accent">{item.label}</a>)}
  </nav>
}
