import { useEffect, useState } from 'react'
import { getActivity, getAgents, getApprovals, getTasks } from '../services/api'
export function useAgentData() {
 const [data,setData]=useState({loading:true,error:null,agents:[],tasks:[],approvals:[],activity:[]})
 const refresh=()=>Promise.all([getAgents(),getTasks(),getApprovals(),getActivity()]).then(([agents,tasks,approvals,activity])=>setData({loading:false,error:null,agents,tasks,approvals,activity})).catch(()=>setData(x=>({...x,loading:false,error:'Agent data could not be loaded. Check your session and backend connection.'})))
 useEffect(()=>{ refresh() },[])
 return {...data,refresh}
}
