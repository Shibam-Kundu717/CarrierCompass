import {useMemo,useState,useEffect} from 'react';
import {Check,Plus,Flame,ChevronLeft,ChevronRight,BookOpen,Footprints,Droplets,Brain,Code2,Trash2,CalendarDays} from 'lucide-react';
import '../habit-sheet.css';

const API=import.meta.env.VITE_API_URL||'';
const defaults=[{id:'learn',name:'Learn for 25 minutes',icon:BookOpen,color:'green'},{id:'build',name:'Build something small',icon:Code2,color:'blue'},{id:'move',name:'Get some movement',icon:Footprints,color:'orange'},{id:'water',name:'Drink enough water',icon:Droplets,color:'cyan'},{id:'reflect',name:'Reflect & reset',icon:Brain,color:'violet'}];
const icons={learn:BookOpen,build:Code2,move:Footprints,water:Droplets,reflect:Brain,check:Check};
const dateKey=d=>`${d.getFullYear()}-${String(d.getMonth()+1).padStart(2,'0')}-${String(d.getDate()).padStart(2,'0')}`;
function read(){try{const saved=JSON.parse(localStorage.getItem('cc-habits-v1'));return saved?{...saved,habits:saved.habits.map(h=>({...h,icon:icons[h.id]||Check}))}:{habits:defaults,checks:{}}}catch{return{habits:defaults,checks:{}}}}

