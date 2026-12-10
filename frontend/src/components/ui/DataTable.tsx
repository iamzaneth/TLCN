import type { ComponentPropsWithoutRef } from 'react'

type RegionProps = Omit<ComponentPropsWithoutRef<'div'>, 'aria-label' | 'role' | 'tabIndex'> & { label?: string }

/** One semantic table owns both the header and body geometry. The region owns scrolling. */
export function TableRegion({ label, className = '', children, ...props }: RegionProps) {
  return <div {...props} className={`table-region ${className}`} aria-label={label} role="region" tabIndex={0}>{children}</div>
}

export function DataTable({ className = '', ...props }: ComponentPropsWithoutRef<'table'>) {
  return <table className={`ui-table ${className}`} {...props} />
}
