<script setup>
import { ref, onMounted } from 'vue'
import { useRouter, useRoute } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Edit } from '@element-plus/icons-vue'
import { marked } from 'marked'
import { QuillEditor } from '@vueup/vue-quill'
import '@vueup/vue-quill/dist/vue-quill.snow.css'
import { getArticleDetailService, updateArticlesService } from '/src/api/article'
import { getArticleCategoryListService } from '/src/api/article-category'
import { uploadFileService } from '/src/api/common'
import AgentPanel from './components/AgentPanel.vue'

const router = useRouter()
const route = useRoute()

const article = ref(null)
const categoryName = ref('')
const loading = ref(true)
const categorys = ref([])

// ── Edit drawer ──
const editTitle = ref('修改文章')
const visibleDrawer = ref(false)
const submitLoading = ref(false)
const pendingFile = ref(null)
const preview = ref('')
const editorKey = ref(0)

const articleModel = ref({
  id: '',
  title: '',
  categoryId: '',
  coverImg: '',
  content: '',
  state: ''
})

const fetchArticle = async () => {
  const id = route.query.id
  if (!id) {
    router.replace('/article/manage')
    return
  }
  loading.value = true
  try {
    const result = await getArticleDetailService(id)
    article.value = result.data
    if (article.value?.categoryId) {
      try {
        const cats = await getArticleCategoryListService({ page: 1, pageSize: 100 })
        categorys.value = cats.data.records || []
        const cat = categorys.value.find(c => c.id == article.value.categoryId)
        if (cat) categoryName.value = cat.categoryName
      } catch (e) { /* ignore */ }
    }
  } catch (e) {
    console.error('加载文章详情失败', e)
  } finally {
    loading.value = false
  }
}

const renderMarkdown = (content) => {
  if (!content) return ''
  return marked.parse(content)
}

const formatDate = (dateStr) => {
  if (!dateStr) return ''
  return new Date(dateStr).toLocaleDateString('zh-CN', {
    year: 'numeric', month: '2-digit', day: '2-digit',
    hour: '2-digit', minute: '2-digit'
  })
}

const goBack = () => {
  router.push('/article/manage')
}

// ── Edit drawer logic ──
const openEditDrawer = () => {
  editTitle.value = '修改文章'
  visibleDrawer.value = true
  articleModel.value = {
    id: article.value.id,
    title: article.value.title || '',
    coverImg: article.value.coverImg || '',
    content: article.value.content || '',
    state: article.value.state || '',
    categoryId: article.value.categoryId || ''
  }
  preview.value = article.value.coverImg || ''
  pendingFile.value = null
}

const handleBeforeUpload = (file) => {
  const isImage = file.type.startsWith('image/')
  if (!isImage) {
    ElMessage.error('只能上传图片文件！')
    return false
  }
  const isLt5M = file.size / 1024 / 1024 < 5
  if (!isLt5M) {
    ElMessage.error('图片大小不能超过 5MB！')
    return false
  }
  return true
}

const handleFileChange = (file) => {
  if (file.raw) {
    pendingFile.value = file.raw
    const reader = new FileReader()
    reader.onload = (e) => {
      preview.value = e.target.result
    }
    reader.readAsDataURL(file.raw)
  }
}

const submitArticle = async (state) => {
  if (!articleModel.value.title.trim()) {
    ElMessage.warning('请输入文章标题')
    return
  }
  if (!articleModel.value.categoryId) {
    ElMessage.warning('请选择文章分类')
    return
  }
  if (!articleModel.value.content || articleModel.value.content === '<p><br></p>') {
    ElMessage.warning('请输入文章内容')
    return
  }

  submitLoading.value = true

  try {
    let coverImgUrl = articleModel.value.coverImg || ''
    if (pendingFile.value && pendingFile.value instanceof File) {
      const formData = new FormData()
      formData.append('file', pendingFile.value)
      const uploadResult = await uploadFileService(formData)
      coverImgUrl = uploadResult.data
      pendingFile.value = null
      preview.value = ''
    }

    const submitData = {
      id: articleModel.value.id,
      title: articleModel.value.title,
      content: articleModel.value.content,
      categoryId: Number(articleModel.value.categoryId),
      state: state === 'published' ? '已发布' : '草稿',
      coverImg: coverImgUrl
    }

    const result = await updateArticlesService(submitData)
    if (result.code === 0) {
      ElMessage.success(state === 'published' ? '发布成功！' : '保存草稿成功！')
      visibleDrawer.value = false
      resetForm()
      await fetchArticle()
    } else {
      ElMessage.error(result.message || '操作失败')
    }
  } catch (error) {
    console.error('提交失败:', error)
    ElMessage.error('操作失败，请重试！')
  } finally {
    submitLoading.value = false
  }
}

