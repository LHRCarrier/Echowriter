<template>
  <el-card class="match-test-card">
    <template #header>
      <div class="card-header">
        <span>知识库命中测试</span>
        <div class="header-right">
          <el-tag v-if="indexStatus" :type="indexStatus.vector_store_available ? 'success' : 'warning'" size="small">
            {{ indexStatus.vector_store_available ? `向量: 通用${indexStatus.collections?.knowledge_articles || 0}篇, 领域库:${(indexStatus.domain_kbs || []).join(',') || '无'}` : '关键词回退' }}
          </el-tag>
          <el-tag v-if="testResult" :type="testResult.hitRate >= 50 ? 'success' : testResult.hitRate > 0 ? 'warning' : 'info'" size="small" style="margin-left:8px">
            命中率 {{ testResult.hitRate }}%
          </el-tag>
        </div>
      </div>
    </template>

    <!-- 输入区 -->
    <div class="input-area">
      <el-input
        v-model="topicsText"
        type="textarea"
        :rows="4"
        placeholder="输入测试话题，每行一个。例如：&#10;如何看待女性独立问题&#10;AI大模型最新进展&#10;当代家庭教育困境"
      />
      <div class="input-actions">
        <div class="presets">
          <span class="preset-label">快速填充：</span>
          <el-button size="small" @click="fillPreset('social')">社会类</el-button>
          <el-button size="small" @click="fillPreset('tech')">科技类</el-button>
          <el-button size="small" @click="fillPreset('culture')">文化类</el-button>
          <el-button size="small" @click="fillPreset('genshin')">原神</el-button>
          <el-button size="small" @click="fillPreset('marquez')">百年孤独</el-button>
          <el-button size="small" @click="fillPreset('mixed')">混合</el-button>
          <el-button size="small" @click="topicsText = ''">清空</el-button>
        </div>
        <div class="action-btns">
          <el-button size="small" @click="checkIndexStatus" :loading="indexLoading">索引状态</el-button>
          <el-button size="small" type="warning" @click="rebuildIndex" :loading="rebuilding">重建索引</el-button>
          <el-button type="primary" size="small" @click="runTest" :loading="testing" :disabled="!topicsText.trim()">开始测试</el-button>
        </div>
      </div>
    </div>

    <!-- 统计区：白底阴影 -->
    <div v-if="testResult" class="stats-bar">
      <div class="stat-item">
        <span class="stat-label">测试话题数</span>
        <span class="stat-value">{{ testResult.total }}</span>
      </div>
      <div class="stat-item">
        <span class="stat-label">命中话题数</span>
        <span class="stat-value">{{ testResult.hitTopics }}<span class="stat-sub"> / {{ testResult.total }}</span></span>
      </div>
      <div class="stat-item">
        <span class="stat-label">命中率</span>
        <span class="stat-value">{{ testResult.hitRate }}<span class="stat-sub">%</span></span>
      </div>
      <div class="stat-item">
        <span class="stat-label">平均匹配篇数</span>
        <span class="stat-value">{{ testResult.avgMatches }}</span>
      </div>
      <div class="stat-item">
        <span class="stat-label">平均相似度</span>
        <span class="stat-value">{{ testResult.avgSimilarity }}<span class="stat-sub">%</span></span>
      </div>
    </div>

    <!-- 结果表格 -->
    <table v-if="testResult" class="result-table">
      <thead>
        <tr>
          <th class="col-topic">测试话题</th>
          <th class="col-hit">命中</th>
          <th class="col-match">匹配文章</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="d in testResult.details" :key="d.topic">
          <td class="col-topic" :title="d.topic">{{ d.topic }}</td>
          <td class="col-hit" align="center">
            <el-tag :type="d.matched > 0 ? 'success' : 'danger'" size="small" effect="dark">
              {{ d.matched > 0 ? d.matched + '篇' : '未命中' }}
            </el-tag>
          </td>
          <td class="col-match">
            <template v-if="d.allArticles.length === 0">
              <span class="no-match">— 无匹配 —</span>
            </template>
            <div v-else class="article-list">
              <div v-for="a in d.allArticles" :key="a.title + (a.entity_name || '')" class="article-row">
                <el-tag
                  :type="a.similarity >= 0.3 ? 'success' : a.similarity >= 0.15 ? 'warning' : 'info'"
                  size="small"
                  effect="dark"
                  class="score-cell"
                >{{ (a.similarity * 100).toFixed(0) }}%</el-tag>
                <span class="title-cell">{{ a.title }}</span>
                <el-tag v-if="a.source" size="small" :type="a.source === 'vector' ? '' : 'info'" effect="plain" class="source-cell">
                  {{ a.source === 'vector' ? '向量' : '关键词' }}
                </el-tag>
                <span class="tags-cell">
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
</template>

