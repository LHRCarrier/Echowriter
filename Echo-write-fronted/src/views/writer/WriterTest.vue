<template>
  <div class="writer-test-container">
    <!-- 状态栏 -->
    <el-card class="section-card">
      <template #header>
        <div class="card-header">
          <span>AI撰稿测试</span>
          <el-tag :type="serviceStatus === 'running' ? 'success' : 'danger'" size="small">
            {{ serviceStatus === 'running' ? '服务正常' : '服务不可用' }}
          </el-tag>
        </div>
      </template>
      <el-button size="small" @click="checkStatus" :loading="statusLoading">检查服务状态</el-button>
    </el-card>

    <!-- 参数表单 -->
    <el-card class="section-card">
      <template #header><span>撰稿参数</span></template>
      <el-form :model="form" label-position="top">
        <el-form-item label="用户要求">
          <el-input v-model="form.requirement" type="textarea" :rows="3"
            placeholder="描述你想要的写作内容、方向或要求，例如：写一篇关于AI在医疗领域应用的文章，要突出实际案例和数据" />
        </el-form-item>

        <el-row :gutter="16" class="toggle-row">
          <el-col :span="12">
            <el-form-item label="启用知识库">
              <el-switch v-model="form.useKnowledge" :disabled="isWriting" />
              <span class="toggle-hint">检索高质量范文作为风格参考</span>
            </el-form-item>
          </el-col>
          <el-col :span="12">
            <el-form-item label="A/B对比模式">
              <el-switch v-model="form.abMode" :disabled="isWriting" />
              <span class="toggle-hint">同时生成有/无知识库两篇文章对比</span>
            </el-form-item>
          </el-col>
        </el-row>

        <el-collapse v-model="advancedOpen">
          <el-collapse-item name="advanced">
            <template #title>高级参数<span class="collapse-hint">（可选，不设置则使用默认值）</span></template>
            <el-row :gutter="16">
              <el-col :span="12">
                <el-form-item :label="'文章长度：' + (form.length === 0 ? '不限制（最长5000字）' : form.length + ' 字')">
                  <el-slider v-model="form.length" :min="0" :max="5000" :step="100" :disabled="isWriting" />
                </el-form-item>
              </el-col>
              <el-col :span="12">
                <el-form-item label="文章风格">
                  <el-select v-model="form.style" :disabled="isWriting">
                    <el-option label="中性客观" value="neutral" />
                    <el-option label="正式严谨" value="formal" />
                    <el-option label="轻松活泼" value="casual" />
                    <el-option label="文学诗意" value="literary" />
                    <el-option label="新闻纪实" value="journalistic" />
                    <el-option label="犀利锐评" value="sharp" />
                    <el-option label="专业技术" value="technical" />
                  </el-select>
                </el-form-item>
              </el-col>
            </el-row>
            <el-row :gutter="16">
              <el-col :span="12">
                <el-form-item label="目标受众">
                  <el-select v-model="form.audience" :disabled="isWriting">
                    <el-option label="普通大众" value="general" />
                    <el-option label="专业人士" value="professional" />
                    <el-option label="学生群体" value="student" />
                  </el-select>
                </el-form-item>
              </el-col>
              <el-col :span="12">
                <el-form-item label="生成摘要">
                  <el-switch v-model="form.generateSummary" :disabled="isWriting" />
                </el-form-item>
              </el-col>
            </el-row>
          </el-collapse-item>
        </el-collapse>

        <el-form-item class="action-row">
          <el-button type="primary" size="large" @click="handleWrite" :loading="isWriting" :disabled="!form.requirement.trim()">
            {{ writingLabel }}
          </el-button>
          <el-button size="large" @click="resetAll" :disabled="isWriting">重置</el-button>
          <el-button v-if="isWriting" type="warning" size="large" @click="stopWriting">停止生成</el-button>
        </el-form-item>
      </el-form>
    </el-card>

    <!-- 知识库匹配预览 -->
    <el-card v-if="knowledgeMatches && (showResult || knowledgeMatches.matched > 0)" class="section-card">
      <template #header>
        <div class="card-header">
          <span>知识库匹配预览</span>
          <span class="card-header-right">
            <el-tag v-if="knowledgeMatches.confidence === 'low'" type="warning" size="small">低质量匹配</el-tag>
            <el-tag :type="knowledgeMatches.matched > 0 ? 'success' : 'info'" size="small" style="margin-left:8px">
              {{ knowledgeMatches.matched > 0 ? `匹配 ${knowledgeMatches.matched} 篇` : '无匹配' }}
            </el-tag>
          </span>
        </div>
      </template>
      <el-alert v-if="knowledgeMatches.confidence === 'low'" title="匹配质量较低" type="warning" :closable="false" show-icon style="margin-bottom:12px">
        知识库中缺乏与当前主题相关的文章。建议导入更多样化的参考文章以提升匹配质量。
      </el-alert>
      <div v-if="knowledgeMatches.error" class="match-error"><el-text type="danger">匹配失败: {{ knowledgeMatches.error }}</el-text></div>
      <div v-else-if="knowledgeMatches.matched === 0" class="match-empty"><el-text type="info">未找到匹配的高质量参考文章，将使用默认写作风格</el-text></div>
      <table v-else class="kb-table">
        <thead>
          <tr>
            <th class="kb-th-topic">匹配度</th>
            <th class="kb-th-match">匹配文章</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="(a, i) in knowledgeMatches.general" :key="'g-'+i">
            <td class="kb-td-hit">
              <el-tag :type="a.similarity >= 0.3 ? 'success' : a.similarity >= 0.15 ? 'warning' : 'info'" size="small" effect="dark">{{ (a.similarity * 100).toFixed(0) }}%</el-tag>
            </td>
            <td class="kb-td-match">
              <div class="kb-preview-row">
                <span class="kb-title">{{ a.title }}</span>
                <span class="kb-meta">
                  <el-tag v-if="a.source" size="small" :type="a.source === 'vector' ? '' : 'info'" effect="plain" class="kb-source">{{ a.source === 'vector' ? '向量' : '关键词' }}</el-tag>
                  <el-text v-if="a.author" type="info" size="small">— {{ a.author }}</el-text>
                </span>
              </div>
              <div v-if="a.excerpt" class="kb-excerpt"><el-text type="info" size="small">{{ a.excerpt }}</el-text></div>
            </td>
          </tr>
          <tr v-for="(a, i) in knowledgeMatches.domain" :key="'d-'+i">
            <td class="kb-td-hit">
              <el-tag :type="a.similarity >= 0.3 ? 'success' : a.similarity >= 0.15 ? 'warning' : 'info'" size="small" effect="dark">{{ (a.similarity * 100).toFixed(0) }}%</el-tag>
            </td>
            <td class="kb-td-match">
              <div class="kb-preview-row">
                <span class="kb-title">{{ a.title }}</span>
                <span class="kb-meta">
                  <el-tag v-if="a.source" size="small" :type="a.source === 'vector' ? '' : 'info'" effect="plain" class="kb-source">{{ a.source === 'vector' ? '向量' : '关键词' }}</el-tag>
                  <el-tag v-if="a.kb_label" size="small" type="danger" effect="light">{{ a.kb_label }}</el-tag>
                  <el-tag v-if="a.entity_type" size="small" effect="light" :type="a.entity_type === '人物' ? '' : a.entity_type === '地点' ? 'success' : a.entity_type === '事件' ? 'warning' : 'info'">{{ a.entity_type }}</el-tag>
                  <el-tag v-if="a.entity_name" size="small" effect="light" type="warning">{{ a.entity_name }}</el-tag>
                </span>
              </div>
              <div v-if="a.excerpt" class="kb-excerpt"><el-text type="info" size="small">{{ a.excerpt }}</el-text></div>
            </td>
          </tr>
        </tbody>
      </table>
    </el-card>

    <!-- 知识库命中测试 -->
    <el-card class="section-card">
      <template #header>
        <div class="card-header">
          <span>知识库命中测试</span>
          <span class="card-header-right">
            <el-tag v-if="kbIndexStatus" :type="kbIndexStatus.vector_store_available ? 'success' : 'warning'" size="small">
              {{ kbIndexStatus.vector_store_available ? `向量: 通用${kbIndexStatus.collections?.knowledge_articles || 0}篇, 领域库:${(kbIndexStatus.domain_kbs || []).join(',') || '无'}` : '关键词回退' }}
            </el-tag>
            <el-tag v-if="kbResult" :type="kbResult.hitRate >= 50 ? 'success' : kbResult.hitRate > 0 ? 'warning' : 'info'" size="small" style="margin-left:8px">
              命中率 {{ kbResult.hitRate }}%
            </el-tag>
          </span>
        </div>
      </template>

      <div class="kb-input-area">
        <el-input v-model="kbTopics" type="textarea" :rows="3"
          placeholder="输入测试话题，每行一个。例如：&#10;如何看待女性独立问题&#10;AI大模型最新进展&#10;当代家庭教育困境" />
        <div class="kb-input-actions">
          <div class="kb-presets">
            <span class="kb-preset-label">快速填充：</span>
            <el-button size="small" @click="kbFillPreset('social')">社会类</el-button>
            <el-button size="small" @click="kbFillPreset('tech')">科技类</el-button>
            <el-button size="small" @click="kbFillPreset('culture')">文化类</el-button>
            <el-button size="small" @click="kbFillPreset('genshin')">原神</el-button>
            <el-button size="small" @click="kbFillPreset('marquez')">百年孤独</el-button>
            <el-button size="small" @click="kbFillPreset('mixed')">混合</el-button>
            <el-button size="small" @click="kbTopics = ''">清空</el-button>
          </div>
          <div class="kb-actions">
            <el-button size="small" @click="kbCheckStatus" :loading="kbIndexLoading">索引状态</el-button>
            <el-button size="small" type="warning" @click="kbRebuild" :loading="kbRebuilding">重建索引</el-button>
            <el-button type="primary" size="small" @click="kbRunTest" :loading="kbTesting" :disabled="!kbTopics.trim()">开始测试</el-button>
          </div>
        </div>
      </div>

      <!-- 统计区 -->
      <div v-if="kbResult" class="kb-stats">
        <div class="kb-stat"><span class="kb-stat-label">测试话题数</span><span class="kb-stat-value">{{ kbResult.total }}</span></div>
        <div class="kb-stat"><span class="kb-stat-label">命中话题数</span><span class="kb-stat-value">{{ kbResult.hitTopics }}<span class="kb-stat-sub"> / {{ kbResult.total }}</span></span></div>
        <div class="kb-stat"><span class="kb-stat-label">命中率</span><span class="kb-stat-value">{{ kbResult.hitRate }}<span class="kb-stat-sub">%</span></span></div>
        <div class="kb-stat"><span class="kb-stat-label">平均匹配篇数</span><span class="kb-stat-value">{{ kbResult.avgMatches }}</span></div>
        <div class="kb-stat"><span class="kb-stat-label">平均相似度</span><span class="kb-stat-value">{{ kbResult.avgSimilarity }}<span class="kb-stat-sub">%</span></span></div>
      </div>

      <!-- 结果表格 -->
      <table v-if="kbResult" class="kb-table">
        <thead>
          <tr>
            <th class="kb-th-topic">测试话题</th>
            <th class="kb-th-hit">命中</th>
            <th class="kb-th-match">匹配文章</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="d in kbResult.details" :key="d.topic">
            <td class="kb-td-topic" :title="d.topic">{{ d.topic }}</td>
            <td class="kb-td-hit">
              <el-tag :type="d.matched > 0 ? 'success' : 'danger'" size="small" effect="dark">
                {{ d.matched > 0 ? d.matched + '篇' : '未命中' }}
              </el-tag>
            </td>
            <td class="kb-td-match">
              <template v-if="d.allArticles.length === 0">
                <span class="kb-no-match">— 无匹配 —</span>
              </template>
              <div v-else class="kb-article-list">
                <div v-for="a in d.allArticles" :key="a.title + (a.entity_name || '')" class="kb-article-row">
                  <el-tag :type="a.similarity >= 0.3 ? 'success' : a.similarity >= 0.15 ? 'warning' : 'info'" size="small" effect="dark" class="kb-score">{{ (a.similarity * 100).toFixed(0) }}%</el-tag>
                  <span class="kb-title">{{ a.title }}</span>
                  <span class="kb-meta">
                    <el-tag v-if="a.source" size="small" :type="a.source === 'vector' ? '' : 'info'" effect="plain" class="kb-source">{{ a.source === 'vector' ? '向量' : '关键词' }}</el-tag>
                    <el-tag v-if="a._kb" size="small" type="danger" effect="light">{{ a._kb }}</el-tag>
                    <el-tag v-if="a.entity_type" size="small" effect="light" :type="a.entity_type === '人物' ? '' : a.entity_type === '地点' ? 'success' : a.entity_type === '事件' ? 'warning' : 'info'">{{ a.entity_type }}</el-tag>
                    <el-tag v-if="a.entity_name" size="small" effect="light" type="warning">{{ a.entity_name }}</el-tag>
                    <el-tag v-if="a.category && !a.entity_type" size="small" effect="light" type="info">{{ a.category }}</el-tag>
                  </span>
                </div>
              </div>
            </td>
          </tr>
        </tbody>
      </table>
    </el-card>

    <!-- 结果区域 -->
    <div v-if="showResult" class="result-area">
      <el-row v-if="form.abMode" :gutter="16">
        <el-col :span="12">
          <ResultColumn title="知识库增强" tag-type="success" :knowledge="true" :content="displayLeft" :info="resultLeft"
            :writing="writing.left" :word-count="wordCountLeft" @copy="copyContent(displayLeft)" />
        </el-col>
        <el-col :span="12">
          <ResultColumn title="无知识库" tag-type="info" :knowledge="false" :content="displayRight" :info="resultRight"
            :writing="writing.right" :word-count="wordCountRight" @copy="copyContent(displayRight)" />
        </el-col>
      </el-row>

      <div v-if="form.abMode && !isWriting && displayLeft && displayRight" class="evaluate-section">
        <div class="eval-controls">
          <el-button type="warning" :loading="evaluating" @click="runEvaluation" :disabled="evaluating">
            {{ evaluating ? 'AI 评测中...' : 'LLM 量化评测' }}
          </el-button>
          <el-switch v-model="evalBlind" size="small" active-text="盲评" inactive-text="明评" style="margin-left:12px" />
          <el-select v-model="evalRounds" size="small" style="width:80px;margin-left:8px">
            <el-option :value="1" label="1轮" /><el-option :value="2" label="2轮" /><el-option :value="3" label="3轮" />
          </el-select>
        </div>
        <div v-if="evaluation && evaluation._meta" style="margin-top:6px;font-size:12px;color:#909399;">
          盲评: {{ evaluation._meta.blind ? 'on' : 'off' }} | 轮数: {{ evaluation._meta.rounds }}
        </div>
        <div v-if="evaluation && !evaluation.error" class="eval-result">
          <div class="eval-verdict"><el-text type="warning" size="large" tag="b">{{ evaluation.verdict }}</el-text></div>
          <el-row :gutter="12">
            <el-col :span="12" v-for="(side, key) in { a: '知识库增强', b: '无知识库' }" :key="key">
              <el-card shadow="hover" class="eval-card">
                <template #header>
                  <el-tag :type="key === 'a' ? 'success' : 'info'" size="small">{{ side }}</el-tag>
                  <span style="float:right;font-size:13px;color:#909399;">均分 {{ avgScore(evaluation[key]) }}</span>
                </template>
                <div v-for="(dim, dk) in evaluation[key]" :key="dk" class="eval-dim">
                  <div class="eval-dim-header">
                    <span class="eval-dim-label">{{ dimLabels[dk] || dk }}</span>
                    <span class="eval-dim-score" :style="{ color: scoreColor(dim.score) }">{{ dim.score }}/10</span>
                  </div>
                  <el-text size="small" type="info">{{ dim.comment }}</el-text>
                </div>
              </el-card>
            </el-col>
          </el-row>
        </div>
        <div v-else-if="evaluation && evaluation.error" class="eval-error"><el-text type="danger">评测失败: {{ evaluation.error }}</el-text></div>
      </div>

      <ResultColumn v-if="!form.abMode" :title="form.useKnowledge ? '知识库增强' : '标准生成'"
        :tag-type="form.useKnowledge ? 'success' : ''" :knowledge="form.useKnowledge"
        :content="displayLeft" :info="resultLeft" :writing="writing.left" :word-count="wordCountLeft" @copy="copyContent(displayLeft)" />
    </div>
  </div>
