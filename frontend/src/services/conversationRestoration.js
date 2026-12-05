export async function restoreConversation(input,{getConversation,getTask,getMessages}) {
  const id=input.trim()
  if(!/^[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}$/i.test(id))throw Object.assign(new Error('Enter a valid conversation or task ID.'),{status:422})
  let conversation
  try {conversation=await getConversation(id)}
  catch(error) {
    if(error.status!==404)throw error
    const task=await getTask(id)
    if(!task.conversation_id)throw new Error('This task has no available conversation.')
    conversation=await getConversation(task.conversation_id)
  }
  const messages=await getMessages(conversation.id)
  return {conversation,messages}
}

export function restorationError(error) {
  if(error.status===401)return 'Your session expired. Sign in again to restore this conversation.'
  if(error.status===403 || error.status===404)return 'Conversation or task not found for your account.'
  if(error.status===422)return 'Enter a valid conversation or task ID.'
  return 'Conversation could not be restored. Check the ID and connection, then retry.'
}