const resetForm = () => {
  articleModel.value = { id: '', title: '', content: '', categoryId: '', coverImg: '', state: '' }
  preview.value = ''
  pendingFile.value = null
  editorKey.value++
}

const handleDrawerClose = () => {
  resetForm()
  pendingFile.value = null
  preview.value = ''
}

onMounted(fetchArticle)
</script>

<template>
  <div class="preview-container">
    <!-- 导航栏 -->
    <div class="preview-nav">
      <el-button text @click="goBack">← 返回管理</el-button>
      <el-button v-if="article" type="primary" :icon="Edit" @click="openEditDrawer">编辑</el-button>
    </div>

    <div v-if="loading" class="preview-loading">
      <el-skeleton :rows="10" animated />
    </div>

    <template v-else-if="article">
      <div v-if="article.coverImg" class="preview-cover">
        <img :src="article.coverImg" :alt="article.title" referrerpolicy="no-referrer" @error="e => e.target.style.display='none'" />
      </div>

      <h1 class="preview-title">{{ article.title }}</h1>

      <div class="preview-meta">
        <el-tag v-if="categoryName" size="small" type="info">{{ categoryName }}</el-tag>
        <el-tag v-if="article.state" size="small" :type="article.state === '已发布' ? 'success' : 'warning'">{{ article.state }}</el-tag>
        <span class="preview-date">{{ formatDate(article.createTime) }}</span>
      </div>

      <el-divider />

      <div class="markdown-body" v-html="renderMarkdown(article.content)" />
    </template>

    <div v-else class="preview-empty">
      <el-empty description="文章不存在" />
      <el-button type="primary" @click="goBack">返回管理</el-button>
    </div>

    <!-- 编辑抽屉 -->
    <el-drawer v-model="visibleDrawer" :title="editTitle" direction="rtl" size="50%" @close="handleDrawerClose">
      <el-form :model="articleModel" label-width="100px">
        <el-form-item label="文章标题">
          <el-input v-model="articleModel.title" placeholder="请输入标题"></el-input>
        </el-form-item>

        <el-form-item label="文章分类">
          <el-select placeholder="请选择" v-model="articleModel.categoryId">
            <el-option v-for="c in categorys" :key="c.id" :label="c.categoryName" :value="c.id"></el-option>
          </el-select>
        </el-form-item>

        <el-form-item label="文章封面">
          <el-upload class="avatar-uploader" :auto-upload="false" :show-file-list="false"
            :before-upload="handleBeforeUpload" :on-change="handleFileChange"
            accept="image/jpeg,image/png,image/gif,image/jpg">
            <img v-if="preview" :src="preview" class="avatar" />
            <img v-else-if="articleModel.coverImg" :src="articleModel.coverImg" class="avatar" />
            <el-icon v-else class="avatar-uploader-icon">
              <span style="font-size:28px;color:#8c939d">+</span>
            </el-icon>
          </el-upload>
          <div class="upload-tip">支持 jpg、png、gif 格式，大小不超过 5MB</div>
        </el-form-item>

        <el-form-item label="文章内容">
          <div class="editor">
            <quill-editor theme="snow" :key="editorKey" v-model:content="articleModel.content" contentType="html" />
          </div>
        </el-form-item>

        <el-form-item>
          <el-button type="primary" @click="submitArticle('published')" :loading="submitLoading">发布</el-button>
          <el-button type="info" @click="submitArticle('draft')" :loading="submitLoading">草稿</el-button>
        </el-form-item>
      </el-form>
    </el-drawer>
  </div>

  <!-- AI Writing Agent -->
  <AgentPanel :article="article" />