</template>

<script setup>
import { ref, reactive, computed, watch, onMounted, onBeforeUnmount } from 'vue'
import { ElMessage } from 'element-plus'
import { writeArticle, checkWriterStatus, matchKnowledge, evaluateKB } from '/src/api/writer.js'
import { useUserTokenStore } from '/src/stores/token.js'
import ResultColumn from './ResultColumn.vue'

const STORAGE_KEY = 'writer-test-state'
const tokenStore = useUserTokenStore()

// ── 服务状态 ──
const serviceStatus = ref('unknown')
const statusLoading = ref(false)

// ── 表单 ──
const defaultForm = () => ({ requirement: '', length: 0, style: 'neutral', audience: 'general', generateSummary: true, useKnowledge: true, abMode: false })
const form = reactive(defaultForm())
const advancedOpen = ref([])

// ── 写作状态 ──
const writing = reactive({ left: false, right: false })
const abortControllers = reactive({ left: null, right: null })
const isWriting = computed(() => writing.left || writing.right)
const writingLabel = computed(() => {
  if (!isWriting.value) return '开始撰稿'
  if (form.abMode) {
    const parts = []; if (writing.left) parts.push('知识库'); if (writing.right) parts.push('标准')
    return `正在生成...(${parts.join('+')})`
  }
  return 'AI正在撰稿...'
})

