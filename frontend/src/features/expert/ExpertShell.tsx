import { Brand, WorkspaceAccount } from '../../components/ui/Workspace'
import { useEffect, useId, useRef, useState, type MouseEvent, type ReactNode } from 'react'
import { expertNavigation } from './navigation'
import { useWorkspaceSearch } from '../../services/workspaceActivity'
import { ExpertNavIcon } from './ExpertNavIcon'
import './expert.css'
import './expertNavigation.css'

const groups = [
  {label:'Tra cứu',items:[{slug:'live',label:'Live / Streaming'},{slug:'history',label:'Lịch sử'}]},
  {label:'Phân tích',items:[{slug:'timeseries',label:'Chuỗi thời gian'},{slug:'distribution',label:'Phân bố'},{slug:'seasonality',label:'Mùa vụ'},{slug:'correlation',label:'Tương quan'},{slug:'spatial',label:'Không gian'}]},
  {label:'Kiểm tra dữ liệu',items:[{slug:'availability',label:'Độ phủ dữ liệu'},{slug:'exceedances',label:'Vượt ngưỡng'},{slug:'standards',label:'Điều kiện QCVN'}]},
]
export function ExpertShell({ active, children }: { active: string; children: ReactNode }) {
  const search = useWorkspaceSearch()
  const [open,setOpen]=useState(false)
  const [collapsed, setCollapsed] = useState(() => { try { return localStorage.getItem('clkk-expert-sidebar') === 'collapsed' } catch { return false } })
  const collapse = () => setCollapsed(value => { try { localStorage.setItem('clkk-expert-sidebar', value ? 'expanded' : 'collapsed') } catch { /* Optional preference. */ } return !value })
  const panelId=useId(),panel=useRef<HTMLElement>(null),trigger=useRef<HTMLButtonElement>(null)
  const contentId = useId()
  const selected=['station','province'].includes(active)?'history':active
  const group=groups.find(group=>group.items.some(item=>item.slug===selected))
  const current=group?.items.find(item=>item.slug===selected)?.label??'Tổng quan'
  useEffect(()=>{
    if(!open)return
    const returnTrigger = trigger.current, returnPanel = panel.current
    const previous=document.body.style.overflow
    document.body.style.overflow='hidden'
    const focus=requestAnimationFrame(()=>panel.current?.querySelector<HTMLButtonElement>('[data-close-navigation]')?.focus())
    const keyboard=(event:KeyboardEvent)=>{
      if(event.key==='Escape'){event.preventDefault();setOpen(false)}
      if(event.key==='Tab'){
        const items=panel.current?.querySelectorAll<HTMLElement>('a[href],button:not([disabled])')
        if(!items?.length)return
        const first=items[0],last=items[items.length-1]
        if(event.shiftKey&&document.activeElement===first){event.preventDefault();last.focus()}
        else if(!event.shiftKey&&document.activeElement===last){event.preventDefault();first.focus()}
      }
    }
    const resized=()=>{if(window.matchMedia('(min-width: 901px)').matches)setOpen(false)}
    document.addEventListener('keydown',keyboard)
    window.addEventListener('resize',resized)
    return()=>{
      cancelAnimationFrame(focus);document.body.style.overflow=previous
      document.removeEventListener('keydown',keyboard);window.removeEventListener('resize',resized)
      if(window.matchMedia('(max-width: 900px)').matches)returnTrigger?.focus({preventScroll:true})
      else returnPanel?.querySelector<HTMLElement>('[aria-current=page]')?.focus({preventScroll:true})
    }
  },[open])
  const navigate = (event: MouseEvent<HTMLAnchorElement>) => {
    if (event.button !== 0 || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return
    setOpen(false)

  }
  return <div className="ex-workspace" data-collapsed={collapsed}>
    <a className="ex-skip" href={`#${contentId}`}>Đến nội dung phân tích</a>
    <header className="ex-header" inert={open}>
      <Brand section="Chuyên gia" />
      <div className="ex-header-context"><button className="ex-collapse-sidebar" type="button" aria-controls={panelId} aria-label={collapsed ? 'Mở rộng thanh điều hướng' : 'Thu gọn thanh điều hướng'} aria-expanded={!collapsed} onClick={collapse}><ExpertNavIcon name="menu" /></button><span>{group?.label ?? 'Chuyên gia'} <b>/ {current}</b></span></div>
      <WorkspaceAccount />
    </header>
    <div className="ex-mobile-navigation" inert={open}>
      <button ref={trigger} type="button" aria-label="Mở menu chuyên gia" aria-controls={panelId} aria-expanded={open} onClick={()=>setOpen(true)}><ExpertNavIcon name="menu"/><span>Menu</span></button>
      <p><span>{group?.label??'Không gian chuyên gia'}</span><strong>{current}</strong></p>
    </div>
    {open&&<div className="ex-navigation-backdrop" aria-hidden="true" onClick={()=>setOpen(false)}/>}
    <div className="ex-layout">
      <aside id={panelId} ref={panel} className="ex-sidebar" data-open={open} role={open?'dialog':undefined} aria-modal={open?true:undefined} aria-label="Điều hướng chuyên gia">
        <div className="ex-navigation-heading"><strong>Điều hướng phân tích</strong><button type="button" data-close-navigation aria-label="Đóng menu chuyên gia" onClick={()=>setOpen(false)}><ExpertNavIcon name="close"/></button></div>
        <nav aria-label="Chuyên gia">
          <a data-route-resume className="ex-nav-overview" href={expertNavigation('',search)} title="Tổng quan" aria-label="Tổng quan" aria-current={selected===''?'page':undefined} onClick={navigate}><ExpertNavIcon name="overview"/><span>Tổng quan</span></a>
          {groups.map((group,index)=><section className="ex-nav-group" key={group.label} aria-labelledby={`${panelId}-group-${index}`}><h2 id={`${panelId}-group-${index}`}>{group.label}</h2><ul>{group.items.map(item=><li key={item.slug}><a data-route-resume href={expertNavigation(item.slug,search)} title={item.label} aria-label={item.label} aria-current={selected===item.slug?'page':undefined} onClick={navigate}><ExpertNavIcon name={item.slug}/><span>{item.label}</span></a></li>)}</ul></section>)}
        </nav>

      </aside>
      <div id={contentId} className="ex-main" tabIndex={-1} inert={open}>{children}</div>
    </div>
  </div>
}
