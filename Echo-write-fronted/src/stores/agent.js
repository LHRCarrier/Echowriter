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

    const isStreaming = computed(() => loading.value)

    const loadSkills = async () => {
        try {
            const result = await fetchSkills()
            skills.value = result.data?.skills || []
        } catch (e) {
            console.error('[Agent] Failed to load skills:', e)
        }
    }

    const sendMessage = async (article, message) => {
        if (loading.value) return
        if (!message.trim()) return

        messages.value.push({ role: 'user', content: message })
        history.value.push({ role: 'user', content: message })
        loading.value = true
        streamingContent.value = ''

        abortController.value = new AbortController()

        const params = {
            article: {
                title: article?.title || '',
                content: article?.content || ''
            },
            message,
            history: history.value.slice(0, -1),
            skillName: activeSkill.value
        }

        const assistantMsg = { role: 'assistant', content: '' }
        messages.value.push(assistantMsg)

        chatStream(
            params,
            (event) => {
                if (event.type === 'text') {
                    streamingContent.value += event.content
                    assistantMsg.content = streamingContent.value
                }
            },
            () => {
                if (assistantMsg.content) {
                    history.value.push({ role: 'assistant', content: assistantMsg.content })
                } else {
                    messages.value.pop()
                }
                streamingContent.value = ''
                loading.value = false
                abortController.value = null
            },
            (error) => {
                console.error('[Agent] Chat error:', error)
                assistantMsg.content = streamingContent.value || '_(请求失败，请重试)_'
                streamingContent.value = ''
                loading.value = false
                abortController.value = null
            },
            abortController.value
        )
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
        loadSkills, sendMessage, stopGeneration, setSkill, clearChat, togglePanel
    }
})