// ── 结果 ──
const resultLeft = ref(null); const resultRight = ref(null)
const displayLeft = ref(''); const displayRight = ref('')
const showResult = ref(false); const knowledgeMatches = ref(null)
const wordCountLeft = computed(() => displayLeft.value.length)
const wordCountRight = computed(() => displayRight.value.length)

// ── 评测 ──
const evaluation = ref(null); const evaluating = ref(false)
const dimLabels = { style_match: '文风匹配度', depth: '内容深度', naturalness: '自然度/人味', structure: '结构清晰度', overall: '整体质量' }
const scoreColor = (s) => s >= 8 ? '#67c23a' : s >= 6 ? '#e6a23c' : '#f56c6c'
function avgScore(dims) { if (!dims) return '—'; const s = Object.values(dims).map(d => d.score); return (s.reduce((a, b) => a + b, 0) / s.length).toFixed(1) }
const evalBlind = ref(true); const evalRounds = ref(2)

async function runEvaluation() {
  if (!displayLeft.value || !displayRight.value) { ElMessage.warning('需要两篇文章才能评测'); return }
  evaluating.value = true; evaluation.value = null
  try {
    const result = await evaluateKB(form.requirement.trim(), displayLeft.value, displayRight.value, form.style, { blind: evalBlind.value, rounds: evalRounds.value })
    evaluation.value = result
    if (result._meta) ElMessage.success(`评测完成 (盲评:${result._meta.blind ? 'on' : 'off'}, ${result._meta.rounds}轮)`)
  } catch (e) { ElMessage.error('评测失败: ' + e.message) } finally { evaluating.value = false }
}

