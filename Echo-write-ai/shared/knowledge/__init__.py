"""
知识库模块 — 为 AI 撰稿提供风格参考和事实素材（注册表驱动）

Phase 2: jieba + Jaccard 关键词检索（retriever 路径B）
Phase 3: SiliconFlow embedding + ChromaDB 向量检索（retriever 路径A，优先）
Phase 4: 召回 + 重排 — embedding 粗筛 + cross-encoder 精排（reranker）

知识库架构:
  - general: 通用库（风格锚点，始终检索）
  - domain:  领域库（注册表驱动，按需触发）

- retriever: 双路径检索器（向量优先，关键词回退）+ 两阶段重排
- embedder: Embedding 服务，文本 → 向量
- vector_store: ChromaDB 向量存储
- reranker: Cross-encoder 重排序服务
- prompt_builder: 将召回文章注入 prompt，作为风格锚点
"""
from .retriever import KnowledgeRetriever, get_retriever
from .prompt_builder import build_prompt_with_knowledge, build_hot_prompt_with_knowledge
from .embedder import EmbeddingService, get_embedder
from .vector_store import VectorStore, get_vector_store
from .reranker import RerankerService, get_reranker

__all__ = [
    "KnowledgeRetriever",
    "get_retriever",
    "build_prompt_with_knowledge",
    "build_hot_prompt_with_knowledge",
    "EmbeddingService",
    "get_embedder",
    "VectorStore",
    "get_vector_store",
    "RerankerService",
    "get_reranker",
]
