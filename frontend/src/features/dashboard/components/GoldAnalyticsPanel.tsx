import { AQI_BANDS, MISSING_AQI_COLOR } from '../../../shared/aqiPalette'
import { useEffect, useState } from 'react'
import type { DashboardMetadata, Pollutant } from '../types'
import { goldRead } from '../api/goldApi'
import { useWorkspaceActive } from '../../../services/workspaceActivity'

interface QualityRow { pollutant:string;valid_measurements:number;expected_hours:number;missing_hours:number;absent_slots?:number;missing_value_slots?:number;invalid_measurements:number;latest_observation_time:string|null }
interface Distribution { counts:Record<string,number>;series_days:number }
const day=86400000,offset=7*3600000
function localMidnight(instant:string,end=false) {
  const value=Date.parse(instant)
  return new Date(Math.floor((value+offset)/day)*day-offset+(end?day:0)).toISOString()
}

export function GoldAnalyticsPanel({metadata,pollutant,provinceCode}:{metadata?:DashboardMetadata|null;pollutant:Pollutant;provinceCode:string}) {
  const active = useWorkspaceActive()
  const [state,setState]=useState<{key:string;quality:QualityRow[];distribution:Distribution|null;error:string|null}>({key:'',quality:[],distribution:null,error:null})
  const source=metadata?.source
  const timeline=metadata?.publishedTimelineId
  const compatibility=metadata?.compatibilityId
  const start=metadata?.queryStart ? localMidnight(metadata.queryStart) : metadata?.start ? localMidnight(metadata.start) : undefined
  const end=metadata?.queryEnd ? localMidnight(metadata.queryEnd,true) : metadata?.end ? localMidnight(metadata.end) : undefined
  const key=JSON.stringify([timeline,compatibility,start,end,provinceCode,source])
  useEffect(()=>{
    if(!timeline || !active)return
    const controller=new AbortController()
    const params=new URLSearchParams({timeline_id:timeline})
    if(compatibility)params.set('compatibility_id',compatibility)
    if(start)params.set('start',start)
    if(end)params.set('end',end)
    const distribution=new URLSearchParams(params)
    if(source==='cams')distribution.set('method_version','cams-model-aqi-trapezoidal-v2')
    if(provinceCode!=='all')distribution.set('admin_code',provinceCode)
    async function read(path:string):Promise<Record<string, unknown>> {
      return await goldRead(path,controller.signal) as Record<string, unknown>
    }
    Promise.all([read(`history/quality?${params}`),read(`history/aqi-distribution?${distribution}`)])
      .then(([quality,distribution])=>{
        if (!Array.isArray(quality?.rows) || !distribution || typeof distribution.counts !== 'object' || !distribution.counts) throw new Error('Dữ liệu phân tích chưa hợp lệ.')
        if(!controller.signal.aborted)setState({key,quality:quality.rows as QualityRow[],distribution:distribution as unknown as Distribution,error:null})
      })
      .catch(()=>{if(!controller.signal.aborted)setState({key,quality:[],distribution:null,error:'Chưa tải được phân tích chất lượng dữ liệu. Vui lòng thử lại sau.'})})
    return ()=>controller.abort()
  },[timeline,compatibility,start,end,provinceCode,source,key,active])
  if(!timeline)return null
  const ready=state.key===key
  const rows=ready?state.quality.filter(row=>row.pollutant===(pollutant==='aqi'?'pm25':pollutant)):[]
  const valid=rows.reduce((sum,row)=>sum+row.valid_measurements,0),expected=rows.reduce((sum,row)=>sum+row.expected_hours,0)
  return <section className="my-4 rounded-card border border-border bg-surface p-4" aria-label="Chất lượng nguồn và phân bố AQI ngày">
    <h2 className="text-sm font-semibold text-heading">Chất lượng nguồn và phân bố AQI ngày</h2>
    <p className="mt-1 text-xs text-muted">Khoảng thời gian: {start && new Date(start).toLocaleDateString('vi-VN',{timeZone:'Asia/Ho_Chi_Minh'})} → {end && new Date(Date.parse(end)-1).toLocaleDateString('vi-VN',{timeZone:'Asia/Ho_Chi_Minh'})} · giờ Việt Nam.</p>
    {!ready?<p role="status">Đang tải phân tích chất lượng dữ liệu…</p>:state.error?<p role="alert">{state.error}</p>:<>
      <p className="mt-2 text-sm">Mẫu hợp lệ {valid.toLocaleString('vi-VN')} / {expected.toLocaleString('vi-VN')} giờ kỳ vọng{expected?` · ${(100*valid/expected).toFixed(1)}%`:''} · Không dùng được {rows.reduce((sum,row)=>sum+row.missing_hours,0)} · Chưa có mẫu {rows.every(row=>typeof row.absent_slots==='number') ? rows.reduce((sum,row)=>sum+(row.absent_slots??0),0) : 'chưa xác minh'} · Thiếu giá trị {rows.every(row=>typeof row.missing_value_slots==='number') ? rows.reduce((sum,row)=>sum+(row.missing_value_slots??0),0) : 'chưa xác minh'} · Không hợp lệ {rows.reduce((sum,row)=>sum+row.invalid_measurements,0)}</p>
      <ul className="mt-3 flex flex-wrap gap-2 text-xs">{Object.entries(state.distribution?.counts ?? {}).map(([category, count]) => {
        const band = AQI_BANDS.find(item => item.key === category)
        return <li className="inline-flex items-center gap-1.5 rounded-md border border-border px-2 py-1" key={category}>
          <i className="size-2.5 rounded-sm" style={{ backgroundColor: band?.background ?? MISSING_AQI_COLOR.background }} aria-hidden="true" />
          <span>{band?.label ?? (category === 'unavailable' ? 'Chưa đủ điều kiện' : 'Chưa phân loại')}</span>
          <strong className="tabular-nums">{count.toLocaleString('vi-VN')}</strong>
        </li>
      })}</ul>
      {metadata?.missingScopes?.length ? <p className="mt-2 text-xs text-muted">Có {metadata.missingScopes.length} khoảng thời gian chưa có dữ liệu.</p>:null}
    </>}
  </section>
}