// ── 知识库命中测试 ──
const kbTopics = ref('')
const kbTesting = ref(false); const kbIndexLoading = ref(false); const kbRebuilding = ref(false)
const kbResult = ref(null); const kbIndexStatus = ref(null)

const kbPresets = {
  social: ['如何看待当下社会的女性独立问题','年轻人该不该躺平','当代家庭教育困境','打工人为何缺乏自信','社会公平与机会平等'],
  tech: ['Python 3.13新特性详解','AI大模型最新进展','手机芯片性能对比','自动驾驶技术现状','量子计算能否改变世界'],
  culture: ['中国传统文化如何走向世界','如何看待天才与努力','什么样的老师才是好老师','童年的记忆与成长','文学经典是否过时了'],
  genshin: ['钟离的角色塑造与璃月文化','原神雷电将军的传说任务分析','胡桃的性格魅力与往生堂','枫丹主线剧情深度解读','纳西妲与须弥教令院的智慧主题','散兵从反派到流浪者的角色转变'],
  marquez: ['香蕉园大屠杀与遗忘','美人儿蕾梅黛丝乘床单升天','失眠症与集体遗忘的隐喻','鲜血报信：死亡如何被感知','四年大雨毁灭马孔多','猪尾巴婴儿与预言应验','魔幻现实主义如何写死亡','百年孤独中的鬼魂与复生','冰块与磁铁：陌生化手法','用魔幻笔法写暴雨和洪水'],
  mixed: ['如何看待当下社会的女性独立问题','Python 3.13新特性详解','中国传统文化如何走向世界','AI大模型最新进展','当代家庭教育困境','年轻人该不该躺平'],
}