export default function HabitTracker(){
  const[data,setData]=useState(read),[monthOffset,setMonthOffset]=useState(0),[newFrequency,setNewFrequency]=useState('daily'),[affirmation,setAffirmation]=useState(()=>localStorage.getItem('cc-habit-affirmation')||'Focused, intentional, and ready for the month ahead.');
  const today=new Date(),monthStart=new Date(today.getFullYear(),today.getMonth()+monthOffset,1);
  const days=useMemo(()=>Array.from({length:new Date(monthStart.getFullYear(),monthStart.getMonth()+1,0).getDate()},(_,i)=>new Date(monthStart.getFullYear(),monthStart.getMonth(),i+1)),[monthStart.getFullYear(),monthStart.getMonth()]);
  const todayKey=dateKey(today),dailyHabits=data.habits.filter(h=>h.frequency!=='weekly'),weeklyHabits=data.habits.filter(h=>h.frequency==='weekly');
  const weekGroups=useMemo(()=>Array.from({length:Math.ceil(days.length/7)},(_,i)=>({index:i,days:days.slice(i*7,i*7+7)})),[days]);
  const availableDays=days.filter(d=>dateKey(d)<=todayKey).length;
  const availableWeeks=weekGroups.filter(group=>dateKey(group.days[0])<=todayKey);
  const done=(data.checks[todayKey]||[]).filter(id=>dailyHabits.some(h=>h.id===id)).length;
  const percent=Math.round(done/Math.max(dailyHabits.length,1)*100);
  const monthChecks=days.reduce((sum,d)=>sum+(data.checks[dateKey(d)]||[]).filter(id=>dailyHabits.some(h=>h.id===id)).length,0)+weeklyHabits.reduce((sum,h)=>sum+availableWeeks.filter(group=>group.days.some(d=>(data.checks[dateKey(d)]||[]).includes(h.id))).length,0);
  const monthPossible=availableDays*dailyHabits.length+availableWeeks.length*weeklyHabits.length;
  const leaderboard=data.habits.map(h=>{const weekly=h.frequency==='weekly',total=weekly?availableWeeks.length:availableDays,count=weekly?availableWeeks.filter(group=>group.days.some(d=>(data.checks[dateKey(d)]||[]).includes(h.id))).length:days.filter(d=>dateKey(d)<=todayKey&&(data.checks[dateKey(d)]||[]).includes(h.id)).length;return {...h,rate:total?Math.round(count/total*100):0}}).sort((a,b)=>b.rate-a.rate).slice(0,5);

  useEffect(()=>{
    let alive=true;
    async function sync(){
      try{
        let response=await fetch(`${API}/api/habits?user_id=demo-student&days=366`);
        if(response.status===422)response=await fetch(`${API}/api/habits?user_id=demo-student&days=31`);
        if(!response.ok)return;
        let remote=(await response.json()).habits||[];
        const local=read();
        if(!remote.length&&!localStorage.getItem('cc-habits-api-initialized')){
          const idMap={};
          for(const habit of local.habits){
            let existing=remote.find(h=>h.habit_name.toLowerCase()===habit.name.toLowerCase());
            if(!existing){const created=await fetch(`${API}/api/habits`,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({user_id:'demo-student',habit_name:habit.name,frequency:habit.frequency})});if(created.ok)existing=await created.json()}
            if(existing)idMap[habit.id]=existing.id;
          }
          for(const [day,habitIds] of Object.entries(local.checks))for(const habitId of habitIds){const id=idMap[habitId];if(id)await fetch(`${API}/api/habits/${id}/check`,{method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify({user_id:'demo-student',check_date:day,completed:true})})}
          let refreshed=await fetch(`${API}/api/habits?user_id=demo-student&days=366`);
          if(refreshed.status===422)refreshed=await fetch(`${API}/api/habits?user_id=demo-student&days=31`);
          if(refreshed.ok)remote=(await refreshed.json()).habits||[];
        }
        localStorage.setItem('cc-habits-api-initialized','1');
        if(alive&&remote.length){
          const next={habits:remote.map(h=>({id:h.id,name:h.habit_name,frequency:h.frequency,icon:icons[defaults.find(x=>x.name===h.habit_name)?.id]||Check,color:defaults.find(x=>x.name===h.habit_name)?.color||'green',streak_count:h.streak_count})),checks:{}};
          for(const h of remote)for(const day of h.checks||[]){(next.checks[day]??=[]).push(h.id)}
          setData(next);localStorage.setItem('cc-habits-v1',JSON.stringify(next));window.dispatchEvent(new Event('cc-habits-updated'));
        }
      }catch{/* local-first operation continues while the API is offline */}
    }
    sync();return()=>{alive=false};
  },[]);

  const persist=next=>{setData(next);localStorage.setItem('cc-habits-v1',JSON.stringify(next));window.dispatchEvent(new Event('cc-habits-updated'))};
  async function toggle(habitId,key){
    const checks=new Set(data.checks[key]||[]),completed=!checks.has(habitId);
    completed?checks.add(habitId):checks.delete(habitId);
    persist({...data,checks:{...data.checks,[key]:[...checks]}});
    await fetch(`${API}/api/habits/${habitId}/check`,{method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify({user_id:'demo-student',check_date:key,completed})}).catch(()=>{});
  }
  async function addHabit(){
    const name=window.prompt('What small habit would you like to build?');if(!name?.trim())return;
    const habit={id:`h${Date.now()}`,name:name.trim(),icon:Check,color:'green',frequency:newFrequency};
    persist({...data,habits:[...data.habits,habit]});
    try{const response=await fetch(`${API}/api/habits`,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({user_id:'demo-student',habit_name:habit.name,frequency:habit.frequency})});if(response.ok){const saved=await response.json();setData(current=>{const next={...current,habits:current.habits.map(h=>h.id===habit.id?{...h,id:saved.id}:h)};localStorage.setItem('cc-habits-v1',JSON.stringify(next));return next})}}catch{}
  }
  async function removeHabit(habit){
    if(!window.confirm(`Remove “${habit.name}” from your habit tracker?`))return;
    if(typeof habit.id==='string'&&!habit.id.startsWith('h')){
      try{
        const response=await fetch(`${API}/api/habits/${habit.id}?user_id=demo-student`,{method:'DELETE'});
        if(!response.ok)throw new Error('The habit could not be removed from your account.');
        localStorage.setItem('cc-habits-api-initialized','1');
      }catch(error){window.alert(error.message||'Could not reach the habit service. Please try again.');return}
    }
    const removedId=habit.id;
    persist({...data,habits:data.habits.filter(item=>item.id!==removedId),checks:Object.fromEntries(Object.entries(data.checks).map(([day,ids])=>[day,ids.filter(id=>id!==removedId)]))});
  }
  let streak=0;for(let i=0;i<365;i++){const d=new Date(today);d.setDate(today.getDate()-i);const c=data.checks[dateKey(d)]||[];if(c.length)streak++;else if(i>0)break}
  const chooseMonth=value=>setMonthOffset((monthStart.getFullYear()-today.getFullYear())*12+Number(value)-today.getMonth());
  const chooseYear=value=>setMonthOffset((Number(value)-today.getFullYear())*12+monthStart.getMonth()-today.getMonth());
  const editAffirmation=()=>{const value=window.prompt('Write a short reminder for this month.',affirmation);if(value?.trim()){setAffirmation(value.trim());localStorage.setItem('cc-habit-affirmation',value.trim())}};

  return <section className="dash-card habit-card sheets-habit-card">
    <div className="card-title-row"><div><div className="dash-eyebrow">YOUR MONTHLY WORKSHEET</div><h2>Habit tracker</h2><p>One small check at a time. Your progress saves as you go.</p></div><div className="habit-add-actions"><select aria-label="New habit frequency" value={newFrequency} onChange={e=>setNewFrequency(e.target.value)}><option value="daily">Daily</option><option value="weekly">Weekly</option></select><button className="add-habit" onClick={addHabit}><Plus size={15}/> Add habit</button></div></div>
    <div className="sheets-toolbar"><div className="sheets-month"><CalendarDays size={15}/><button onClick={()=>setMonthOffset(monthOffset-1)} aria-label="Previous month"><ChevronLeft size={15}/></button><select aria-label="Choose month" value={monthStart.getMonth()} onChange={e=>chooseMonth(e.target.value)}>{Array.from({length:12},(_,i)=><option key={i} value={i} disabled={monthStart.getFullYear()===today.getFullYear()&&i>today.getMonth()}>{new Date(2000,i,1).toLocaleDateString('en',{month:'long'})}</option>)}</select><select aria-label="Choose year" value={monthStart.getFullYear()} onChange={e=>chooseYear(e.target.value)}>{Array.from({length:4},(_,i)=>today.getFullYear()-i).map(year=><option key={year} value={year}>{year}</option>)}</select><button onClick={()=>monthOffset<0&&setMonthOffset(monthOffset+1)} aria-label="Next month" disabled={monthOffset===0}><ChevronRight size={15}/></button></div><button className="sheets-today" onClick={()=>setMonthOffset(0)} disabled={monthOffset===0}>Today</button><span className="sheets-sheet-label">Sheet 1 | {data.habits.length} habits</span></div>
    <div className="sheets-affirmation"><div><span>MONTHLY AFFIRMATION</span><p>{affirmation}</p></div><button onClick={editAffirmation}>Edit reminder</button></div>
    <div className="sheets-progress-chart"><span>WEEKLY ACTIVITY</span><div>{weekGroups.map(group=>{const valid=group.days.filter(d=>dateKey(d)<=todayKey),count=valid.reduce((sum,d)=>sum+(data.checks[dateKey(d)]||[]).filter(id=>dailyHabits.some(h=>h.id===id)).length,0),max=Math.max(1,...weekGroups.map(item=>item.days.filter(d=>dateKey(d)<=todayKey).reduce((sum,d)=>sum+(data.checks[dateKey(d)]||[]).filter(id=>dailyHabits.some(h=>h.id===id)).length,0)));return <div className="sheets-chart-column" key={group.index}><i style={{height:`${Math.max(count?8:0,count/max*100)}%`}}/><small>W{group.index+1}</small></div>})}</div></div><div className="sheets-week-progress">{weekGroups.map(group=>{const valid=group.days.filter(d=>dateKey(d)<=todayKey),total=valid.length*dailyHabits.length,checks=valid.reduce((sum,d)=>sum+(data.checks[dateKey(d)]||[]).filter(id=>dailyHabits.some(h=>h.id===id)).length,0),rate=total?Math.round(checks/total*100):0;return <div className="sheets-week-stat" key={group.index}><span>WEEK {group.index+1}</span><div className="sheets-week-ring" style={{'--ring-pct':`${rate*3.6}deg`}}><b>{rate}%</b></div><small>{checks} check-ins</small></div>})}</div>
    <div className="sheets-summary"><div><span>COMPLETED TODAY</span><b>{done}<small> / {dailyHabits.length}</small></b><i style={{'--fill':`${percent}%`}}/></div><div><span>MONTHLY CHECK-INS</span><b>{monthChecks}<small> / {monthPossible}</small></b><i style={{'--fill':`${Math.round(monthChecks/Math.max(monthPossible,1)*100)}%`}}/></div><div><span>CURRENT STREAK</span><b><Flame size={16}/>{streak}<small> days</small></b></div></div>
    <div className="sheets-top-habits"><div className="sheets-top-heading"><b>TOP HABITS</b><span>Monthly completion</span></div>{leaderboard.map((h,index)=><div className="sheets-top-row" key={h.id}><strong>{index+1}</strong><span title={h.name}>{h.name}</span><i><em style={{width:`${h.rate}%`}}/></i><b>{h.rate}%</b></div>)}</div><div className="sheets-section-title"><b>DAILY HABITS</b><span>Check off each day you complete a habit</span></div><div className="sheets-grid-wrap"><div className="sheets-grid" style={{'--day-count':days.length}}><div className="sheets-cell sheets-week-corner">WEEK</div>{weekGroups.map(group=><div key={group.index} className={`sheets-week-band week-color-${group.index%5}`} style={{gridColumn:`span ${group.days.length}`}}>week {group.index+1}</div>)}<div className="sheets-week-total"></div>
      <div className="sheets-cell sheets-corner">HABIT</div>{days.map(d=><div className={`sheets-cell sheets-date week-color-${Math.floor((d.getDate()-1)/7)%5} ${dateKey(d)===todayKey?'today-col':''}`} key={dateKey(d)}><small>{d.toLocaleDateString('en',{weekday:'short'})}</small><b>{d.getDate()}</b></div>)}<div className="sheets-cell sheets-total-head">MONTH</div>
      {dailyHabits.map((h,index)=>{const Icon=h.icon||Check,checkedCount=days.filter(d=>dateKey(d)<=todayKey&&(data.checks[dateKey(d)]||[]).includes(h.id)).length;return <div className="sheets-row" key={h.id}>
        <div className="sheets-cell sheets-habit-name"><span className="sheets-row-number">{index+1}</span><i className={`habit-icon ${h.color}`}><Icon size={13}/></i><span className="habit-label" title={h.name}>{h.name}</span><button className="habit-remove" aria-label={`Remove ${h.name}`} title={`Remove ${h.name}`} onClick={()=>removeHabit(h)}><Trash2 size={12}/></button></div>
        {days.map(d=>{const k=dateKey(d),checked=(data.checks[k]||[]).includes(h.id);return <button key={k} aria-label={`${h.name}, ${k}`} disabled={k>todayKey} onClick={()=>toggle(h.id,k)} className={`sheets-cell sheets-check week-color-${Math.floor((d.getDate()-1)/7)%5} ${checked?'checked':''} ${k===todayKey?'today-col':''}`}><span>{checked&&<Check size={12}/>}</span></button>})}
        <div className="sheets-cell sheets-month-total">{Math.round(checkedCount/Math.max(availableDays,1)*100)}%</div>
      </div>})}
      {!dailyHabits.length&&<div className="sheets-empty">Add a daily habit to start filling in this month.</div>}
    </div></div>
    {weeklyHabits.length>0&&<><div className="sheets-section-title weekly-title"><b>WEEKLY HABITS</b><span>Complete each habit once during the week</span></div><div className="sheets-grid-wrap"><div className="sheets-weekly-grid" style={{'--week-count':weekGroups.length}}><div className="sheets-cell sheets-corner">HABIT</div>{weekGroups.map(group=><div key={group.index} className={`sheets-cell sheets-date week-color-${group.index%5}`}>W{group.index+1}<small>{group.days[0].getDate()} to {group.days[group.days.length-1].getDate()}</small></div>)}<div className="sheets-cell sheets-total-head">MONTH</div>{weeklyHabits.map((h,index)=>{const Icon=h.icon||Check,hitWeeks=weekGroups.filter(group=>group.days.some(d=>(data.checks[dateKey(d)]||[]).includes(h.id))).length;return <div className="sheets-row" key={h.id}><div className="sheets-cell sheets-habit-name"><span className="sheets-row-number">{index+1}</span><i className={`habit-icon ${h.color}`}><Icon size={13}/></i><span className="habit-label">{h.name}</span><button className="habit-remove" aria-label={`Remove ${h.name}`} onClick={()=>removeHabit(h)}><Trash2 size={12}/></button></div>{weekGroups.map(group=>{const hit=group.days.find(d=>(data.checks[dateKey(d)]||[]).includes(h.id));const validDays=group.days.filter(d=>dateKey(d)<=todayKey);const target=hit||validDays[validDays.length-1];return <button key={group.index} className={`sheets-cell sheets-check week-color-${group.index%5} ${hit?'checked':''}`} disabled={!target} aria-label={`${h.name}, week ${group.index+1}`} onClick={()=>target&&toggle(h.id,dateKey(hit||target))}><span>{hit&&<Check size={12}/>}</span></button>})}<div className="sheets-cell sheets-month-total">{availableWeeks.length?Math.round(hitWeeks/availableWeeks.length*100):0}%</div></div>})}</div></div></>}
    <div className="habit-foot"><span>Click a cell to mark that day complete. Past check-ins stay saved when you change months.</span><div className="habit-legend"><i/> Done <i className="empty-dot"/> Not done</div></div>
  </section>
}
