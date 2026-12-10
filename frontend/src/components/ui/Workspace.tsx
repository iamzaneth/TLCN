import { useContext, type ComponentPropsWithoutRef, type ReactNode } from 'react'
import { ChatAccessContext, chatPanelId } from '../../services/chatAccess'
import { AccountBar } from '../../auth/AccountBar'
import { Button } from './Button'
import { DashboardIcon } from './DashboardIcon'

export function Brand({ section }: { section?: string }) {
  return <a className="product-brand" href="/" aria-label="Không khí Việt Nam, trang chủ">
    <span className="product-mark"><DashboardIcon name="air" /></span>
    <span className="product-name">Không khí Việt Nam</span>
    {section && <span className="product-section">{section}</span>}
  </a>
}

export function WorkspaceAccount() {
  const chat = useContext(ChatAccessContext)
  return <div className="product-account">
    {chat && <Button className="product-chat-button" variant="icon" title="Trợ lý AI" aria-label="Trợ lý AI"
      aria-expanded={chat.open} aria-controls={chat.open ? chatPanelId : undefined} onClick={event => chat.toggle(event.currentTarget)}>
      <DashboardIcon name="chat" />
    </Button>}
    <AccountBar />
  </div>
}

export function Masthead({ section, children }: { section?: string; children?: ReactNode }) {
  return <header className="product-header">
    <div className="product-header-inner"><Brand section={section} />{children}<WorkspaceAccount /></div>
  </header>
}

export function PageHeader({ title, description, context, actions, children, className = '' }: {
  title: ReactNode; description?: ReactNode; context?: ReactNode; actions?: ReactNode; children?: ReactNode; className?: string
}) {
  return <header className={`page-heading ${className}`}>
    <div className="page-heading-copy">
      {context && <p className="page-context">{context}</p>}
      <h1>{title}</h1>
      {description && <p className="page-description">{description}</p>}
      {children}
    </div>
    {actions && <div className="page-heading-actions">{actions}</div>}
  </header>
}

export function FilterToolbar({ children, className = '', ...props }: ComponentPropsWithoutRef<'section'>) {
  return <section className={`workspace-filter-bar ${className}`} {...props}>{children}</section>
}

export function Panel({ children, className = '', ...props }: ComponentPropsWithoutRef<'section'>) {
  return <section className={`workspace-panel ${className}`} {...props}>{children}</section>
}

type SummaryMetric = { label: string; value: string; detail: string; tone?: 'up' | 'down'; color?: string }

export function MetricSummary({ metrics, label, busy }: { metrics: SummaryMetric[]; label: string; busy?: boolean }) {
  return <dl className="metric-summary" data-columns={metrics.length} aria-label={label} aria-busy={busy}>
    {metrics.map(metric => <div key={metric.label}>
      <dt>{metric.label}</dt>
      <dd style={{ color: metric.color }}>{busy ? '—' : metric.value}</dd>
      <dd data-tone={metric.tone}>{metric.detail}</dd>
    </div>)}
  </dl>
}

export function ChartContainer({ children, className = '', ...props }: ComponentPropsWithoutRef<'section'>) {
  return <section className={`chart-frame ${className}`} {...props}>{children}</section>
}

export function ChartHeading({ title, id, detail, actions }: { title: ReactNode; id?: string; detail?: ReactNode; actions?: ReactNode }) {
  return <header className="chart-heading">
    <div><h2 id={id}>{title}</h2>{detail && <div className="chart-description">{detail}</div>}</div>
    {actions}
  </header>
}

export function MapFrame({ children, className = '', ...props }: ComponentPropsWithoutRef<'section'>) {
  return <section className={`map-frame ${className}`} {...props}>{children}</section>
}