function kbFillPreset(t) { kbTopics.value = kbPresets[t].join('\n') }

async function kbCheckStatus() {
  kbIndexLoading.value = true
  try {
    const res = await fetch('http://localhost:8001/api/knowledge/index/status')
    kbIndexStatus.value = await res.json()
    const s = kbIndexStatus.value
    if (s.vector_store_available) {
      const col = s.collections || {}
      ElMessage.success(`向量可用: ${Object.entries(col).map(([k,v]) => `${k}:${v}`).join(', ')}, 模型: ${s.embedding_model}`)
    } else { ElMessage.warning('向量存储不可用，使用关键词回退') }
  } catch (e) { ElMessage.error('获取索引状态失败: ' + e.message) } finally { kbIndexLoading.value = false }
}

async function kbRebuild() {
  kbRebuilding.value = true
  try {
    const res = await fetch('http://localhost:8001/api/knowledge/index', { method: 'POST' })
    const data = await res.json()
    data.ok ? ElMessage.success(`索引重建完成: ${data.indexed}/${data.total} 篇`) : ElMessage.error('索引重建失败: ' + (data.error || '未知错误'))
    await kbCheckStatus()
  } catch (e) { ElMessage.error('重建索引失败: ' + e.message) } finally { kbRebuilding.value = false }
}

