"""
ChromaDB 向量存储 — 持久化 embedding 向量并提供语义检索

多集合架构（动态注册）:
  - knowledge_articles: 通用知识库（风格参考），始终存在
  - 领域库集合: 由 config.DOMAIN_KNOWLEDGE_BASES 注册表驱动
"""
import os
from config import config


class VectorStore:
    """ChromaDB 向量存储封装，支持动态多集合"""

    def __init__(self):
        self._client = None
        self._collections = {}
        self._available = False
        self._init()

    def _init(self):
        try:
            import chromadb
            os.makedirs(config.CHROMA_DATA_PATH, exist_ok=True)
            self._client = chromadb.PersistentClient(path=config.CHROMA_DATA_PATH)

            # 通用库集合始终存在
            self._ensure_collection(config.GENERAL_KB_COLLECTION)

            # 领域库集合由注册表驱动
            for name, kb in config.get_enabled_domain_kbs().items():
                self._ensure_collection(kb["collection"])

            self._available = True
            parts = ", ".join(f"{n}={c.count()}" for n, c in self._collections.items())
            print(f"[VectorStore] ChromaDB 初始化成功, 路径={config.CHROMA_DATA_PATH}, {parts}")
        except ImportError:
            print("[VectorStore] chromadb 未安装, 向量检索不可用")
        except Exception as e:
            print(f"[VectorStore] 初始化失败: {e}")

    def _ensure_collection(self, name: str):
        """确保集合存在，已有则复用，没有则创建"""
        if name not in self._collections:
            self._collections[name] = self._client.get_or_create_collection(
                name=name,
                metadata={"hnsw:space": "cosine"}
            )

    @property
    def available(self) -> bool:
        return self._available

    def count(self, collection_name: str = "knowledge_articles") -> int:
        if not self._available:
            return 0
        col = self._collections.get(collection_name)
        return col.count() if col else 0

    def list_collections(self) -> list:
        """返回所有集合名及其文档数"""
        return [{"name": n, "count": c.count()} for n, c in self._collections.items()]

    def _build_doc_text(self, article: dict, fields: list = None) -> str:
        """构建用于向量化的文档文本（字段名列表驱动，不硬编码）"""
        if fields is None:
            fields = ["title", "tags", "excerpt"]
        parts = []
        for f in fields:
            val = article.get(f, "")
            if val:
                parts.append(str(val))
        return "\n".join(parts)

    def add_articles(self, articles: list, embeddings: list,
                     collection_name: str = "knowledge_articles",
                     text_fields: list = None):
        """批量添加文章向量到指定集合"""
        if not self._available or not articles:
            return

        self._ensure_collection(collection_name)
        col = self._collections.get(collection_name)
        if not col:
            print(f"[VectorStore] 集合 {collection_name} 不存在")
            return

        ids = []
        docs = []
        metas = []
        valid_embeddings = []

        for i, (article, emb) in enumerate(zip(articles, embeddings)):
            if not emb:
                continue
            aid = str(article.get("id", ""))
            if not aid:
                continue
            ids.append(aid)
            docs.append(self._build_doc_text(article, text_fields))
            # 元数据：通用字段 + 动态提取额外字段
            meta = {
                "db_id": aid,
                "title": article.get("title", ""),
                "quality": article.get("quality", 3),
            }
            for f in ["category", "author", "entity_type", "entity_name", "tags"]:
                val = article.get(f, "")
                if val:
                    meta[f] = val
            metas.append(meta)
            valid_embeddings.append(emb)

        if not ids:
            return

        try:
            col.upsert(ids=ids, embeddings=valid_embeddings,
                       documents=docs, metadatas=metas)
            print(f"[VectorStore] {collection_name}: 已索引 {len(ids)} 篇 (跳过 {len(articles) - len(ids)} 篇)")
        except Exception as e:
            print(f"[VectorStore] add_articles({collection_name}) 失败: {e}")

    def search(self, query_embedding: list, top_k: int = 5,
               collection_name: str = "knowledge_articles") -> list:
        """语义检索指定集合"""
        if not self._available or not query_embedding:
            return []

        col = self._collections.get(collection_name)
        if not col:
            return []

        try:
            n = min(top_k, col.count())
            if n == 0:
                return []
            results = col.query(
                query_embeddings=[query_embedding],
                n_results=n,
                include=["metadatas", "documents", "distances"]
            )
            items = []
            ids = results.get("ids", [[]])[0]
            metas = results.get("metadatas", [[]])[0]
            distances = results.get("distances", [[]])[0]

            for i, aid in enumerate(ids):
                dist = distances[i] if i < len(distances) else 1.0
                similarity = round(1.0 - dist / 2.0, 4)
                meta = metas[i] if i < len(metas) else {}
                item = {
                    "db_id": int(meta.get("db_id", 0)),
                    "title": meta.get("title", ""),
                    "similarity": similarity,
                }
                # 透传所有元数据
                for k, v in meta.items():
                    if k not in item:
                        item[k] = v
                items.append(item)
            return items
        except Exception as e:
            print(f"[VectorStore] search({collection_name}) 失败: {e}")
            return []

    def delete_by_ids(self, ids: list, collection_name: str = "knowledge_articles"):
        if not self._available or not ids:
            return
        col = self._collections.get(collection_name)
        if col:
            try:
                col.delete(ids=[str(i) for i in ids])
            except Exception as e:
                print(f"[VectorStore] delete({collection_name}) 失败: {e}")

    def clear(self, collection_name: str = "knowledge_articles"):
        """清空并重建指定集合"""
        if not self._available:
            return
        try:
            self._client.delete_collection(collection_name)
            self._collections[collection_name] = self._client.get_or_create_collection(
                name=collection_name,
                metadata={"hnsw:space": "cosine"}
            )
            print(f"[VectorStore] 集合 {collection_name} 已清空并重建")
        except Exception as e:
            print(f"[VectorStore] clear({collection_name}) 失败: {e}")


_vector_store_instance = None


def get_vector_store() -> VectorStore:
    global _vector_store_instance
    if _vector_store_instance is None:
        _vector_store_instance = VectorStore()
    return _vector_store_instance
