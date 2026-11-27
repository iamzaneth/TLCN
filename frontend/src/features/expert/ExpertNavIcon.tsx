import type {ReactNode} from 'react'
const icons:Record<string,ReactNode>={
 overview:<><rect x="3" y="3" width="7" height="7" rx="1.5"/><rect x="14" y="3" width="7" height="7" rx="1.5"/><rect x="3" y="14" width="7" height="7" rx="1.5"/><rect x="14" y="14" width="7" height="7" rx="1.5"/></>,
 live:<><path d="M4 9a8 8 0 0 1 0 6M7 10a5 5 0 0 1 0 4m13-5a8 8 0 0 0 0 6m-3-5a5 5 0 0 0 0 4"/><circle cx="12" cy="12" r="2"/></>,
 history:<><path d="M3 10a9 9 0 1 1 2 8M3 4v6h6M12 7v5l3 2"/></>,
 timeseries:<><path d="M3 4v16h18M6 15l4-6 4 3 6-7"/></>,
 distribution:<><path d="M3 20h18M6 20v-6h4v6m0-10h4v10m0-15h4v15"/></>,
 seasonality:<><rect x="3" y="5" width="18" height="16" rx="2"/><path d="M7 3v4m10-4v4M3 11h18m-14 4h2m4 0h2m-8 3h2"/></>,
 correlation:<><path d="M3 4v16h18"/><circle cx="7" cy="15" r="1"/><circle cx="10" cy="10" r="1"/><circle cx="14" cy="12" r="1"/><circle cx="18" cy="6" r="1"/></>,
 spatial:<><path d="m3 6 6-3 6 3 6-3v15l-6 3-6-3-6 3Zm6-3v15m6-12v15"/></>,
 exceedances:<><path d="M3 3v17h18M4 10h3m3 0h3m3 0h5M8 20v-6m5 6v-8m5 8V5"/></>,
 availability:<><path d="m12 3 8 3v5c0 5-8 10-8 10S4 16 4 11V6Zm-4 9 3 3 5-6"/></>,
 standards:<><path d="M6 3h9l4 4v14H6Zm9 0v5h4M9 12h7m-7 4h5"/></>,
 menu:<path d="M4 6h16M4 12h16M4 18h16"/>,
 close:<path d="m6 6 12 12M6 18 18 6"/>,
 arrow:<path d="M5 12h14m-5-5 5 5-5 5"/>,
}
export function ExpertNavIcon({name}:{name:string}) {
 return <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.65" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" focusable="false">{icons[name]??icons.overview}</svg>
}