async function kbRunTest() {
  const lines = kbTopics.value.split('\n').map(l => l.trim()).filter(l => l.length > 0)
  if (lines.length === 0) { ElMessage.warning('请输入至少一个测试话题'); return }
  kbTesting.value = true
  const details = []
  for (const topic of lines) {
    try {
      const res = await fetch(`http://localhost:8001/api/knowledge/match?topic=${encodeURIComponent(topic)}&limit=5`)
      const data = await res.json()
      const ga = (data.general || []).map(a => ({ ...a, _kb: '' }))
      const da = (data.domain || []).map(a => ({ ...a, _kb: a.kb_label || a.kb_name || '', title: a.title || '' }))
      details.push({ topic, matched: data.matched || 0, confidence: data.confidence || 'medium', allArticles: [...ga, ...da], error: data.error || null })
    } catch (e) { details.push({ topic, matched: 0, allArticles: [], error: e.message }) }
  }
  const hitTopics = details.filter(d => d.matched > 0).length
  const totalMatches = details.reduce((s, d) => s + d.matched, 0)
  const allSim = details.flatMap(d => d.allArticles.map(a => a.similarity))
  kbResult.value = {
    total: details.length, hitTopics,
    hitRate: details.length > 0 ? Math.round((hitTopics / details.length) * 100) : 0,
    avgMatches: details.length > 0 ? +(totalMatches / details.length).toFixed(1) : 0,
    avgSimilarity: allSim.length > 0 ? +(allSim.reduce((a, b) => a + b, 0) / allSim.length * 100).toFixed(2) : 0,
    details,
  }
  kbTesting.value = false
}

// ── 会话持久化 ──
function saveState() {
  try { sessionStorage.setItem(STORAGE_KEY, JSON.stringify({
    form: { ...form }, advancedOpen: [...advancedOpen.value], showResult: showResult.value,
    resultLeft: resultLeft.value, resultRight: resultRight.value,
    displayLeft: displayLeft.value, displayRight: displayRight.value,
    knowledgeMatches: knowledgeMatches.value, evaluation: evaluation.value
  })) } catch {}
}

function restoreState() {
  try {
    const raw = sessionStorage.getItem(STORAGE_KEY); if (!raw) return
    const s = JSON.parse(raw)
    Object.assign(form, s.form || {}); advancedOpen.value = s.advancedOpen || []
    showResult.value = s.showResult || false; resultLeft.value = s.resultLeft || null; resultRight.value = s.resultRight || null
    displayLeft.value = s.displayLeft || ''; displayRight.value = s.displayRight || ''
    knowledgeMatches.value = s.knowledgeMatches || null; evaluation.value = s.evaluation || null
  } catch {}
}

// ── API ──
const checkStatus = async () => {
  statusLoading.value = true
  try { const r = await checkWriterStatus(); serviceStatus.value = r.data === 'AI服务运行正常' ? 'running' : 'error'; ElMessage.success(r.data) }
  catch { serviceStatus.value = 'error'; ElMessage.error('检查服务状态失败') }
  finally { statusLoading.value = false }
}