</template>

<style lang="scss" scoped>
.preview-container {
  max-width: 860px;
  margin: 0 auto;
}

.preview-nav {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 16px;
}

.preview-loading {
  padding: 40px 0;
}

.preview-cover {
  width: 100%;
  max-height: 400px;
  overflow: hidden;
  border-radius: 8px;
  margin-bottom: 24px;

  img {
    width: 100%;
    height: 100%;
    object-fit: cover;
    display: block;
  }
}

.preview-title {
  font-size: 28px;
  font-weight: 700;
  line-height: 1.4;
  margin: 0 0 16px;
  color: #303133;
}

.preview-meta {
  display: flex;
  align-items: center;
  gap: 16px;
}

.preview-date {
  font-size: 14px;
  color: #999;
}

.preview-empty {
  text-align: center;
  padding: 80px 0;
}

/* 抽屉样式 */
.avatar-uploader {
  :deep() {
    .avatar {
      width: 178px;
      height: 178px;
      display: block;
    }

    .el-upload {
      border: 1px dashed var(--el-border-color);
      border-radius: 6px;
      cursor: pointer;
      position: relative;
      overflow: hidden;
      transition: var(--el-transition-duration-fast);
    }

    .el-upload:hover {
      border-color: var(--el-color-primary);
    }

    .el-icon.avatar-uploader-icon {
      font-size: 28px;
      color: #8c939d;
      width: 178px;
      height: 178px;
      text-align: center;
    }
  }
}

.editor {
  width: 100%;

  :deep(.ql-editor) {
    min-height: 200px;
  }
}

.upload-tip {
  font-size: 12px;
  color: #999;
  margin-top: 4px;
}

/* Markdown 渲染样式 */
.markdown-body {
  font-size: 16px;
  line-height: 1.8;
  color: #333;
  word-break: break-word;

  :deep(h1) {
    font-size: 26px;
    font-weight: 700;
    margin: 24px 0 16px;
    padding-bottom: 8px;
    border-bottom: 1px solid #eee;
  }

  :deep(h2) {
    font-size: 22px;
    font-weight: 700;
    margin: 24px 0 14px;
  }

  :deep(h3) {
    font-size: 19px;
    font-weight: 600;
    margin: 20px 0 12px;
  }

  :deep(h4), :deep(h5), :deep(h6) {
    font-size: 17px;
    font-weight: 600;
    margin: 16px 0 10px;
  }

  :deep(p) {
    margin: 0 0 14px;
  }

  :deep(ul), :deep(ol) {
    padding-left: 24px;
    margin-bottom: 14px;
  }

  :deep(li) {
    margin-bottom: 4px;
  }

  :deep(blockquote) {
    margin: 16px 0;
    padding: 12px 20px;
    border-left: 4px solid #409eff;
    background: #f5f7fa;
    color: #666;

    p {
      margin: 0;
    }
  }

  :deep(code) {
    background: #f5f7fa;
    padding: 2px 6px;
    border-radius: 4px;
    font-family: 'Consolas', 'Monaco', monospace;
    font-size: 14px;
    color: #e96900;
  }

  :deep(pre) {
    background: #282c34;
    border-radius: 8px;
    padding: 16px 20px;
    overflow-x: auto;
    margin: 16px 0;

    code {
      background: none;
      padding: 0;
      color: #abb2bf;
      font-size: 14px;
      line-height: 1.6;
    }
  }

  :deep(table) {
    width: 100%;
    border-collapse: collapse;
    margin: 16px 0;

    th, td {
      border: 1px solid #e0e0e0;
      padding: 10px 14px;
      text-align: left;
    }

    th {
      background: #f5f7fa;
      font-weight: 600;
    }
  }

  :deep(img) {
    max-width: 100%;
    border-radius: 6px;
    margin: 12px 0;
  }

  :deep(hr) {
    border: none;
    border-top: 1px solid #eee;
    margin: 24px 0;
  }

  :deep(a) {
    color: #409eff;
    text-decoration: none;

    &:hover {
      text-decoration: underline;
    }
  }

  :deep(strong) {
    font-weight: 700;
  }
}
</style>
