import { chatPanelId } from '../services/chatAccess'
import { dashboardChatContext } from '../services/chatContext'
import { useEffect, useRef, useState } from 'react'
import ReactMarkdown, { type Components } from 'react-markdown'
import { Button } from './ui/Button'
import { DashboardIcon } from './ui/DashboardIcon'
import { DataTable, TableRegion } from './ui/DataTable'
import remarkGfm from 'remark-gfm'
import { authenticatedFetch } from '../auth/client'
import { useAuth } from '../auth/AuthProvider'
import './chatbot.css'

type Message = { role: 'user' | 'assistant'; content: string }
const markdownComponents: Components = {
  table: ({ children }) => <TableRegion label="Bảng trong câu trả lời"><DataTable>{children}</DataTable></TableRegion>,
}

export function Chatbot({ open, onClose }: { open: boolean; onClose: () => void }) {
  const { role } = useAuth()
  const field = useRef<HTMLTextAreaElement>(null)
  const [messages, setMessages] = useState<Message[]>([])
  const [input, setInput] = useState(''), [busy, setBusy] = useState(false), [error, setError] = useState('')
  const controller = useRef<AbortController | null>(null)
  const failed = useRef<{ message: string; history: Message[]; context: Record<string,string> } | null>(null)
  const end = useRef<HTMLDivElement>(null)
  useEffect(() => () => controller.current?.abort(), [])
  useEffect(() => { end.current?.parentElement?.scrollTo({ top: end.current.offsetTop }) }, [messages, busy, open])
  useEffect(() => { if (open) field.current?.focus({ preventScroll: true }) }, [open])
  useEffect(() => {
    if (!open) return
    const escape = (event: KeyboardEvent) => { if (event.key === 'Escape' && !event.defaultPrevented) onClose() }
    document.addEventListener('keydown', escape)
    return () => document.removeEventListener('keydown', escape)
  }, [open, onClose])
  const reset = () => { controller.current?.abort(); controller.current = null; setBusy(false); setMessages([]); setError(''); failed.current = null }
  const send = async (retry = false, suggestion?: string) => {
    if (busy) return
    const message = suggestion ?? input.trim()
    if (!retry && !message) return
    const context: Record<string,string> = { path: location.pathname, ...dashboardChatContext() }
    new URLSearchParams(location.search).forEach((value,key) => { if (['province','province_code','provinceCode','source','metric','pollutant','start','end','resolution','series_id','method_version','timeline_id'].includes(key)) context[key] = value.slice(0,300) })
    const payload = retry ? failed.current : { message, history: messages.slice(-12).map(m => ({...m, content:m.content.slice(0,1900)})), context: Object.fromEntries(Object.entries(context).slice(0,15)) }
    if (!payload) return
    failed.current = payload
    if (!retry) { setMessages(m => [...m, { role: 'user', content:message }]); setInput('') }
    setError(''); setBusy(true)
    const abort = new AbortController(); controller.current = abort
    try {
      const response = await authenticatedFetch('/api/chatbot/chat', { method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(payload), signal:AbortSignal.any([abort.signal, AbortSignal.timeout(65000)]) })
      const data = await response.json()
      if (!response.ok) throw new Error(typeof data.detail === 'string' ? data.detail : 'Yêu cầu chưa hợp lệ. Hãy thu hẹp câu hỏi.')
      if (controller.current !== abort) return
      setMessages(m => [...m, { role:'assistant', content:data.message }]); failed.current = null
    } catch (e) { if (controller.current === abort) setError(e instanceof Error && e.name !== 'TimeoutError' ? e.message : 'Hết thời gian chờ. Vui lòng thử lại.') }
    finally { if (controller.current === abort) { setBusy(false); controller.current = null } }
  }
  const suggestions = role === 'admin' ? ['Xếp hạng ưu tiên kiểm soát ô nhiễm năm gần nhất có dữ liệu', 'Phát thải theo ngành có dữ liệu nào?'] : role === 'expert' ? ['Có thể phân tích tương quan CAMS như thế nào?', 'Kiểm tra độ phủ các nguồn dữ liệu'] : ['AQI và PM2.5 khác nhau thế nào?', 'Chất lượng không khí hiện tại ở Hà Nội?']
  if (!open) return null
  return <div className="aq-chat">
    <section id={chatPanelId} className="aq-chat-window" aria-label="Trợ lý chất lượng không khí">
      <header><strong>Trợ lý không khí</strong><Button variant="ghost" onClick={reset}>Hội thoại mới</Button><Button variant="icon" aria-label="Đóng chat" onClick={onClose}><DashboardIcon name="close" /></Button></header>
      <div className="aq-chat-messages" role="log" aria-live="polite">
        {!messages.length && <><p>Hỏi về chất lượng không khí và dữ liệu dashboard.</p>{suggestions.map(s => <button className="aq-chat-suggestion" key={s} onClick={() => void send(false,s)}>{s}</button>)}</>}
        {messages.map((m,i) => <article key={i} className={`aq-chat-${m.role}`}><small>{m.role === 'user' ? 'Bạn' : 'Trợ lý'}</small><ReactMarkdown components={markdownComponents} remarkPlugins={[remarkGfm]}>{m.content}</ReactMarkdown></article>)}
        {busy && <p role="status">Đang tra cứu và xử lý…</p>}
        {error && <div role="alert"><p>{error}</p><button onClick={() => void send(true)}>Thử lại</button></div>}<div ref={end}/>
      </div>
      <form onSubmit={e => { e.preventDefault(); void send() }}><textarea ref={field} className="ui-control" aria-label="Tin nhắn" maxLength={4000} rows={2} value={input} onChange={e => setInput(e.target.value)} placeholder="Hỏi trợ lý…" disabled={busy || !!error}/><Button variant="primary" disabled={busy || !!error || !input.trim()} type="submit">Gửi</Button></form>
    </section>
  </div>
}