const handleWrite = async () => {
  const req = form.requirement.trim(); if (!req) { ElMessage.warning('请输入用户要求'); return }
  stopWriting(); writing.left = true; if (form.abMode) writing.right = true
  resultLeft.value = null; resultRight.value = null; displayLeft.value = ''; displayRight.value = ''
  evaluation.value = null; showResult.value = true; knowledgeMatches.value = null
  matchKnowledge(req, 5).then(m => { knowledgeMatches.value = m; saveState() })
  const bp = { topic: req }
  if (advancedOpen.value.includes('advanced')) {
    if (form.length > 0) bp.length = form.length
    bp.style = form.style; bp.audience = form.audience; bp.generateSummary = form.generateSummary
  }
  if (form.abMode) { startStream({ ...bp, useKnowledge: true }, 'left'); startStream({ ...bp, useKnowledge: false }, 'right') }
  else { startStream({ ...bp, useKnowledge: form.useKnowledge }, 'left') }
}

function startStream(params, side) {
  const controller = new AbortController(); abortControllers[side] = controller
  const onChunk = (chunk) => { if (abortControllers[side] !== controller) return; if (side === 'left') displayLeft.value += chunk; else displayRight.value += chunk; saveState() }
  const onComplete = () => {
    if (abortControllers[side] !== controller) return; writing[side] = false; abortControllers[side] = null
    const content = side === 'left' ? displayLeft.value : displayRight.value
    const result = { title: params.topic, content, modelUsed: 'streaming', generatedAt: new Date().toISOString(), useKnowledge: params.useKnowledge }
    if (side === 'left') resultLeft.value = result; else resultRight.value = result
    saveState(); if (!isWriting.value) ElMessage.success('文章生成完成')
  }
  const onError = (error) => { if (abortControllers[side] !== controller) return; writing[side] = false; abortControllers[side] = null; console.error(`[${side}]`, error); if (!isWriting.value) ElMessage.error('文章生成失败: ' + error.message); saveState() }

  fetch('/api/user/writer/write/stream', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', 'Authorization': tokenStore.token ? `Bearer ${tokenStore.token}` : '' },
    body: JSON.stringify({ topic: params.topic, length: params.length, style: params.style, audience: params.audience, generateSummary: params.generateSummary, useKnowledge: params.useKnowledge }),
    signal: controller.signal
  }).then(response => {
    if (!response.ok) throw new Error(`HTTP ${response.status}`)
    const reader = response.body.getReader(); const decoder = new TextDecoder('utf-8'); let buffer = ''
    const readChunk = () => {
      reader.read().then(({ done, value }) => {
        if (done) { onComplete(); return }
        buffer += decoder.decode(value, { stream: true })
        let boundary = buffer.indexOf('\n\n')
        while (boundary !== -1) {
          const message = buffer.substring(0, boundary); buffer = buffer.substring(boundary + 2)
          const trimmed = message.trim()
          if (trimmed.startsWith('data:')) {
            let chunk = trimmed.substring(5).replace(/^ /, '')
            if (chunk) {
              if (chunk.startsWith('{')) { try { const p = JSON.parse(chunk); chunk = p.c || p.content || chunk } catch {} }
              if (chunk === '[DONE]') { reader.cancel().catch(() => {}); onComplete(); return }
              onChunk(chunk)
            }
          }
          boundary = buffer.indexOf('\n\n')
        }
        readChunk()
      }).catch(error => { error.name === 'AbortError' ? onComplete() : onError(error) })
    }; readChunk()
  }).catch(error => { error.name === 'AbortError' ? onComplete() : onError(error) })
}

const stopWriting = () => {
  let stopped = false
  if (abortControllers.left) { abortControllers.left.abort(); writing.left = false; abortControllers.left = null; stopped = true }
  if (abortControllers.right) { abortControllers.right.abort(); writing.right = false; abortControllers.right = null; stopped = true }
  if (stopped) ElMessage.info('已停止生成')
  saveState()
}

const resetAll = () => {
  Object.assign(form, defaultForm()); advancedOpen.value = []
  resultLeft.value = null; resultRight.value = null; displayLeft.value = ''; displayRight.value = ''
  showResult.value = false; knowledgeMatches.value = null; sessionStorage.removeItem(STORAGE_KEY)
}

const copyContent = (text) => { if (text) { navigator.clipboard.writeText(text); ElMessage.success('内容已复制到剪贴板') } }

watch([() => form, advancedOpen, showResult, displayLeft, displayRight], () => { if (showResult.value || form.requirement) saveState() }, { deep: true })

