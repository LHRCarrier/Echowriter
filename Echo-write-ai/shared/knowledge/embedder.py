"""
Embedding 服务 — 调用 SiliconFlow embedding API 将文本向量化

使用 OpenAI 兼容的 /embeddings 端点，复用现有的 OPENAI_API_KEY 和 OPENAI_BASE_URL。
"""
import time
import requests
from config import config


class EmbeddingService:
    """文本向量化服务"""

    def __init__(self):
        self._enabled = config.EMBEDDING_ENABLED
        self._dim = None  # 首次调用后确定

    @property
    def enabled(self) -> bool:
        return self._enabled

    def _call_api(self, texts: list) -> list:
        """调用 embedding API，返回向量列表"""
        base = config.OPENAI_BASE_URL.rstrip("/")
        if not base.endswith("/v1"):
            base += "/v1"
        url = f"{base}/embeddings"
        headers = {
            "Authorization": f"Bearer {config.OPENAI_API_KEY}",
            "Content-Type": "application/json"
        }
        body = {
            "model": config.EMBEDDING_MODEL,
            "input": texts
        }
        resp = requests.post(url, json=body, headers=headers, timeout=30)
        resp.raise_for_status()
        data = resp.json()
        # 按 index 排序保证顺序
        items = sorted(data["data"], key=lambda x: x["index"])
        return [item["embedding"] for item in items]

    def embed(self, text: str) -> list:
        """将单个文本转为向量"""
        if not text or not text.strip():
            return []
        try:
            results = self._call_api([text])
            vec = results[0]
            self._dim = len(vec)
            return vec
        except Exception as e:
            print(f"[EmbeddingService] embed 失败: {e}")
            return []

    def embed_batch(self, texts: list, batch_size: int = 16) -> list:
        """批量向量化，自动分批"""
        vectors = []
        for i in range(0, len(texts), batch_size):
            batch = texts[i:i + batch_size]
            # 过滤空文本
            valid_indices = [j for j, t in enumerate(batch) if t and t.strip()]
            valid_texts = [batch[j] for j in valid_indices]

            if not valid_texts:
                for _ in batch:
                    vectors.append([])
                continue

            try:
                results = self._call_api(valid_texts)
                # 重新映射回原始位置
                idx = 0
                batch_vecs = []
                for j in range(len(batch)):
                    if j in valid_indices:
                        vec = results[idx]
                        self._dim = len(vec)
                        batch_vecs.append(vec)
                        idx += 1
                    else:
                        batch_vecs.append([])
                vectors.extend(batch_vecs)
                if i + batch_size < len(texts):
                    time.sleep(0.2)  # 限速
            except Exception as e:
                print(f"[EmbeddingService] batch embed 失败 (offset={i}): {e}")
                for _ in batch:
                    vectors.append([])
        return vectors

    def test_connection(self) -> bool:
        """测试 embedding API 连通性"""
        try:
            vec = self.embed("测试")
            return len(vec) > 0
        except Exception:
            return False


_embedder_instance = None


def get_embedder() -> EmbeddingService:
    global _embedder_instance
    if _embedder_instance is None:
        _embedder_instance = EmbeddingService()
    return _embedder_instance
