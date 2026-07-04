import request from '/src/utils/request'
import { useUserTokenStore } from '/src/stores/token.js'

/**
 * Stream agent chat via SSE (Spring Boot proxy -> Python AI service).
 *
 * SSE message format: data: {"type":"text","content":"..."}\n\n
 * Sentinel: {"type":"done"} or {"type":"error","message":"..."}
 */
export const chatStream = (params, onChunk, onComplete, onError, abortController, onToolCall) => {
    const tokenStore = useUserTokenStore()
    const token = tokenStore.token || ''

    fetch('/api/user/agent/chat', {
        method: 'POST',
        headers: {
            'Content-Type': 'application/json',
            'Authorization': token ? `Bearer ${token}` : ''
        },
        body: JSON.stringify(params),
        signal: abortController ? abortController.signal : undefined
    })
    .then(response => {
        if (!response.ok) {
            throw new Error(`HTTP error! status: ${response.status}`)
        }
        const reader = response.body.getReader()
        const decoder = new TextDecoder('utf-8')
        let buffer = ''

        const readChunk = () => {
            reader.read().then(({ done, value }) => {
                if (done) {
                    onComplete && onComplete()
                    return
                }
                buffer += decoder.decode(value, { stream: true })
                let boundary = buffer.indexOf('\n\n')
                while (boundary !== -1) {
                    const message = buffer.substring(0, boundary)
                    buffer = buffer.substring(boundary + 2)
                    const trimmed = message.trim()
                    if (trimmed.startsWith('data:')) {
                        let chunk = trimmed.substring(5).replace(/^ /, '')
                        if (chunk && chunk.startsWith('{')) {
                            try {
                                const event = JSON.parse(chunk)
                                if (event.type === 'tool_call' && onToolCall) {
                                    reader.cancel().catch(() => {})
                                    onToolCall(event)
                                    return
                                }
                                if (event.type === 'done') {
                                    reader.cancel().catch(() => {})
                                    onComplete && onComplete()
                                    return
                                }
                                onChunk && onChunk(event)
                            } catch (_) { /* skip */ }
                        }
                    }
                    boundary = buffer.indexOf('\n\n')
                }
                readChunk()
            }).catch(error => {
                if (error.name === 'AbortError') {
                    onComplete && onComplete()
                } else {
                    onError && onError(error)
                }
            })
        }
        readChunk()
    })
    .catch(error => {
        if (error.name === 'AbortError') {
            onComplete && onComplete()
        } else {
            onError && onError(error)
        }
    })
}

/** Fetch list of available agent skills */
export const fetchSkills = () => {
    return request.get('/user/agent/skills')
}
