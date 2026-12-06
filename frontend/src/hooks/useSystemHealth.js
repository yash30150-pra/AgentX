import {readinessPresentation} from '../services/presentation'
import { useCallback, useEffect, useRef, useState } from 'react'
import { getApiHealth, getDatabaseHealth, getReadinessHealth } from '../services/api'
const initial={state:'loading',message:'Checking connection…'}
export function useSystemHealth(){
 const [api,setApi]=useState(initial),[database,setDatabase]=useState(initial),[readiness,setReadiness]=useState(initial),alive=useRef(false),sequence=useRef(0)
 const refresh=useCallback(async()=>{const current=++sequence.current;const results=await Promise.allSettled([getApiHealth(),getDatabaseHealth(),getReadinessHealth()]);if(!alive.current || current!==sequence.current)return;const [a,d,r]=results
 setApi(a.status==='fulfilled'?{state:a.value.status==='healthy'?'connected':'disconnected',label:a.value.status==='healthy'?'Backend responding':'Backend not healthy',message:a.value.status}:{state:'error',message:'API unavailable'})
 setDatabase(d.status==='fulfilled'?{state:d.value.status==='connected'?'connected':'disconnected',label:d.value.status==='connected'?'Connectivity verified':'Connectivity not verified',message:d.value.message}:{state:'error',message:'Database probe unavailable'})
 setReadiness(r.status==='fulfilled'?{...readinessPresentation(r.value),observation:r.value}:{state:'error',message:'Dependency readiness unavailable'})
 },[])
 useEffect(()=>{alive.current=true;refresh();const timer=setInterval(refresh,30000);return()=>{alive.current=false;sequence.current++;clearInterval(timer)}},[refresh]);return {api,database,readiness,refresh}
}
