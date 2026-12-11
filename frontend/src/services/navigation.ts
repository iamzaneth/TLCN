/** Preserve normal browser behavior for downloads, new tabs and external links. */
let restore: ((url: URL, resume: boolean) => URL) | undefined
export function registerRouteRestore(resolve: (url: URL, resume: boolean) => URL) {
  restore = resolve
  return () => { if (restore === resolve) restore = undefined }
}
export function navigateTo(href: string, replace = false) {
  const url = new URL(href, location.href)
  if (url.origin !== location.origin) return
  if (location.pathname !== url.pathname) window.dispatchEvent(new Event('workspace:leaving'))
  history[replace ? 'replaceState' : 'pushState'](null, '', url.pathname + url.search + url.hash)
  window.dispatchEvent(new PopStateEvent('popstate'))
  window.scrollTo({ top: 0, behavior: 'instant' })
}
export function installClientNavigation() {
  const click = (event: MouseEvent) => {
    if (event.defaultPrevented || event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return
    const link = event.target instanceof Element ? event.target.closest<HTMLAnchorElement>('a[href]') : null
    if (!link || link.target && link.target !== '_self' || link.hasAttribute('download') || link.relList.contains('external')) return
    let url = new URL(link.href, location.href)
    if (url.origin !== location.origin || !/^\/(?:$|login\/?$|admin(?:\/|$)|expert(?:\/|$)|province\/|station\/?$)/.test(url.pathname)) return
    if (url.pathname === location.pathname && url.search === location.search) return
    url = restore?.(url, link.hasAttribute('data-route-resume')) ?? url
    event.preventDefault()
    navigateTo(url.href)
  }
  document.addEventListener('click', click)
  return () => document.removeEventListener('click', click)
}
