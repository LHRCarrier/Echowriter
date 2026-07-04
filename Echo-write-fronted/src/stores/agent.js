import { defineStore } from 'pinia'
import { ref, computed } from 'vue'
import { chatStream, fetchSkills } from '/src/api/agent'

export const useAgentStore = defineStore('agent', () => {
    const messages = ref([])
    const history = ref([])
    const loading = ref(false)
    const activeSkill = ref(null)
    const skills = ref([])
    const panelOpen = ref(false)
    const abortController = ref(null)
    const streamingContent = ref('')

    // Set by the component that owns the editor
    let toolExecutor = null

    const isStreaming = computed(() => loading.value)

    const loadSkills = async () => {
        try {
            const result = await fetchSkills()
            skills.value = result.data?.skills || []
        } catch (e) {
            console.error('[Agent] Failed to load skills:', e)
        }
    }

    const setToolExecutor = (fn) => {
        toolExecutor = fn
    }

    const sendMessage = async (article, message) => {
        // Allow tool continuations to bypass the loading guard — they are
        // triggered by handleToolCalls while the first stream is still active.
        const isContinuation = history.value.length > 0
            && history.value[history.value.length - 1].role === 'tool'

        if (loading.value && !isContinuation) return
        if (!message.trim() && !isContinuation) return

        if (message.trim()) {
            messages.value.push({ role: 'user', content: message })
            history.value.push({ role: 'user', content: message })
        }
        loading.value = true
        streamingContent.value = ''

        abortController.value = new AbortController()

        const params = {
            article: {
                title: article?.title || '',
                content: article?.content || ''
            },
            message,
            history: isContinuation ? [...history.value] : history.value.slice(0, -1),
            skillName: activeSkill.value
        }

        // Use reactive index instead of raw object reference.
        // Direct mutation of a raw object bypasses Vue's Proxy — template won't re-render.
        const msgIndex = messages.value.length
        messages.value.push({ role: 'assistant', content: '' })

        chatStream(
            params,
            (event) => {
                if (event.type === 'text') {
                    streamingContent.value += event.content
                    messages.value[msgIndex].content = streamingContent.value
                }
            },
            () => {
                const finalContent = messages.value[msgIndex].content
                if (finalContent) {
                    history.value.push({ role: 'assistant', content: finalContent })
                } else {
                    messages.value.splice(msgIndex, 1)
                }
                streamingContent.value = ''
                loading.value = false
                abortController.value = null
            },
            (error) => {
                console.error('[Agent] Chat error:', error)
                messages.value[msgIndex].content = streamingContent.value || '_(请求失败，请重试)_'
                streamingContent.value = ''
                loading.value = false
                abortController.value = null
            },
            abortController.value,
            (toolCallEvent) => {
                // Tool call received — execute tools and auto-continue
                handleToolCalls(article, toolCallEvent)
            }
        )
    }

    const handleToolCalls = (article, toolCallEvent) => {
        const tools = toolCallEvent.tools || []
        if (tools.length === 0) return

        // Remove the empty assistant message placeholder
        messages.value.pop()

        // Execute each tool on the article
        const toolResults = []
        for (const tc of tools) {
            const result = toolExecutor
                ? toolExecutor(tc.name, tc.arguments, article)
                : { success: false, error: 'no tool executor registered' }
            toolResults.push({
                call_id: tc.call_id,
                name: tc.name,
                result,
            })
        }

        // Build OpenAI-format assistant tool_call message
        const assistantToolMsg = {
            role: 'assistant',
            content: null,
            tool_calls: tools.map(tc => ({
                id: tc.call_id,
                type: 'function',
                function: {
                    name: tc.name,
                    arguments: JSON.stringify(tc.arguments),
                },
            })),
        }
        history.value.push(assistantToolMsg)
        messages.value.push({ role: 'assistant', content: '_[调用工具...]_', tool: true })

        // Build tool result messages
        for (const tr of toolResults) {
            const resultText = tr.result.success !== false
                ? (tr.result.message || 'ok')
                : `Error: ${tr.result.error || 'unknown'}`
            history.value.push({
                role: 'tool',
                tool_call_id: tr.call_id,
                content: resultText,
            })
            messages.value.push({
                role: 'tool',
                content: `${tr.name}: ${resultText}`,
                tool: true,
            })
        }

        // Auto-continue — same endpoint, empty message, server detects phase from history
        sendMessage(article, '')
    }

    const stopGeneration = () => {
        if (abortController.value) {
            abortController.value.abort()
            abortController.value = null
        }
        const lastMsg = messages.value[messages.value.length - 1]
        if (lastMsg && lastMsg.role === 'assistant' && lastMsg.content) {
            history.value.push({ role: 'assistant', content: lastMsg.content })
        }
        streamingContent.value = ''
        loading.value = false
    }

    const setSkill = (skillName) => {
        activeSkill.value = skillName
    }

    const clearChat = () => {
        messages.value = []
        history.value = []
        streamingContent.value = ''
        loading.value = false
        if (abortController.value) {
            abortController.value.abort()
            abortController.value = null
        }
    }

    const togglePanel = () => {
        panelOpen.value = !panelOpen.value
    }

    return {
        messages, history, loading, activeSkill, skills, panelOpen,
        streamingContent, isStreaming,
        loadSkills, sendMessage, stopGeneration, setSkill, clearChat, togglePanel,
        setToolExecutor,
    }
})
