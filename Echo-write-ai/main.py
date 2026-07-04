"""
AI服务主入口
基于FastAPI实现REST API接口
"""
from datetime import datetime
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from config import config
from schemas.request import WriteArticleRequest, WriteFromHotRequest, AnalyzeHotTopicRequest, CollectInfoRequest, EvaluateKBRequest, AgentChatRequest, PublishArticleRequest
from schemas.response import WriteArticleResponse, AnalyzeHotTopicResponse, CollectInfoResponse, ServiceStatus, BiliHotResponse, PublishArticleResponse
from services.writer_service import writer_service
from services.hot_topic_service import hot_topic_service
from services.info_collect_service import info_collect_service
from fastapi.responses import StreamingResponse
import json
import asyncio

# 记录服务启动时间
START_TIME = datetime.now()

# 创建FastAPI应用
app = FastAPI(
    title="撰稿人AI服务",
    description="提供AI撰稿、热点分析、信息搜集等功能的REST API服务",
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc"
)

# 配置CORS中间件
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ==================== 健康检查接口 ====================

@app.get("/health", response_model=ServiceStatus, tags=["健康检查"])
async def health_check():
    """
    健康检查接口
    
    返回服务状态信息，用于监控和诊断
    """
    return ServiceStatus(
        service_name="撰稿人AI服务",
        status="running",
        ai_model_status="available" if writer_service.is_available() else "unavailable (using mock)",
        started_at=START_TIME,
        current_time=datetime.now()
    )

# ==================== 知识库匹配预览接口 ====================

@app.get("/api/knowledge/match", tags=["知识库"])
async def match_knowledge(topic: str, limit: int = 5):
    """知识库匹配预览，返回与话题匹配的参考文章（通用库 + 命中领域库）"""
    try:
        from shared.knowledge import get_retriever
        retriever = get_retriever()
        kb_result = retriever.retrieve(topic=topic, top_k=limit)
        general = kb_result.get("general", [])
        domain = kb_result.get("domain", {})
        confidence = kb_result.get("_confidence", "medium")

        # 构建领域库结果（前端兼容：展平为列表，附 kb_name）
        domain_flat = []
        for kb_name, articles in domain.items():
            kb_config = config.DOMAIN_KNOWLEDGE_BASES.get(kb_name, {})
            entity_fields = kb_config.get("entity_fields", [])
            for a in articles:
                item = {
                    "kb_name": kb_name,
                    "kb_label": kb_config.get("label", kb_name),
                    "title": a.get("title", ""),
                    "similarity": round(a.get("score", 0), 4),
                    "source": a.get("_source", ""),
                    "excerpt": (a.get("excerpt", "") or "")[:200],
                }
                for f in entity_fields:
                    item[f] = a.get(f, "")
                domain_flat.append(item)

        return {
            "matched": len(general) + len(domain_flat),
            "confidence": confidence,
            "matched_kbs": kb_result.get("_matched_kbs", []),
            "general": [
                {
                    "title": a.get("title", ""),
                    "author": a.get("author", ""),
                    "category": a.get("category", ""),
                    "similarity": round(a.get("score", 0), 4),
                    "source": a.get("_source", ""),
                    "excerpt": (a.get("excerpt", "") or "")[:200]
                }
                for a in general
            ],
            "domain": domain_flat,
        }
    except Exception as e:
        return {"matched": 0, "general": [], "domain": [], "error": str(e)}

# ==================== 知识库向量索引管理 ====================