<script setup>
import { ref, onMounted } from 'vue'
import { ElMessage } from 'element-plus'

const topicsText = ref('')
const testing = ref(false)
const indexLoading = ref(false)
const rebuilding = ref(false)
const testResult = ref(null)
const indexStatus = ref(null)

const presets = {
  social: [
    '如何看待当下社会的女性独立问题',
    '年轻人该不该躺平',
    '当代家庭教育困境',
    '打工人为何缺乏自信',
    '社会公平与机会平等',
  ],
  tech: [
    'Python 3.13新特性详解',
    'AI大模型最新进展',
    '手机芯片性能对比',
    '自动驾驶技术现状',
    '量子计算能否改变世界',
  ],
  culture: [
    '中国传统文化如何走向世界',
    '如何看待天才与努力',
    '什么样的老师才是好老师',
    '童年的记忆与成长',
    '文学经典是否过时了',
  ],
  genshin: [
    '钟离的角色塑造与璃月文化',
    '原神雷电将军的传说任务分析',
    '胡桃的性格魅力与往生堂',
    '枫丹主线剧情深度解读',
    '纳西妲与须弥教令院的智慧主题',
    '散兵从反派到流浪者的角色转变',
  ],
  marquez: [
    '香蕉园大屠杀与遗忘',
    '美人儿蕾梅黛丝乘床单升天',
    '失眠症与集体遗忘的隐喻',
    '鲜血报信：死亡如何被感知',
    '四年大雨毁灭马孔多',
    '猪尾巴婴儿与预言应验',
    '魔幻现实主义如何写死亡',
    '百年孤独中的鬼魂与复生',
    '冰块与磁铁：陌生化手法',
    '用魔幻笔法写暴雨和洪水',
  ],
  mixed: [
    '如何看待当下社会的女性独立问题',
    'Python 3.13新特性详解',
    '中国传统文化如何走向世界',
    'AI大模型最新进展',
    '当代家庭教育困境',
    '年轻人该不该躺平',
  ],
}

function fillPreset(type) {
  topicsText.value = presets[type].join('\n')
}

async function checkIndexStatus() {
  indexLoading.value = true
  try {
    const res = await fetch('http://localhost:8001/api/knowledge/index/status')
    indexStatus.value = await res.json()
    const s = indexStatus.value
    if (s.vector_store_available) {
      const col = s.collections || {}
      ElMessage.success(`向量可用: ${Object.entries(col).map(([k,v]) => `${k}:${v}`).join(', ')}, 模型: ${s.embedding_model}`)
    } else {
      ElMessage.warning('向量存储不可用，使用关键词回退')
    }
  } catch (e) {
    ElMessage.error('获取索引状态失败: ' + e.message)
  } finally {
    indexLoading.value = false
  }
}

async function rebuildIndex() {
  rebuilding.value = true
  try {
    const res = await fetch('http://localhost:8001/api/knowledge/index', { method: 'POST' })
    const data = await res.json()
    if (data.ok) {
      ElMessage.success(`索引重建完成: ${data.indexed}/${data.total} 篇`)
    } else {
      ElMessage.error('索引重建失败: ' + (data.error || '未知错误'))
    }
    await checkIndexStatus()
  } catch (e) {
    ElMessage.error('重建索引失败: ' + e.message)
  } finally {
    rebuilding.value = false
  }
}

