"""
重排序服务 — 调用 SiliconFlow rerank API 进行 Cross-encoder 精排

Phase 4: 召回 + 重排
  Bi-encoder (embedding) 粗筛 top N → Cross-encoder (reranker) 精排 → top K

Cross-encoder 将 query 和 document 拼接后一起过 transformer，
全层 token 级交互，精度远高于 bi-encoder 的余弦相似度。
代价是每对 (query, doc) 都要实时推理，因此只用于小候选集精排。
"""
import requests
from config import config


class RerankerService:
    """Cross-encoder 重排序服务"""

    def __init__(self):
        self._enabled = config.RERANK_ENABLED

    @property
    def enabled(self) -> bool:
        return self._enabled

    def rerank(self, query: str, documents: list, top_n: int = None) -> list:
        """
        重排序文档列表

        返回:
            [{"index": 原始索引, "score": 相关度分数}, ...] 按分数降序
        失败时返回空列表，调用方应回退到原始排序
        """
        if not query or not documents:
            return []

        if top_n is None:
            top_n = config.RERANK_FINAL_TOP_K

        try:
            base = config.OPENAI_BASE_URL.rstrip("/")
            if not base.endswith("/v1"):
                base += "/v1"
            url = f"{base}/rerank"
            headers = {
                "Authorization": f"Bearer {config.OPENAI_API_KEY}",
                "Content-Type": "application/json",
            }
            body = {
                "model": config.RERANK_MODEL,
                "query": query,
                "documents": documents,
                "top_n": min(top_n, len(documents)),
            }
            resp = requests.post(url, json=body, headers=headers, timeout=30)
            resp.raise_for_status()
            data = resp.json()

            results = data.get("results", [])
            return [
                {"index": r["index"], "score": round(r["relevance_score"], 4)}
                for r in results
            ]
        except Exception as e:
            print(f"[RerankerService] rerank 失败: {e}")
            return []

    def test_connection(self) -> bool:
        """测试 rerank API 连通性"""
        try:
            results = self.rerank("测试连通性", ["测试文档A", "测试文档B"], top_n=1)
            return len(results) > 0
        except Exception:
            return False


_reranker_instance = None


def get_reranker() -> RerankerService:
    global _reranker_instance
    if _reranker_instance is None:
        _reranker_instance = RerankerService()
    return _reranker_instance