@app.get("/api/knowledge/index/status", tags=["知识库"])
async def knowledge_index_status():
    """获取向量索引与重排序状态（所有知识库）"""
    try:
        from shared.knowledge import get_embedder, get_vector_store, get_reranker
        emb = get_embedder()
        store = get_vector_store()
        reranker = get_reranker()

        # 动态列出所有集合
        collections = {}
        if store:
            for c in store.list_collections():
                collections[c["name"]] = c["count"]

        gen_count = collections.get("knowledge_articles", 0)

        # 各领域库 rerank 状态
        rerank_active = {}
        for kb_name, kb in config.get_enabled_domain_kbs().items():
            cnt = collections.get(kb["collection"], 0)
            rerank_active[kb_name] = config.RERANK_ENABLED and cnt >= config.RERANK_AUTO_THRESHOLD

        return {
            "embedding_enabled": emb.enabled if emb else False,
            "embedding_model": config.EMBEDDING_MODEL,
            "vector_store_available": store.available if store else False,
            "collections": collections,
            "domain_kbs": list(config.get_enabled_domain_kbs().keys()),
            "rerank": {
                "enabled": config.RERANK_ENABLED and reranker is not None,
                "model": config.RERANK_MODEL,
                "coarse_top_n": config.RERANK_COARSE_TOP_N,
                "final_top_k": config.RERANK_FINAL_TOP_K,
                "auto_threshold": config.RERANK_AUTO_THRESHOLD,
                "active_for_general": config.RERANK_ENABLED and gen_count >= config.RERANK_AUTO_THRESHOLD,
                "active_for_domain": rerank_active,
            }
        }
    except Exception as e:
        return {"error": str(e)}


@app.post("/api/knowledge/index", tags=["知识库"])
async def knowledge_build_index():
    """从 MySQL 全量构建向量索引"""
    try:
        from shared.knowledge import get_retriever
        retriever = get_retriever()
        result = retriever.build_index()
        return result
    except Exception as e:
        return {"ok": False, "error": str(e)}


@app.post("/api/knowledge/index/{article_id}", tags=["知识库"])
async def knowledge_index_one(article_id: int):
    """索引单篇通用知识库文章"""
    try:
        from shared.knowledge import get_retriever
        retriever = get_retriever()
        ok = retriever.index_one(article_id)
        return {"ok": ok, "article_id": article_id}
    except Exception as e:
        return {"ok": False, "error": str(e)}


# ==================== 领域知识库管理（注册表驱动，通用端点） ====================

@app.get("/api/knowledge/domain/{kb_name}/match", tags=["领域知识库"])
async def domain_knowledge_match(kb_name: str, topic: str, limit: int = 5):
    """领域知识库匹配预览（通用端点）"""
    try:
        if kb_name not in config.DOMAIN_KNOWLEDGE_BASES:
            raise HTTPException(status_code=404, detail=f"未知的知识库: {kb_name}")
        kb_config = config.DOMAIN_KNOWLEDGE_BASES[kb_name]
        from shared.knowledge import get_retriever
        retriever = get_retriever()
        kb_result = retriever.retrieve(topic=topic, top_k=limit)
        domain_articles = kb_result.get("domain", {}).get(kb_name, [])
        entity_fields = kb_config.get("entity_fields", [])
        return {
            "kb_name": kb_name,
            "kb_label": kb_config.get("label", kb_name),
            "matched": len(domain_articles),
            "is_matched": kb_name in kb_result.get("_matched_kbs", []),
            "articles": [
                {
                    "title": a.get("title", ""),
                    **{f: a.get(f, "") for f in entity_fields},
                    "similarity": round(a.get("score", 0), 4),
                    "source": a.get("_source", ""),
                    "excerpt": (a.get("excerpt", "") or "")[:200]
                }
                for a in domain_articles
            ]
        }
    except HTTPException:
        raise
    except Exception as e:
        return {"matched": 0, "articles": [], "error": str(e)}


@app.get("/api/knowledge/domain/{kb_name}/index/status", tags=["领域知识库"])
async def domain_index_status(kb_name: str):
    """获取领域知识库向量索引状态（通用端点）"""
    try:
        if kb_name not in config.DOMAIN_KNOWLEDGE_BASES:
            raise HTTPException(status_code=404, detail=f"未知的知识库: {kb_name}")
        kb_config = config.DOMAIN_KNOWLEDGE_BASES[kb_name]
        from shared.knowledge import get_vector_store
        store = get_vector_store()
        collection = kb_config["collection"]
        return {
            "kb_name": kb_name,
            "kb_label": kb_config.get("label", kb_name),
            "collection": collection,
            "vector_store_available": store.available if store else False,
            "vector_count": store.count(collection) if store else 0,
            "enabled": kb_config.get("enabled", True),
        }
    except HTTPException:
        raise
    except Exception as e:
        return {"error": str(e)}


