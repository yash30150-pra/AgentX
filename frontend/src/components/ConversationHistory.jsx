export default function ConversationHistory({conversations=[],conversationId,onSelect}) {
 return <div className="ax-conversation-list" aria-label="Conversation history" role="list">
  {conversations.map(conversation=><div className="ax-conversation-entry" role="listitem" key={conversation.id}>
   <button type="button" className="ax-conversation-select" aria-current={conversationId===conversation.id?'true':undefined} title={conversation.title} aria-label={conversation.title+' · '+conversation.id} onClick={()=>onSelect(conversation.id)}>
    <span className="ax-conversation-title">{conversation.title}</span>
    <span className="ax-conversation-id">ID · {conversation.id.slice(0,8)}</span>
   </button>
   <details className="ax-conversation-details"><summary>Full title and ID</summary><p>{conversation.title}</p><code>{conversation.id}</code></details>
  </div>)}
 </div>
}
