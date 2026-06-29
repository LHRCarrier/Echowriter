<template>
  <el-card class="result-column-card">
    <template #header>
      <div class="card-header">
        <span>{{ title }}</span>
        <span class="header-tags">
          <el-tag v-if="info?.modelUsed" type="info" size="small">{{ info.modelUsed }}</el-tag>
        </span>
      </div>
    </template>
    <div class="result-content">
      <div class="article-content markdown-body" v-html="renderedHtml"></div>
      <span v-if="writing" class="typing-indicator">
        <span class="dot"></span>
        <span class="dot"></span>
        <span class="dot"></span>
      </span>
      <div class="result-footer">
        <div class="result-info">
          <el-text type="info" size="small">字数: {{ wordCount }} 字</el-text>
          <el-text v-if="info?.generatedAt" type="info" size="small">{{ formatDate(info.generatedAt) }}</el-text>
        </div>
        <div class="footer-actions">
          <el-button type="primary" size="small" :disabled="!content" @click="$emit('copy')">复制内容</el-button>
          <el-button size="small" :disabled="!content" @click="readingVisible = true">阅读模式</el-button>
        </div>
      </div>
    </div>

    <!-- 阅读模式对话框 -->
    <el-dialog
      v-model="readingVisible"
      :title="title"
      fullscreen
      :show-close="true"
      class="reading-dialog"
    >
      <div class="reading-container">
        <div class="reading-content markdown-body" v-html="readingHtml"></div>
      </div>
      <template #footer>
        <div class="reading-footer">
          <el-text type="info" size="small">字数: {{ wordCount }} 字</el-text>
          <el-button type="primary" @click="$emit('copy')">复制内容</el-button>
          <el-button @click="readingVisible = false">关闭阅读</el-button>
        </div>
      </template>
    </el-dialog>
  </el-card>
</template>

<script setup>
import { computed, ref } from 'vue'
import { marked } from 'marked'

// 配置 marked
marked.setOptions({
  breaks: true,
  gfm: true
})

const props = defineProps({
  title: { type: String, default: '' },
  tagType: { type: String, default: '' },
  knowledge: { type: Boolean, default: false },
  content: { type: String, default: '' },
  info: { type: Object, default: null },
  writing: { type: Boolean, default: false },
  wordCount: { type: Number, default: 0 }
})

defineEmits(['copy'])

const readingVisible = ref(false)