@app.post("/api/knowledge/domain/{kb_name}/index", tags=["领域知识库"])
async def domain_build_index(kb_name: str):
    """从 MySQL 全量构建领域知识库向量索引（通用端点）"""
    try:
        if kb_name not in config.DOMAIN_KNOWLEDGE_BASES:
            raise HTTPException(status_code=404, detail=f"未知的知识库: {kb_name}")
        from shared.knowledge import get_retriever
        retriever = get_retriever()
        result = retriever.build_domain_index(kb_name)
        return result
    except HTTPException:
        raise
    except Exception as e:
        return {"ok": False, "error": str(e)}


@app.post("/api/knowledge/domain/{kb_name}/index/{article_id}", tags=["领域知识库"])
async def domain_index_one(kb_name: str, article_id: int):
    """索引单篇领域知识库文章（通用端点）"""
    try:
        if kb_name not in config.DOMAIN_KNOWLEDGE_BASES:
            raise HTTPException(status_code=404, detail=f"未知的知识库: {kb_name}")
        from shared.knowledge import get_retriever
        retriever = get_retriever()
        ok = retriever.domain_index_one(kb_name, article_id)
        return {"ok": ok, "kb_name": kb_name, "article_id": article_id}
    except HTTPException:
        raise
    except Exception as e:
        return {"ok": False, "error": str(e)}


# ==================== AI撰稿接口 ====================

@app.post("/api/writer/write", response_model=WriteArticleResponse, tags=["AI撰稿"])
async def write_article(request: WriteArticleRequest):
    try:
        print(f"[调用链-2/4] FastAPI收到撰稿: topic={request.topic}, length={request.length}, style={request.style}")
        result = writer_service.write_article(request)
        print(f"[调用链-4/4] FastAPI撰稿完成: articleId={result.article_id}, title={result.title}, contentLen={len(result.content)}")
        return result
    except Exception as e:
        print(f"[调用链-ERROR] 撰稿失败: {e}")
        raise HTTPException(status_code=500, detail=f"文章生成失败: {str(e)}")

@app.post("/api/writer/write/stream", tags=["AI撰稿"])
async def write_article_stream(request: WriteArticleRequest):
    """
    AI撰稿流式接口（实时显示）

    根据话题生成文章内容，支持流式返回，可实时显示在前端

    参数：
    - topic: 要撰写的话题或关键词
    - length: 文章预期长度（默认500字）
    - style: 文章风格（neutral/formal/casual/technical）
    - audience: 目标受众（general/professional/student）
    - references: 参考信息列表（可选）
    - generate_summary: 是否生成摘要（默认true）

    返回：
    - 流式返回文章内容片段
    """
    def generate():
        for chunk in writer_service.stream_article_content(request):
            yield f"data: {json.dumps({'content': chunk})}\n\n"

    return StreamingResponse(
        generate(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "Access-Control-Allow-Origin": "*"
        }
    )

@app.post("/api/writer/write-from-hot", response_model=WriteArticleResponse, tags=["AI撰稿"])
async def write_article_from_hot(request: WriteFromHotRequest):
    try:
        desc_len = len(request.description) if request.description else 0
        print(f"[调用链-2/4] FastAPI收到热点撰稿: title={request.title}, score={request.hot_score}, partition={request.partition}, descLen={desc_len}")
        result = writer_service.write_article_from_hot(request)
        print(f"[调用链-4/4] FastAPI热点撰稿完成: articleId={result.article_id}, title={result.title}, contentLen={len(result.content)}")
        return result
    except Exception as e:
        print(f"[调用链-ERROR] 热点撰稿失败: {e}")
        raise HTTPException(status_code=500, detail=f"热点文章生成失败: {str(e)}")


@app.post("/api/writer/evaluate", tags=["AI撰稿"])
async def evaluate_kb_quality(request: EvaluateKBRequest):
    """对比评测两篇文章（有/无知识库），返回各维度量化打分"""
    try:
        result = writer_service.evaluate_kb(
            topic=request.topic,
            article_with_kb=request.article_with_kb,
            article_without_kb=request.article_without_kb,
            style=request.style or "neutral",
            blind=request.blind if request.blind is not None else True,
            rounds=request.rounds if request.rounds is not None else 1,
        )
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"评测失败: {str(e)}")


