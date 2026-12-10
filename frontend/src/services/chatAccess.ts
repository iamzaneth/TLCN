import { createContext } from 'react'

export const ChatAccessContext = createContext<{
  open: boolean
  toggle: (trigger: HTMLButtonElement) => void
} | null>(null)

export const chatPanelId = 'assistant-panel'