onMounted(() => { restoreState(); checkStatus(); kbCheckStatus() })
onBeforeUnmount(() => stopWriting())
</script>

<style scoped>
.writer-test-container { padding: 20px; max-width: 1600px; margin: 0 auto; }
.section-card { margin-bottom: 16px; }
.card-header { display: flex; justify-content: space-between; align-items: center; }
.card-header-right { display: flex; align-items: center; }
.toggle-row { margin-bottom: 8px; }
.toggle-hint { margin-left: 10px; color: #909399; font-size: 12px; }
.match-error, .match-empty { padding: 8px 0; }
.match-list { display: flex; flex-direction: column; gap: 8px; }
.match-item { padding: 6px 0; border-bottom: 1px solid #f0f0f0; }
.match-item:last-child { border-bottom: none; }
.match-title-row { display: flex; align-items: center; gap: 8px; margin-bottom: 4px; }
.match-title-text { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.match-excerpt { padding-left: 48px; }
.result-area { margin-bottom: 16px; }
.action-row { margin-top: 16px; padding-top: 12px; border-top: 1px solid #f0f0f0; }
:deep(.el-collapse-item__header) { font-size: 13px; color: #909399; padding: 8px 0; }
.collapse-hint { color: #c0c4cc; font-size: 12px; font-weight: normal; margin-left: 6px; }
:deep(.el-collapse-item__content) { padding-bottom: 0; }
.evaluate-section { margin-top: 20px; text-align: center; }
.eval-result { margin-top: 16px; }
.eval-verdict { margin-bottom: 16px; padding: 10px 16px; background: #fdf6ec; border-radius: 6px; border-left: 4px solid #e6a23c; }
.eval-card { margin-bottom: 12px; }
.eval-dim { margin-bottom: 10px; }
.eval-dim:last-child { margin-bottom: 0; }
.eval-dim-header { display: flex; justify-content: space-between; align-items: center; margin-bottom: 2px; }
.eval-dim-label { font-size: 13px; font-weight: 500; }
.eval-dim-score { font-size: 16px; font-weight: 700; }
.eval-error { padding: 8px; }

</style>

<!-- 知识库命中测试 — 非 scoped，避免 Vite 作用域哈希缓存问题 -->
<style>
.kb-input-area { display: flex; flex-direction: column; gap: 10px; }
.kb-input-actions { display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 8px; }
.kb-presets { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; }
.kb-preset-label { font-size: 12px; color: #909399; }
.kb-actions { display: flex; gap: 6px; }
.kb-stats { display: flex; gap: 40px; padding: 14px 24px; margin-top: 14px; background: #fff; border-radius: 8px; box-shadow: 0 2px 12px rgba(0,0,0,0.08); flex-wrap: wrap; }
.kb-stat { text-align: center; }
.kb-stat-label { display: block; font-size: 12px; color: #909399; margin-bottom: 2px; }
.kb-stat-value { font-size: 22px; font-weight: 600; color: #303133; }
.kb-stat-sub { font-size: 13px; font-weight: 400; color: #909399; }
.kb-table { width: 100%; margin-top: 14px; border-collapse: collapse; font-size: 13px; }
.kb-table th { padding: 8px 12px; text-align: left; font-weight: 600; color: #606266; background: #f5f7fa; border: 1px solid #e4e7ed; }
.kb-table td { padding: 6px 12px; border: 1px solid #e4e7ed; vertical-align: middle; }
.kb-th-topic, .kb-td-topic { min-width: 100px; max-width: 200px; }
.kb-td-topic { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.kb-th-hit, .kb-td-hit { width: 80px; text-align: center; }
.kb-th-match, .kb-td-match { min-width: 420px; }
.kb-no-match { color: #909399; font-size: 12px; font-style: italic; }
.kb-article-list { display: flex; flex-direction: column; gap: 2px; }
.kb-article-row { display: grid; grid-template-columns: 42px 1fr auto; align-items: center; gap: 8px; padding: 2px 0; }
.kb-score { width: 42px; text-align: center; }
.kb-title { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; color: #303133; }
.kb-meta { display: flex; align-items: center; gap: 4px; flex-shrink: 0; }
.kb-source { font-size: 10px; }
.kb-excerpt { padding-left: 0; margin-top: 2px; }
.kb-preview-row { display: grid; grid-template-columns: 1fr auto; align-items: center; gap: 8px; padding: 2px 0; }
</style>