# ==================== 热点分析接口 ====================

@app.post("/api/hot-topic/analyze", response_model=AnalyzeHotTopicResponse, tags=["热点分析"])
async def analyze_hot_topics(request: AnalyzeHotTopicRequest):
    """
    热点分析接口
    
    分析平台热点话题，返回TopN热点列表
    
    参数：
    - platform: 平台分区（all/tech/entertainment/sports/politics）
    - days: 分析时间范围（默认60天）
    - limit: 返回数量（默认10）
    
    返回：
    - analyzed_at: 分析时间
    - time_range_days: 时间范围
    - hot_topics: 热点话题列表
    """
    try:
        result = hot_topic_service.analyze_hot_topics(request)
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"热点分析失败: {str(e)}")

@app.get("/api/hot-topic/{topic_id}", tags=["热点分析"])
async def get_topic_details(topic_id: str):
    """
    获取话题详细信息
    
    参数：
    - topic_id: 话题ID
    
    返回：
    - 话题详情信息
    """
    try:
        result = hot_topic_service.get_topic_details(topic_id)
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"获取话题详情失败: {str(e)}")

@app.post("/api/hot-topic/refresh", tags=["热点分析"])
async def refresh_topics():
    """
    刷新热点话题数据
    
    从外部数据源获取最新热点数据
    """
    try:
        hot_topic_service.refresh_topics()
        return {"message": "热点数据刷新任务已触发"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"刷新热点数据失败: {str(e)}")

# ==================== B站热点分析接口 ====================

@app.get("/api/bilibili/hot", response_model=BiliHotResponse, tags=["B站热点分析"])
async def get_bilibili_hot(hot_type: str = "hot", limit: int = 20):
    """
    获取B站热榜数据
    
    参数：
    - hot_type: 热榜类型：hot(热门榜)/week(周榜)/real(实时榜)
    - limit: 返回数量限制，最大50
    
    返回：
    - B站热榜数据
    """
    try:
        # 限制最大返回数量
        limit = min(limit, 50)
        result = await hot_topic_service.get_bilibili_hot(hot_type, limit)
        return result
    except Exception as e:
        print(f"[B站热榜] 获取热榜失败: {str(e)}")
        raise HTTPException(status_code=500, detail=f"获取B站热榜失败: {str(e)}")

# ==================== B站专栏发布接口 ====================

@app.post("/api/bilibili/publish", response_model=PublishArticleResponse, tags=["B站专栏发布"])
async def publish_article(request: PublishArticleRequest):
    """
    B站专栏发布接口

    使用 Playwright 自动化发布文章到 B站专栏。
    需要预先设置登录态（首次使用需运行 login_bilibili() 扫码登录）。

    参数：
    - title: 文章标题（最多40字）
    - content: 文章正文（HTML格式）
    - category: 专栏分类（默认"生活"）
    - tags: 标签列表（最多10个）
    - original: 原创声明（默认true）
    - ai_assisted: AI辅助创作声明（默认true）
    - headless: 是否无头模式（默认true）

    返回：
    - success: 是否发布成功
    - url: 专栏文章URL
    - article_id: 专栏文章ID（cv号）
    - message: 状态消息
    """
    try:
        from modules.bilibili.publisher import publish_article as do_publish
        result = await asyncio.to_thread(
            do_publish,
            title=request.title,
            content=request.content,
            category=request.category or "生活",
            tags=request.tags or [],
            original=request.original or True,
            ai_assisted=request.ai_assisted or True,
            headless=request.headless if request.headless is not None else True,
        )
        return PublishArticleResponse(
            success=result.success,
            url=result.url,
            article_id=result.article_id,
            message=result.message,
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"发布失败: {str(e)}")


@app.post("/api/bilibili/login", tags=["B站专栏发布"])
async def bilibili_login():
    """
    触发 B站扫码登录（首次使用）。

    注意：此接口会打开浏览器窗口，需要人工扫码。
    如果在服务器环境运行，需要在有GUI的环境下执行。
    """
    try:
        from modules.bilibili.publisher import login_bilibili
        import threading
        thread = threading.Thread(target=login_bilibili, daemon=True)
        thread.start()
        return {"message": "请在浏览器中扫码登录，登录完成后登录态将自动保存"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"登录失败: {str(e)}")


