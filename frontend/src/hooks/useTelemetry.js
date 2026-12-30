import {useEffect} from 'react';
import {apiFetch} from '../api.js';

export function useTelemetry(){
  useEffect(()=>{
    let last=Date.now(),sent=false;
    const ping=async(reason)=>{
      try{
        await apiFetch('/api/telemetry/care-check',{
          method:'POST',
          headers:{'Content-Type':'application/json'},
          body:JSON.stringify({student_id:'demo-student',event:reason,route:location.pathname,occurred_at:new Date().toISOString()}),
        });
      }catch{}
    };
    const move=()=>{last=Date.now();sent=false};
    const err=()=>ping('client_error');
    window.addEventListener('mousemove',move,{passive:true});
    window.addEventListener('keydown',move);
    window.addEventListener('error',err);
    const timer=setInterval(()=>{if(!sent&&Date.now()-last>=180000){sent=true;ping('idle_3m')}},15000);
    return()=>{clearInterval(timer);window.removeEventListener('mousemove',move);window.removeEventListener('keydown',move);window.removeEventListener('error',err)};
  },[]);
}
