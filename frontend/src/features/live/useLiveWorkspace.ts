import { useCallback, useEffect, useMemo, useState } from 'react'
import { useChatContext } from '../../services/chatContext'
import { useWorkspaceActive, useWorkspaceRoute } from '../../services/workspaceActivity'
import { loadVietnamProvinceMapData } from '../geography/provinceMapData'
import { locationLabel } from './locationLabels'
import { filteredLocations } from './model'
import { useLiveData } from './useLiveData'

function initialFilters(search: string) { const p = new URLSearchParams(search); return { source: p.get('live_source') ?? '', province: p.get('live_province') ?? '', freshness: p.get('live_freshness') ?? '' } }

export function useLiveWorkspace(active: boolean) {
  const workspaceActive = useWorkspaceActive()
  const isActive = active && workspaceActive
  const state = useLiveData(isActive)
  const route = useWorkspaceRoute(), currentSearch = new URL(route, location.origin).search
  const filters = useMemo(() => initialFilters(currentSearch), [currentSearch])
  useChatContext({ ...filters, mode: 'live' }, isActive)
  const [search, setSearch] = useState('')
  const [selected, setSelected] = useState<string | null>(null)
  const [sort, setSort] = useState('name')
  const [provinces, setProvinces] = useState<{ code: string; name: string }[]>([])
  useEffect(() => {
    let current = true
    loadVietnamProvinceMapData().then(data => {
      if (current) setProvinces(data.features.filter(f => f.properties.regionKind !== 'archipelago').map(f => ({ code: f.properties.code, name: f.properties.name })).sort((a,b) => a.name.localeCompare(b.name, 'vi')))
    }).catch(() => {})
    return () => { current = false }
  }, [])
  const change = useCallback((key: keyof typeof filters, value: string) => {
    const url = new URL(window.location.href)
    const name = `live_${key}`
    if (value) url.searchParams.set(name, value); else url.searchParams.delete(name)
    window.history.replaceState(null, '', `${url.pathname}${url.search}${url.hash}`); window.dispatchEvent(new Event('expert:scope'))
  }, [])
  const resetFilters = () => { setSearch(''); const url = new URL(window.location.href); ['source', 'province', 'freshness'].forEach(key => url.searchParams.delete(`live_${key}`)); window.history.replaceState(null, '', `${url.pathname}${url.search}${url.hash}`); window.dispatchEvent(new Event('expert:scope')) }
  const hasFilters = Boolean(search || filters.source || filters.province || filters.freshness)
  const selectProvince = useCallback((code: string) => { change('province', code); setSelected(null) }, [change])
  const clearProvince = useCallback(() => { change('province', ''); setSelected(null) }, [change])
  const visible = useMemo(() => filteredLocations(state.locations, filters.source, filters.province, filters.freshness, search).sort((a,b) => sort === 'aqi' ? a.source.localeCompare(b.source) || (b.overall_aqi ?? -1) - (a.overall_aqi ?? -1) : locationLabel(a).localeCompare(locationLabel(b), 'vi')), [state.locations, filters, search, sort])
  const selectedLocation = visible.find(l => l.id === selected) ?? null
  const selectedProvince = provinces.find(item => item.code === filters.province) ?? null
  const provinceCodes = useMemo(() => new Set(provinces.map(p => p.code)), [provinces])
  const close = () => { setSelected(null); setTimeout(() => document.querySelector<HTMLElement>('[data-live-active=true] .live-explorer [role="tabpanel"]:not([hidden]) .live-location-row')?.focus(), 0) }
  return { state, isActive, filters, search, setSearch, selected, setSelected, sort, setSort, provinces, change, resetFilters, hasFilters, selectProvince, clearProvince, visible, selectedLocation, selectedProvince, provinceCodes, close }
}
