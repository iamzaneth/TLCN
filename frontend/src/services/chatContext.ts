import { useEffect } from 'react'
const contexts = new Map<string, Record<string, string>>()
export function useChatContext(values: object, active = true) {
  const serialized = JSON.stringify(values)
  const path = location.pathname
  useEffect(() => {
    if (!active) return
    const context: Record<string,string> = {}
    Object.entries(JSON.parse(serialized)).forEach(([key,value]) => {
      if (value != null) context[key] = String(value).slice(0,300)
    })
    contexts.set(path,context)
    return () => { if (contexts.get(path) === context) contexts.delete(path) }
  }, [serialized, path, active])
}
export function dashboardChatContext() { return contexts.get(location.pathname) ?? {} }