# ==================== AI Agent 对话接口 ====================


@app.post("/api/agent/chat", tags=["AI Agent"])
async def agent_chat(request: AgentChatRequest):
    """Agent chat SSE streaming endpoint.

    Handles both new chat messages and post-tool continuations.
    The server detects the phase from conversation history — if the last
    message is a tool result, it enters continuation mode (text-only).
    """
    from services.agent_service import agent_service

    def generate():
        for event in agent_service.chat(
            article=request.article,
            message=request.message or "",
            history=request.history,
            skill_name=request.skill_name,
            api_key=request.api_key,
            base_url=request.base_url,
            model=request.model,
        ):
            yield f"data: {json.dumps(event, ensure_ascii=False)}\n\n"

    return StreamingResponse(
        generate(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "Access-Control-Allow-Origin": "*",
        },
    )


@app.get("/api/agent/skills", tags=["AI Agent"])
async def list_agent_skills():
    """Return all available agent skills."""
    from agent.skill_loader import list_skills
    return {"skills": list_skills()}


# ==================== 信息搜集接口 ====================

@app.post("/api/info/collect", response_model=CollectInfoResponse, tags=["信息搜集"])
async def collect_info(request: CollectInfoRequest):
    """
    信息搜集接口
    
    搜集话题相关的信息并进行处理过滤
    
    参数：
    - topic: 要搜集信息的话题
    - count: 搜集数量（默认10）
    - info_type: 信息类型（all/news/article/social）
    
    返回：
    - topic: 搜集信息的话题
    - collected_at: 搜集时间
    - info_list: 搜集到的信息列表
    - total_count: 信息总数量
    """
    try:
        result = info_collect_service.collect_info(request)
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"信息搜集失败: {str(e)}")

@app.post("/api/info/clean-cache", tags=["信息搜集"])
async def clean_cache():
    """
    清理缓存
    
    清理过期的搜索缓存，释放资源
    """
    try:
        info_collect_service.clean_cache()
        return {"message": "缓存清理任务已触发"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"清理缓存失败: {str(e)}")

# ==================== 服务启动 ====================

@app.on_event("startup")
async def startup_event():
    """服务启动时自动检查各知识库向量索引，若为空则全量构建"""
    if not config.EMBEDDING_ENABLED:
        print("[启动] Embedding 未启用，跳过向量索引初始化")
        return
    try:
        from shared.knowledge import get_vector_store, get_retriever
        store = get_vector_store()
        if not store.available:
            print("[启动] VectorStore 不可用，跳过索引初始化")
            return
        retriever = get_retriever()

        # 通用知识库
        gen_count = store.count(config.GENERAL_KB_COLLECTION)
        if gen_count == 0:
            print("[启动] 通用知识库向量索引为空，开始自动构建...")
            result = retriever.build_index()
            print(f"[启动] 通用知识库自动构建完成: {result}")
        else:
            print(f"[启动] 通用知识库向量索引已有 {gen_count} 条，跳过自动构建")

        # 领域知识库（注册表驱动）
        for kb_name, kb in config.get_enabled_domain_kbs().items():
            count = store.count(kb["collection"])
            if count == 0:
                print(f"[启动] {kb['label']}知识库向量索引为空，开始自动构建...")
                result = retriever.build_domain_index(kb_name)
                print(f"[启动] {kb['label']}知识库自动构建完成: {result}")
            else:
                print(f"[启动] {kb['label']}知识库向量索引已有 {count} 条，跳过自动构建")
    except Exception as e:
        print(f"[启动] 向量索引初始化失败 (非致命): {e}")


if __name__ == "__main__":
    import uvicorn
    print(f"启动撰稿人AI服务...")
    print(f"服务地址: http://{config.HOST}:{config.PORT}")
    print(f"API文档: http://{config.HOST}:{config.PORT}/docs")

    uvicorn.run(
        app,
        host=config.HOST,
        port=config.PORT,
        timeout_keep_alive=60
    )