<script setup>
import { ref, watch, nextTick, onMounted } from 'vue'
import { useAgentStore } from '/src/stores/agent'
import { marked } from 'marked'
import { ChatDotRound, Close } from '@element-plus/icons-vue'
import { ElMessage } from 'element-plus'

const props = defineProps({
    article: { type: Object, required: true }
})

const emit = defineEmits(['article-updated'])

const store = useAgentStore()
const inputMessage = ref('')
const messageListRef = ref(null)

onMounted(() => {
    store.loadSkills()
    store.setToolExecutor(executeTool)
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

// ---- Tool execution ----

const executeTool = (name, args, article) => {
    switch (name) {
        case 'update_title':
            return execUpdateTitle(args.new_title, article)
        case 'replace_section':
            return execReplaceSection(args.section_heading, args.new_content, article, args.paragraph_index)
        case 'append_content':
            return execAppendContent(args.content, article)
        default:
            return { success: false, error: `Unknown tool: ${name}` }
    }
}

const execUpdateTitle = (newTitle, article) => {
    if (!newTitle) return { success: false, error: '标题不能为空' }
    article.title = newTitle
    emit('article-updated', article)
    ElMessage.success('标题已更新')
    return { success: true, message: `标题已更新为: ${newTitle}` }
}

const execReplaceSection = (sectionHeading, newContent, article, paragraphIndex) => {
    if (!newContent) return { success: false, error: '新内容不能为空' }
    if (!sectionHeading && paragraphIndex == null) return { success: false, error: '需要章节标题或段落序号来定位' }

    const rawContent = article.content || ''

    if (sectionHeading) {
        // --- Mode 1: find by Markdown heading (strip HTML first) ---
        const cleanContent = stripHtml(rawContent)
        const escaped = sectionHeading.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
        const headingRegex = new RegExp(
            `(#{1,6}\\s+${escaped}\\s*\\n)([\\s\\S]*?)(?=\\n#{1,6}\\s+|$)`,
            'i'
        )
        const match = cleanContent.match(headingRegex)
        if (!match) {
            return { success: false, error: `未找到标题为 "${sectionHeading}" 的章节。提示：如果文章没有 Markdown 标题（##），请使用 paragraph_index 参数。` }
        }
        const before = cleanContent.substring(0, match.index)
        const after = cleanContent.substring(match.index + match[0].length)
        // Strip the heading from newContent if the LLM included it (avoids duplicate headings)
        let body = newContent
        const headingMatch = body.match(new RegExp(`^#{1,6}\\s+${escaped}\\s*\\n?`, 'i'))
        if (headingMatch) {
            body = body.substring(headingMatch[0].length)
        }
        article.content = before + match[1] + body + '\n\n' + after
        emit('article-updated', article)
        ElMessage.success(`章节"${sectionHeading}"已更新`)
        return { success: true, message: `章节"${sectionHeading}"内容已替换` }
    }

    // --- Mode 2: replace by paragraph index ---
    // Split by <p> tag boundaries to preserve HTML structure
    const pTagRegex = /<p\b[^>]*>[\s\S]*?<\/p>/gi
    const pBlocks = rawContent.match(pTagRegex)
    if (!pBlocks || pBlocks.length === 0) {
        // Fallback: plain text splitting
        const clean = stripHtml(rawContent)
        const paras = clean.split(/\n+/).filter(p => p.trim())
        const idx = paragraphIndex - 1
        if (idx < 0 || idx >= paras.length) {
            return { success: false, error: `段落序号 ${paragraphIndex} 超出范围（文章共 ${paras.length} 段）` }
        }
        paras[idx] = newContent
        article.content = paras.map(p => `<p>${p}</p>`).join('\n')
        emit('article-updated', article)
        ElMessage.success(`第${paragraphIndex}段已更新`)
        return { success: true, message: `第${paragraphIndex}段内容已替换` }
    }
    const idx = paragraphIndex - 1
    if (idx < 0 || idx >= pBlocks.length) {
        return { success: false, error: `段落序号 ${paragraphIndex} 超出范围（文章共 ${pBlocks.length} 段）` }
    }
    // Replace the target <p> block, preserve all other HTML
    pBlocks[idx] = `<p>${newContent}</p>`
    const nonPTagParts = rawContent.split(pTagRegex)
    // Interleave non-p-tag content with p blocks
    // nonPTagParts has length = pBlocks.length + 1
    let result = ''
    for (let i = 0; i < pBlocks.length; i++) {
        result += (nonPTagParts[i] || '') + pBlocks[i]
    }
    result += nonPTagParts[nonPTagParts.length - 1] || ''
    article.content = result
    emit('article-updated', article)
    ElMessage.success(`第${paragraphIndex}段已更新`)
    return { success: true, message: `第${paragraphIndex}段内容已替换` }
}

const stripHtml = (text) => {
    return (text || '')
        .replace(/<\/?(p|div|h[1-6]|li|tr|br|section|article)[^>]*>/gi, '\n')
        .replace(/<[^>]*>/g, '')
        .replace(/\n{3,}/g, '\n\n')
        .replace(/&lt;/g, '<').replace(/&gt;/g, '>').replace(/&amp;/g, '&')
        .replace(/&quot;/g, '"').replace(/&#39;/g, "'").replace(/&nbsp;/g, ' ')
        .trim()
}

const execAppendContent = (content, article) => {
    if (!content) return { success: false, error: '追加内容不能为空' }
    article.content = (article.content || '') + '\n\n' + content
    emit('article-updated', article)
    ElMessage.success('内容已追加到文章末尾')
    return { success: true, message: '内容已追加' }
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
                :class="[
                    'agent-message',
                    msg.tool ? 'agent-message--tool' : '',
                    msg.role === 'user' ? 'agent-message--user' : msg.tool ? '' : 'agent-message--assistant'
                ]"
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

    &--tool {
        justify-content: center;

        .agent-message__bubble {
            background: #fdf6ec;
            color: #b88230;
            border-radius: 8px;
            font-size: 12px;
            padding: 6px 12px;
            max-width: 90%;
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