// ── 智能段落格式化 ──
// 仅做必要修复：标题粘连、标题缺 #、极短碎片合并。不做公式化的句数切割。
function formatParagraphs(text) {
  if (!text) return ''

  // Step 0: 修复标题粘连 —— "水仙十字终焉录：幻梦的熔毁五百年的等待..." → 标题 + 正文分离
  text = text.replace(
    /^(.{5,20}?[：:——]?.{0,10}?)(五百年的|这是一|那是|关于|曾经|在[^\s]{2,}|从[^\s]{2,}|当[^\s]{2,}|如果|假如|也许|或许|大概|每个|所有|任何|我们|他们|[^\s]{2,5}国[^\s]{0,3}|[^\s]{2,5}人[^\s]{0,3})/,
    (match, titlePart, bodyStart) => {
      if (titlePart.endsWith('。') || titlePart.endsWith('！') || titlePart.endsWith('？')) return match
      return titlePart.trim() + '\n\n' + bodyStart
    }
  )

  // Step 1: 修复 ## 和中文字符粘连 —— "终焉## 曾有..." → "终焉\n\n## 曾有..."
  text = text.replace(/([^\n#])##/g, '$1\n\n##')

  // Step 2: 首行缺 # 标记则补齐
  const firstLineEnd = text.indexOf('\n')
  const firstLine = firstLineEnd === -1 ? text.trim() : text.slice(0, firstLineEnd).trim()
  const firstLineClean = firstLine.replace(/^#+\s*/, '')

  const looksLikeTitle = firstLineClean.length < 30
    && !/[。！？，…、]$/.test(firstLineClean)
    && firstLineClean.length > 2
    && !/^#{1,3}\s/.test(firstLine)

  if (looksLikeTitle) {
    const prefix = '# '
    if (firstLineEnd === -1) {
      text = prefix + text
    } else {
      text = prefix + firstLineClean + '\n\n' + text.slice(firstLineEnd + 1).trim()
    }
  }

  // Step 3: 合并过短的碎片段落（<30字的段落大概率是意外断行，融入前段）
  const paragraphs = text.split(/\n\n+/)
  if (paragraphs.length > 1) {
    const merged = []
    for (let i = 0; i < paragraphs.length; i++) {
      const p = paragraphs[i].trim()
      if (!p) continue
      if (/^#{1,3}\s/.test(p)) {
        merged.push(p)
        continue
      }
      // 当前段过短（<30字）且前一段非标题：并入前段
      const prev = merged.length > 0 ? merged[merged.length - 1] : ''
      if (p.length < 30 && prev && !/^#{1,3}\s/.test(prev)) {
        merged[merged.length - 1] = prev + '\n' + p
      } else {
        merged.push(p)
      }
    }
    return merged.join('\n\n')
  }

  return text
}

const formattedContent = computed(() => formatParagraphs(props.content))

const renderedHtml = computed(() => {
  if (!formattedContent.value) return ''
  return marked.parse(formattedContent.value)
})

const readingHtml = computed(() => {
  // 阅读模式下渲染同样内容，但会使用更大的阅读容器
  return renderedHtml.value
})

function formatDate(dateStr) {
  if (!dateStr) return ''
  return new Date(dateStr).toLocaleString('zh-CN')
}
</script>

<style scoped>
.result-column-card {
  height: 100%;
}
.card-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
}
.header-tags {
  display: flex;
  gap: 8px;
  align-items: center;
}
.result-content {
  padding: 10px;
}
.article-content {
  min-height: 200px;
  max-height: 500px;
  overflow-y: auto;
}
.markdown-body {
  line-height: 1.8;
  color: #303133;
  word-break: break-word;
}
.markdown-body :deep(h1) {
  font-size: 22px; font-weight: bold; margin: 20px 0 12px;
  padding-bottom: 8px; border-bottom: 1px solid #eee;
}
.markdown-body :deep(h2) {
  font-size: 18px; font-weight: bold; margin: 18px 0 10px;
}
.markdown-body :deep(h3) {
  font-size: 16px; font-weight: bold; margin: 16px 0 8px;
}
.markdown-body :deep(p) { margin: 8px 0; }
.markdown-body :deep(ul), .markdown-body :deep(ol) { padding-left: 24px; margin: 8px 0; }
.markdown-body :deep(li) { margin: 4px 0; }
.markdown-body :deep(blockquote) {
  border-left: 3px solid #409EFF;
  padding: 4px 12px; margin: 12px 0;
  color: #606266; background: #f5f7fa;
}
.markdown-body :deep(code) {
  background: #f5f7fa; color: #e74c3c;
  padding: 2px 6px; border-radius: 3px;
  font-family: 'Consolas', 'Monaco', monospace; font-size: 13px;
}
.markdown-body :deep(pre) {
  background: #f5f7fa; padding: 12px 16px;
  border-radius: 6px; overflow-x: auto; margin: 12px 0;
}
.markdown-body :deep(pre code) {
  background: none; color: #303133; padding: 0;
}
.markdown-body :deep(table) {
  border-collapse: collapse; width: 100%; margin: 12px 0;
}
.markdown-body :deep(th), .markdown-body :deep(td) {
  border: 1px solid #ddd; padding: 8px 12px; text-align: left;
}
.markdown-body :deep(th) { background: #f5f7fa; font-weight: bold; }
.markdown-body :deep(hr) {
  border: none; border-top: 1px solid #eee; margin: 20px 0;
}
.markdown-body :deep(strong) { font-weight: bold; }
.markdown-body :deep(em) { font-style: italic; }
.result-footer {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-top: 16px;
  padding-top: 16px;
  border-top: 1px solid #eee;
}
.result-info {
  display: flex;
  gap: 16px;
}
.footer-actions {
  display: flex;
  gap: 8px;
}

.typing-indicator {
  display: inline-block;
  padding-left: 8px;
  vertical-align: middle;
}
.typing-indicator .dot {
  display: inline-block;
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background-color: #409EFF;
  margin: 0 1px;
  animation: typing 1.4s infinite ease-in-out;
}
.typing-indicator .dot:nth-child(1) { animation-delay: 0s; }
.typing-indicator .dot:nth-child(2) { animation-delay: 0.2s; }
.typing-indicator .dot:nth-child(3) { animation-delay: 0.4s; }
@keyframes typing {
  0%, 80%, 100% { transform: scale(0.6); opacity: 0.5; }
  40% { transform: scale(1); opacity: 1; }
}

/* 阅读模式样式 */
.reading-container {
  max-width: 800px;
  margin: 0 auto;
  padding: 40px 20px;
}
.reading-content {
  font-size: 16px;
  line-height: 2;
  color: #2c3e50;
}
.reading-content :deep(h1) {
  font-size: 28px;
  font-weight: bold;
  text-align: center;
  margin: 32px 0 24px;
  padding-bottom: 16px;
  border-bottom: 2px solid #409EFF;
}
.reading-content :deep(h2) {
  font-size: 22px;
  font-weight: bold;
  margin: 28px 0 16px;
  padding-left: 8px;
  border-left: 4px solid #409EFF;
}
.reading-content :deep(h3) {
  font-size: 18px;
  font-weight: bold;
  margin: 24px 0 12px;
}
.reading-content :deep(p) {
  margin: 12px 0;
  text-indent: 2em;
}
.reading-content :deep(blockquote) {
  border-left: 3px solid #409EFF;
  padding: 8px 16px;
  margin: 16px 0;
  color: #606266;
  background: #f8f9fa;
  font-style: italic;
}
.reading-content :deep(strong) { font-weight: bold; color: #1a1a1a; }
.reading-content :deep(hr) {
  border: none;
  border-top: 1px solid #e0e0e0;
  margin: 32px 0;
  text-align: center;
}
.reading-content :deep(hr::after) {
  content: '✦';
  position: relative;
  top: -12px;
  background: #fff;
  padding: 0 12px;
  color: #409EFF;
}
.reading-footer {
  display: flex;
  justify-content: flex-end;
  align-items: center;
  gap: 12px;
}
</style>

<style>
/* 非 scoped：阅读弹窗覆层 */
.reading-dialog .el-dialog__body {
  padding: 0;
  background: #fafbfc;
}
.reading-dialog .el-dialog__header {
  border-bottom: 1px solid #eee;
  padding: 16px 24px;
}
</style>
