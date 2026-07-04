import request from '/src/utils/request'
import { useUserTokenStore } from '/src/stores/token.js'

/** AI撰稿 */
export const writeArticle = (params) => {
    return request.post('/user/writer/write', params)
}

/** 快速撰稿 */
export const quickWrite = (topic) => {
    return request.get('/user/writer/quick-write', { params: { topic } })
}

/** 检查AI服务状态 */
export const checkWriterStatus = () => {
    return request.get('/user/writer/status')
}

/** 基于热点数据撰稿 */
export const writeFromHot = (params) => {
    return request.post('/user/writer/write-from-hot', params)
}

/** 自动发布：评分→筛选→撰稿→入库 */
export const autoPublish = (topN = 5, partition = 'all', minScore = 60) => {
    return request.post('/user/writer/auto-publish', null, {
        params: { topN, partition, minScore }
    })
}

/**
 * 流式AI撰稿（通过Spring Boot代理 -> Python AI服务SSE）
 * Spring Boot将Python的JSON-SSE转换为纯文本SSE: data:content\n\n
 */
export const writeArticleStream = (params, onChunk, onComplete, onError) => {
    const tokenStore = useUserTokenStore()
    const token = tokenStore.token || ''

    fetch('/api/user/writer/write/stream', {
        method: 'POST',
        headers: {
            'Content-Type': 'application/json',
            'Authorization': token ? `Bearer ${token}` : ''
        },
        body: JSON.stringify(params)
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
                // 按SSE消息边界(\n\n)分割，而非按行(\n)，避免文章内容中的换行被截断
                let boundary = buffer.indexOf('\n\n')
                while (boundary !== -1) {
                    const message = buffer.substring(0, boundary)
                    buffer = buffer.substring(boundary + 2)
                    const trimmed = message.trim()
                    if (trimmed.startsWith('data:')) {
                        let chunk = trimmed.substring(5).replace(/^ /, '')
                        if (chunk) {
                            if (chunk.startsWith('{')) {
                                try { const p = JSON.parse(chunk); chunk = p.c || chunk } catch (_) {}
                            }
                            if (chunk === '[DONE]') {
                                reader.cancel().catch(() => {})
                                onComplete && onComplete()
                                return
                            }
                            onChunk && onChunk(chunk)
                        }
                    }
                    boundary = buffer.indexOf('\n\n')
                }
                readChunk()
            }).catch(error => {
                onError && onError(error)
            })
        }
        readChunk()
    })
    .catch(error => {
        onError && onError(error)
    })
}

/** 发布稿件到B站 */
export const publishToPlatform = (articleId) => {
    return request.post(`/user/writer/publish/${articleId}`)
}

/** 查询稿件发布状态 */
export const getPublishStatus = (articleId) => {
    return request.get(`/user/writer/publish/${articleId}`)
}

/**
 * 知识库匹配预览（直接调用Python AI服务）
 * 返回与话题匹配的高质量参考文章列表
 */
export const matchKnowledge = async (topic, limit = 5) => {
    const pythonServiceUrl = 'http://localhost:8001'
    try {
        const response = await fetch(
            `${pythonServiceUrl}/api/knowledge/match?topic=${encodeURIComponent(topic)}&limit=${limit}`
        )
        if (!response.ok) {
            throw new Error(`HTTP error! status: ${response.status}`)
        }
        return await response.json()
    } catch (error) {
        console.error('知识库匹配请求失败:', error)
        return { matched: 0, articles: [], error: error.message }
    }
}

/**
 * 知识库效果评测：对比有/无知识库两篇文章的量化打分
 */
export const evaluateKB = async (topic, articleWithKb, articleWithoutKb, style = 'neutral', options = {}) => {
    const pythonServiceUrl = 'http://localhost:8001'
    const response = await fetch(`${pythonServiceUrl}/api/writer/evaluate`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
            topic,
            article_with_kb: articleWithKb,
            article_without_kb: articleWithoutKb,
            style,
            blind: options.blind !== undefined ? options.blind : true,
            rounds: options.rounds || 1,
        })
    })
    if (!response.ok) {
        throw new Error(`HTTP error! status: ${response.status}`)
    }
    return await response.json()
}
