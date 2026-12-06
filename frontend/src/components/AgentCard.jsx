import {Network,TrendingUp,Headset,Bot} from 'lucide-react'
import {Badge} from './ui/Primitives'
import {humanLabel} from '../services/presentation'
const icons={supervisor:Network,sales:TrendingUp,support:Headset}
export default function AgentCard({agent,tasks=[]}){
 const Icon=icons[agent.agent_type] || Bot,related=tasks.filter(t=>t.agent_id===agent.id)
 const tools=[...new Set(related.flatMap(t=>(t.result?.tools || []).map(row=>row.tool_name).filter(Boolean)))]
 return <article className="ax-panel ax-agent-card" data-agent-type={agent.agent_type}><div className="ax-panel-heading"><span className="ax-brand-icon"><Icon aria-label={humanLabel(agent.agent_type)+' agent'} size={22}/></span><div className="ax-agent-status"><small>Configured status</small><Badge value={agent.status}/></div></div><h2>{agent.name}</h2><p className="ax-muted">{agent.description}</p><p className="ax-runtime-note">Runtime availability: not probed</p><p className="ax-muted">{related.length} associated tasks in loaded history</p><h3>Tools in associated task history</h3>{tools.length?<ul className="ax-tool-labels">{tools.map(tool=><li key={tool}><span>{humanLabel(tool)}</span><details><summary>Technical identifier</summary><code>{tool}</code></details></li>)}</ul>:<p className="ax-muted">No tool evidence loaded for this agent.</p>}<details className="ax-agent-details"><summary>Agent identifier</summary><code>{agent.id}</code></details></article>
}
