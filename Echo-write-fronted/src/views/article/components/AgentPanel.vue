<script setup>
import { ref, watch, nextTick, onMounted } from 'vue'
import { useAgentStore } from '/src/stores/agent'
import { marked } from 'marked'
import { ChatDotRound, Close } from '@element-plus/icons-vue'

const props = defineProps({
    article: { type: Object, required: true }
})

const store = useAgentStore()
const inputMessage = ref('')
const messageListRef = ref(null)

onMounted(() => {
    store.loadSkills()
})

watch(() => props.article?.id, (newId, oldId) => {
    if (newId && newId !== oldId) {
        store.clearChat()
    }
})

const scrollToBottom = () => {
    nextTick(() => {
        const el = messageListRef.value
        if (el) {
            const dom = el.$el || el
            dom.scrollTop = dom.scrollHeight
        }
    })
}

watch(() => store.messages.length, scrollToBottom)
watch(() => store.streamingContent, scrollToBottom)

const handleSend = () => {
    if (!inputMessage.value.trim() || store.loading) return
    store.sendMessage(props.article, inputMessage.value)
    inputMessage.value = ''
}

const handleKeydown = (e) => {
    if (e.key === 'Enter' && !e.shiftKey) {
        e.preventDefault()
        handleSend()
    }
}

const renderMarkdown = (content) => {
    if (!content) return ''
    return marked.parse(content)
}
</script>

<template>
    <!-- Floating toggle button -->
    <div v-if="!store.panelOpen" class="agent-fab" @click="store.togglePanel()" title="AI 写作助手">
        <el-icon :size="22"><ChatDotRound /></el-icon>
    </div>

    <!-- Chat panel -->
    <div v-if="store.panelOpen" class="agent-panel">
        <div class="agent-panel__header">
            <span class="agent-panel__title">AI 写作助手</span>
            <div class="agent-panel__header-right">
                <el-select
                    v-model="store.activeSkill"
                    placeholder="选择技能"
                    clearable
                    size="small"
                    style="width: 140px"
                    @change="store.setSkill"
                >
                    <el-option
                        v-for="s in store.skills"
                        :key="s.name"
                        :label="s.label"
                        :value="s.name"
                    />
                </el-select>
                <el-button :icon="Close" text circle size="small" @click="store.togglePanel()" />
            </div>
        </div>

        <div class="agent-panel__messages" ref="messageListRef">
            <div v-if="store.messages.length === 0" class="agent-panel__empty">
                开始和 AI 助手讨论这篇文章吧
            </div>
            <div
                v-for="(msg, i) in store.messages"
                :key="i"
                :class="['agent-message', msg.role === 'user' ? 'agent-message--user' : 'agent-message--assistant']"
            >
                <div class="agent-message__bubble" v-html="renderMarkdown(msg.content) || '&nbsp;'"></div>
            </div>
        </div>

        <div class="agent-panel__input">
            <el-input
                v-model="inputMessage"
                type="textarea"
                :rows="2"
                placeholder="输入消息，Enter 发送，Shift+Enter 换行"
                :disabled="store.loading"
                @keydown="handleKeydown"
                resize="none"
            />
            <el-button
                v-if="!store.loading"
                type="primary"
                :disabled="!inputMessage.trim()"
                @click="handleSend"
                style="margin-top: 8px; width: 100%"
            >
                发送
            </el-button>
            <el-button
                v-else
                type="danger"
                @click="store.stopGeneration()"
                style="margin-top: 8px; width: 100%"
            >
                停止生成
            </el-button>
        </div>
    </div>
</template>

<style lang="scss" scoped>
.agent-fab {
    position: fixed;
    bottom: 24px;
    right: 24px;
    width: 48px;
    height: 48px;
    border-radius: 50%;
    background: #409eff;
    color: #fff;
    display: flex;
    align-items: center;
    justify-content: center;
    cursor: pointer;
    box-shadow: 0 4px 12px rgba(64, 158, 255, 0.4);
    z-index: 1000;
    transition: transform 0.2s, box-shadow 0.2s;

    &:hover {
        transform: scale(1.08);
        box-shadow: 0 6px 16px rgba(64, 158, 255, 0.55);
    }
}

.agent-panel {
    position: fixed;
    bottom: 84px;
    right: 24px;
    width: 420px;
    height: 560px;
    background: #fff;
    border-radius: 12px;
    box-shadow: 0 8px 32px rgba(0, 0, 0, 0.12);
    z-index: 999;
    display: flex;
    flex-direction: column;
    overflow: hidden;

    &__header {
        display: flex;
        align-items: center;
        justify-content: space-between;
        padding: 12px 16px;
        border-bottom: 1px solid #eee;
        flex-shrink: 0;
    }

    &__header-right {
        display: flex;
        align-items: center;
        gap: 8px;
    }

    &__title {
        font-size: 15px;
        font-weight: 600;
        color: #303133;
    }

    &__messages {
        flex: 1;
        overflow-y: auto;
        padding: 12px 16px;
    }

    &__empty {
        text-align: center;
        color: #999;
        font-size: 14px;
        margin-top: 60px;
    }

    &__input {
        padding: 8px 16px 12px;
        border-top: 1px solid #eee;
        flex-shrink: 0;
    }
}

.agent-message {
    display: flex;
    margin-bottom: 14px;

    &--user {
        justify-content: flex-end;

        .agent-message__bubble {
            background: #ecf5ff;
            color: #303133;
            border-radius: 12px 12px 4px 12px;
        }
    }

    &--assistant {
        justify-content: flex-start;

        .agent-message__bubble {
            background: #f5f7fa;
            color: #303133;
            border-radius: 12px 12px 12px 4px;
        }
    }

    &__bubble {
        max-width: 85%;
        padding: 10px 14px;
        font-size: 14px;
        line-height: 1.6;
        word-break: break-word;

        :deep(p) {
            margin: 0 0 6px;

            &:last-child {
                margin-bottom: 0;
            }
        }

        :deep(code) {
            background: rgba(0, 0, 0, 0.06);
            padding: 2px 5px;
            border-radius: 3px;
            font-size: 13px;
        }

        :deep(pre) {
            background: #282c34;
            border-radius: 6px;
            padding: 10px 14px;
            overflow-x: auto;
            margin: 8px 0;

            code {
                background: none;
                padding: 0;
                color: #abb2bf;
                font-size: 13px;
            }
        }

        :deep(ul), :deep(ol) {
            padding-left: 18px;
            margin: 4px 0;
        }

        :deep(blockquote) {
            margin: 8px 0;
            padding: 4px 12px;
            border-left: 3px solid #409eff;
            background: rgba(64, 158, 255, 0.05);
            color: #666;
        }
    }
}
</style>