async function runTest() {
  const lines = topicsText.value
    .split('\n')
    .map(l => l.trim())
    .filter(l => l.length > 0)

  if (lines.length === 0) {
    ElMessage.warning('请输入至少一个测试话题')
    return
  }

  testing.value = true
  const details = []

  for (const topic of lines) {
    try {
      const res = await fetch(
        `http://localhost:8001/api/knowledge/match?topic=${encodeURIComponent(topic)}&limit=5`
      )
      const data = await res.json()
      const generalArticles = (data.general || []).map(a => ({ ...a, _kb: '' }))
      const domainArticles = (data.domain || []).map(a => ({
        ...a,
        _kb: a.kb_label || a.kb_name || '',
        title: a.title || '',
      }))
      details.push({
        topic,
        matched: data.matched || 0,
        confidence: data.confidence || 'medium',
        allArticles: [...generalArticles, ...domainArticles],
        error: data.error || null,
      })
    } catch (e) {
      details.push({ topic, matched: 0, allArticles: [], error: e.message })
    }
  }

  const hitTopics = details.filter(d => d.matched > 0).length
  const totalMatches = details.reduce((sum, d) => sum + d.matched, 0)
  const allSimilarities = details.flatMap(d => d.allArticles.map(a => a.similarity))

  testResult.value = {
    total: details.length,
    hitTopics,
    hitRate: details.length > 0 ? Math.round((hitTopics / details.length) * 100) : 0,
    avgMatches: details.length > 0 ? +(totalMatches / details.length).toFixed(1) : 0,
    avgSimilarity: allSimilarities.length > 0
      ? +(allSimilarities.reduce((a, b) => a + b, 0) / allSimilarities.length * 100).toFixed(2)
      : 0,
    details,
  }

  testing.value = false
}

onMounted(() => {
  checkIndexStatus()
})
</script>

<style scoped>
.match-test-card { margin-bottom: 16px; }

.card-header { display: flex; justify-content: space-between; align-items: center; }
.header-right { display: flex; align-items: center; }

.input-area { display: flex; flex-direction: column; gap: 10px; }
.input-actions { display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 8px; }
.presets { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; }
.preset-label { font-size: 12px; color: #909399; }
.action-btns { display: flex; gap: 6px; }

/* 统计区：白底阴影 */
.stats-bar {
  display: flex;
  gap: 40px;
  padding: 14px 24px;
  margin-top: 14px;
  background: #fff;
  border-radius: 8px;
  box-shadow: 0 2px 12px rgba(0,0,0,0.08);
  flex-wrap: wrap;
}
.stat-item { text-align: center; }
.stat-label { display: block; font-size: 12px; color: #909399; margin-bottom: 2px; }
.stat-value { font-size: 22px; font-weight: 600; color: #303133; }
.stat-sub { font-size: 13px; font-weight: 400; color: #909399; }

/* 结果表格 */
.result-table {
  width: 100%;
  margin-top: 14px;
  border-collapse: collapse;
  font-size: 13px;
}
.result-table th {
  padding: 8px 12px;
  text-align: left;
  font-weight: 600;
  color: #606266;
  background: #f5f7fa;
  border: 1px solid #e4e7ed;
}
.result-table td {
  padding: 8px 12px;
  border: 1px solid #e4e7ed;
  vertical-align: middle;
}

.col-topic { min-width: 120px; max-width: 200px; }
.col-hit { width: 80px; text-align: center; }
.col-match { min-width: 420px; }

.no-match { color: #909399; font-size: 12px; font-style: italic; }

.article-list { display: flex; flex-direction: column; gap: 2px; }

/* 每篇文章：grid 3 列 */
.article-row {
  display: grid;
  grid-template-columns: 42px 1fr auto;
  align-items: center;
  gap: 8px;
  padding: 2px 0;
}

.score-cell { width: 42px; text-align: center; }

.title-cell {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  color: #303133;
}

.source-cell { font-size: 10px; flex-shrink: 0; }

.tags-cell {
  display: flex;
  align-items: center;
  gap: 4px;
  flex-shrink: 0;
}
</style>
