import { useCallback, useEffect, useRef, useState } from 'react'
import { getActivity, getAgents, getApprovals, getTasks } from '../services/api'
export function useAgentData() {
 const [data,setData]=useState({loading:true,error:null,agents:[],tasks:[],approvals:[],activity:[]}),alive=useRef(false),sequence=useRef(0)
 const refresh=useCallback(async()=>{const current=++sequence.current;if(alive.current)setData(x=>({...x,loading:true}));try{const [agents,tasks,approvals,activity]=await Promise.all([getAgents(),getTasks(),getApprovals(),getActivity()]);if(alive.current && current===sequence.current)setData({loading:false,error:null,agents,tasks,approvals,activity})}catch{if(alive.current && current===sequence.current)setData(x=>({...x,loading:false,error:'Agent data could not be loaded. Check your session and backend connection.'}))}},[])
 useEffect(()=>{alive.current=true;refresh();const timer=setInterval(refresh,30000);return()=>{alive.current=false;sequence.current++;clearInterval(timer)}},[refresh])
 return {...data,refresh}
}
