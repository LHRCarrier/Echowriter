"""
知识库检索器 — 多知识库架构（注册表驱动）

双路径检索（每个库独立）:
  路径A（向量）: SiliconFlow embedding + ChromaDB — 语义匹配，优先使用
  路径B（关键词）: jieba 分词 + Jaccard 相似度 — 向量不可用时回退

知识库架构:
  - general: 通用知识库（风格锚点），始终检索，不需要话题检测
  - domain:  领域知识库（注册表驱动），仅当 topic 命中关键词时触发
"""
import re
from typing import List, Dict, Optional
import jieba
import pymysql
from config import config


class KnowledgeRetriever:
    """从 MySQL 知识库中检索与 topic 相关的文章，支持动态领域知识库注册表"""

    def __init__(self):
        self._conn = None
        self._embedder = None
        self._vector_store = None
        self._reranker = None

    # ── 懒加载 ──

    @property
    def conn(self):
        if self._conn is not None:
            try:
                self._conn.ping(reconnect=True)
            except Exception:
                self._conn = None
        if self._conn is None:
            try:
                self._conn = pymysql.connect(
                    host=config.MYSQL_HOST,
                    port=config.MYSQL_PORT,
                    user=config.MYSQL_USER,
                    password=config.MYSQL_PASSWORD,
                    database=config.MYSQL_DATABASE,
                    charset="utf8mb4",
                    connect_timeout=5,
                )
                print(f"[KnowledgeRetriever] MySQL 连接成功: {config.MYSQL_HOST}:{config.MYSQL_PORT}")
            except Exception as e:
                print(f"[KnowledgeRetriever] MySQL 连接失败: {e}")
                self._conn = None
                raise
        return self._conn

    @property
    def embedder(self):
        if self._embedder is None:
            try:
                from .embedder import get_embedder
                self._embedder = get_embedder()
            except Exception as e:
                import traceback
                print(f"[KnowledgeRetriever] EmbeddingService 初始化失败: {e}")
                traceback.print_exc()
                self._embedder = False
        return self._embedder if self._embedder is not False else None

    @property
    def vector_store(self):
        if self._vector_store is None:
            try:
                from .vector_store import get_vector_store
                store = get_vector_store()
                if store.available:
                    self._vector_store = store
                else:
                    self._vector_store = False
            except Exception as e:
                import traceback
                print(f"[KnowledgeRetriever] VectorStore 初始化失败: {e}")
                traceback.print_exc()
                self._vector_store = False
        return self._vector_store if self._vector_store is not False else None

    @property
    def reranker(self):
        if self._reranker is None:
            try:
                from .reranker import get_reranker
                r = get_reranker()
                self._reranker = r if r.enabled else False
            except Exception as e:
                print(f"[KnowledgeRetriever] RerankerService 初始化失败: {e}")
                self._reranker = False
        return self._reranker if self._reranker is not False else None

    @property
    def use_vector(self) -> bool:
        return config.EMBEDDING_ENABLED and self.embedder is not None and self.vector_store is not None

    # ═══════════════════════════════════════════════════════════════
    # 领域知识库话题检测
    # ═══════════════════════════════════════════════════════════════

    def _detect_domain_kbs(self, topic: str) -> List[str]:
        """检测 topic 命中了哪些领域知识库，返回 KB 名称列表"""
        matched = []
        topic_lower = topic.lower()
        for name, kb in config.get_enabled_domain_kbs().items():
            for kw in kb.get("keywords", []):
                if kw.strip().lower() in topic_lower:
                    matched.append(name)
                    break
        return matched

    # ═══════════════════════════════════════════════════════════════
    # 通用工具
    # ═══════════════════════════════════════════════════════════════

    def _tokenize(self, text: str) -> set:
        words = jieba.lcut(text)
        return {w.strip().lower() for w in words
                if len(w.strip()) >= 2 and not w.strip().isdigit()}

    def _jaccard_similarity(self, set1: set, set2: set) -> float:
        if not set1 or not set2:
            return 0.0
        intersection = len(set1 & set2)
        union = len(set1 | set2)
        return intersection / union if union > 0 else 0.0

    # ═══════════════════════════════════════════════════════════════
    # 通用知识库 (general KB) — 始终检索，作为风格锚点
    # ═══════════════════════════════════════════════════════════════

    def _load_general_articles(self, category: Optional[str] = None) -> List[Dict]:
        try:
            if category:
                sql = f"SELECT id, title, excerpt, category, tags, content, quality, author FROM {config.GENERAL_KB_TABLE} WHERE status = 1 AND category = %s"
                with self.conn.cursor(pymysql.cursors.DictCursor) as cursor:
                    cursor.execute(sql, (category,))
                    return cursor.fetchall()
            else:
                sql = f"SELECT id, title, excerpt, category, tags, content, quality, author FROM {config.GENERAL_KB_TABLE} WHERE status = 1"
                with self.conn.cursor(pymysql.cursors.DictCursor) as cursor:
                    cursor.execute(sql)
                    return cursor.fetchall()
        except Exception as e:
            print(f"[KnowledgeRetriever] 加载通用文章失败: {e}")
            return []

    def _load_general_by_ids(self, ids: list, placeholders: str) -> List[Dict]:
        try:
            sql = f"SELECT id, title, excerpt, category, tags, content, quality, author FROM {config.GENERAL_KB_TABLE} WHERE id IN ({placeholders})"
            with self.conn.cursor(pymysql.cursors.DictCursor) as cursor:
                cursor.execute(sql, ids)
                return cursor.fetchall()
        except Exception as e:
            print(f"[KnowledgeRetriever] 按ID加载通用文章失败: {e}")
            return []

    def _retrieve_general_vector(self, topic: str, category: Optional[str],
                                 top_k: int) -> List[Dict]:
        store = self.vector_store
        emb = self.embedder
        if not store or not emb:
            return []

        query_vec = emb.embed(topic)
        if not query_vec:
            print("[KnowledgeRetriever] topic 向量化失败，回退关键词")
            return []

        fetch_k = top_k * 3 if category else top_k
        hits = store.search(query_vec, top_k=fetch_k, collection_name=config.GENERAL_KB_COLLECTION)

        if category:
            hits = [h for h in hits if h.get("category") == category]

        hits = hits[:top_k]

        if not hits:
            return []

        db_ids = [h["db_id"] for h in hits]
        placeholders = ",".join(["%s"] * len(db_ids))
        articles = self._load_general_by_ids(db_ids, placeholders)

        article_map = {a["id"]: a for a in articles}
        results = []
        for h in hits:
            a = article_map.get(h["db_id"])
            if a:
                a["score"] = h["similarity"]
                a["_source"] = "vector"
                results.append(a)
        return results

    def _retrieve_general_keyword(self, topic: str, category: Optional[str],
                                  top_k: int) -> List[Dict]:
        topic_tokens = self._tokenize(topic)
        if not topic_tokens:
            return []

        articles = self._load_general_articles(category)
        min_sim = config.KNOWLEDGE_MIN_SIMILARITY

        scored = []
        for article in articles:
            index_text = f"{article.get('title', '')} {article.get('tags', '')} {article.get('excerpt', '')}"
            article_tokens = self._tokenize(index_text)
            sim = self._jaccard_similarity(topic_tokens, article_tokens)
            if sim >= min_sim:
                article["score"] = round(sim, 4)
                scored.append(article)

        scored.sort(key=lambda x: (x["score"] * 0.7 + x.get("quality", 3) / 5 * 0.3), reverse=True)
        return scored[:top_k]

    # ═══════════════════════════════════════════════════════════════
    # 领域知识库 (domain KB) — 注册表驱动，通用检索
    # ═══════════════════════════════════════════════════════════════

    def _get_kb_config(self, kb_name: str) -> dict:
        return config.DOMAIN_KNOWLEDGE_BASES.get(kb_name, {})

    def _load_domain_articles(self, kb_name: str) -> List[Dict]:
        kb = self._get_kb_config(kb_name)
        if not kb:
            return []
        try:
            sql = f"SELECT * FROM {kb['table']} WHERE status = 1"
            with self.conn.cursor(pymysql.cursors.DictCursor) as cursor:
                cursor.execute(sql)
                return cursor.fetchall()
        except Exception as e:
            print(f"[KnowledgeRetriever] 加载{kb.get('label', kb_name)}文章失败: {e}")
            return []

    def _load_domain_by_ids(self, kb_name: str, ids: list, placeholders: str) -> List[Dict]:
        kb = self._get_kb_config(kb_name)
        if not kb:
            return []
        try:
            sql = f"SELECT * FROM {kb['table']} WHERE id IN ({placeholders})"
            with self.conn.cursor(pymysql.cursors.DictCursor) as cursor:
                cursor.execute(sql, ids)
                return cursor.fetchall()
        except Exception as e:
            print(f"[KnowledgeRetriever] 按ID加载{kb.get('label', kb_name)}文章失败: {e}")
            return []

    def _retrieve_domain_vector(self, kb_name: str, topic: str, top_k: int) -> List[Dict]:
        """通用领域库向量检索"""
        kb = self._get_kb_config(kb_name)
        store = self.vector_store
        emb = self.embedder
        if not store or not emb:
            return []

        query_vec = emb.embed(topic)
        if not query_vec:
            return []

        collection = kb["collection"]
        hits = store.search(query_vec, top_k=top_k, collection_name=collection)
        if not hits:
            return []

        db_ids = [h["db_id"] for h in hits]
        placeholders = ",".join(["%s"] * len(db_ids))
        articles = self._load_domain_by_ids(kb_name, db_ids, placeholders)

        article_map = {a["id"]: a for a in articles}
        results = []
        for h in hits:
            a = article_map.get(h["db_id"])
            if a:
                a["score"] = h["similarity"]
                a["_source"] = "vector"
                results.append(a)
        return results

    def _retrieve_domain_keyword(self, kb_name: str, topic: str, top_k: int) -> List[Dict]:
        """通用领域库关键词检索"""
        kb = self._get_kb_config(kb_name)
        topic_tokens = self._tokenize(topic)
        if not topic_tokens:
            return []

        articles = self._load_domain_articles(kb_name)
        min_sim = kb.get("min_keyword_sim", config.KNOWLEDGE_MIN_SIMILARITY)

        index_fields = kb.get("index_fields", ["title", "tags", "excerpt"])

        scored = []
        for article in articles:
            index_text = " ".join(str(article.get(f, "")) for f in index_fields if article.get(f))
            article_tokens = self._tokenize(index_text)
            sim = self._jaccard_similarity(topic_tokens, article_tokens)
            if sim >= min_sim:
                article["score"] = round(sim, 4)
                scored.append(article)

        scored.sort(key=lambda x: (x["score"] * 0.7 + x.get("quality", 3) / 5 * 0.3), reverse=True)
        return scored[:top_k]

    def _retrieve_domain_by_entity(self, kb_name: str, topic: str, max_results: int = 8) -> List[Dict]:
        """
        通用实体增强检索 — entity_fields 驱动的 LIKE 搜索。
        仅对配置了 entity_fields 的知识库生效。
        """
        kb = self._get_kb_config(kb_name)
        entity_fields = kb.get("entity_fields", [])
        if not entity_fields:
            return []

        raw_tokens = [w.strip() for w in jieba.lcut(topic) if 2 <= len(w.strip()) <= 10]
        if not raw_tokens:
            return []

        tokens = sorted(set(raw_tokens), key=len, reverse=True)[:8]
        # 过滤掉长度 < 2 或纯数字的 token
        tokens = [t for t in tokens if not t.isdigit()]

        # 搜索字段 = entity_fields + title + tags
        search_fields = list(entity_fields) + ["title", "tags"]

        scored = {}
        try:
            with self.conn.cursor(pymysql.cursors.DictCursor) as cursor:
                for token in tokens:
                    like = f"%{token}%"
                    conditions = " OR ".join(f"{f} LIKE %s" for f in search_fields)
                    sql = f"""
                        SELECT * FROM {kb['table']}
                        WHERE status = 1 AND ({conditions})
                    """
                    params = [like] * len(search_fields)
                    cursor.execute(sql, params)
                    for row in cursor.fetchall():
                        aid = row["id"]

                        # 动态评分: 基础分 + 字段匹配加分
                        score = 0.55
                        match_count = 0
                        primary_field = entity_fields[0] if entity_fields else "title"
                        for f in entity_fields:
                            val = row.get(f, "") or ""
                            if token in val:
                                score += 0.12  # entity_fields 权重最高
                                match_count += 1
                        if token in (row.get("title", "") or ""):
                            score += 0.05
                            match_count += 1
                        if token in (row.get("tags", "") or ""):
                            score += 0.03
                            match_count += 1
                        if len(token) > 3:
                            score += (len(token) - 3) * 0.008
                        score += min(match_count - 1, 3) * 0.02

                        score = round(min(score, 0.82), 4)

                        if aid not in scored or score > scored[aid]["score"]:
                            row["score"] = score
                            row["_source"] = "entity_match"
                            row["_match_token"] = token
                            scored[aid] = row
        except Exception as e:
            print(f"[KnowledgeRetriever] {kb.get('label', kb_name)}实体增强SQL异常: {e}")
            return []

        results = sorted(scored.values(), key=lambda x: x["score"], reverse=True)
        return results[:max_results]

    # ═══════════════════════════════════════════════════════════════
    # 重排序 (Phase 4: 召回 + 重排)
    # ═══════════════════════════════════════════════════════════════

    def _should_use_rerank(self, collection_name: str = "knowledge_articles") -> bool:
        if not config.RERANK_ENABLED:
            return False
        if not self.use_vector:
            return False
        if self.reranker is None:
            return False
        store = self.vector_store
        if not store:
            return False
        return store.count(collection_name) >= config.RERANK_AUTO_THRESHOLD

    def _build_rerank_doc(self, article: dict) -> str:
        parts = [
            article.get("title", ""),
            article.get("tags", ""),
        ]
        for f in ["entity_type", "entity_name", "category"]:
            val = article.get(f, "")
            if val:
                parts.append(f"[{val}]")
        excerpt = article.get("excerpt", "") or ""
        if excerpt:
            parts.append(excerpt[:800])
        return "\n".join(p for p in parts if p)

    def _apply_rerank(self, topic: str, articles: list, top_k: int) -> list:
        if len(articles) <= top_k:
            return articles

        try:
            docs = [self._build_rerank_doc(a) for a in articles]
            reranked = self.reranker.rerank(topic, docs, top_n=top_k)
            if not reranked:
                print("[KnowledgeRetriever] 重排返回空，使用原始排序截断")
                return articles[:top_k]

            results = []
            for r in reranked:
                idx = r["index"]
                if idx < len(articles):
                    article = articles[idx].copy()
                    article["score"] = r["score"]
                    article["_source"] = "vector+rerank"
                    results.append(article)

            if results:
                print(f"[KnowledgeRetriever] 重排完成: {len(articles)}篇 → {len(results)}篇, "
                      f"分数 {results[-1]['score']:.4f} ~ {results[0]['score']:.4f}")
            return results
        except Exception as e:
            print(f"[KnowledgeRetriever] 重排异常，回退原始排序: {e}")
            return articles[:top_k]

    # ═══════════════════════════════════════════════════════════════
    # 统一检索入口
    # ═══════════════════════════════════════════════════════════════

    def retrieve(self, topic: str, category: Optional[str] = None,
                 top_k: int = None) -> Dict[str, any]:
        """
        检索与 topic 相关的知识库文章（Phase 4: 召回 + 重排）

        返回格式:
          {
            "general": [...],       # 通用库文章（风格锚点）
            "domain": {              # 领域库文章（仅命中关键词的库）
              "kb_name": [...],
            },
            "_confidence": "high" | "medium" | "low" | "none",
            "_matched_kbs": [...]   # 命中的领域库名称列表
          }
        """
        if top_k is None:
            top_k = config.KNOWLEDGE_TOP_K

        result = {"general": [], "domain": {}, "_confidence": "none", "_matched_kbs": []}

        # ── 1. 检测命中的领域库 ──
        matched_kbs = self._detect_domain_kbs(topic)
        result["_matched_kbs"] = matched_kbs
        is_domain_topic = len(matched_kbs) > 0

        # ── 2. 通用知识库检索 ──
        # 话题命中领域库时，泛量召回候选，再用高分阈值筛选最多 3 篇风格锚点
        general_coarse_k = min(config.RERANK_COARSE_TOP_N, 10) if is_domain_topic else (
            config.RERANK_COARSE_TOP_N if self._should_use_rerank(config.GENERAL_KB_COLLECTION) else top_k
        )
        general_should_rerank = (
            False if is_domain_topic
            else self._should_use_rerank(config.GENERAL_KB_COLLECTION)
        )

        if self.use_vector:
            try:
                result["general"] = self._retrieve_general_vector(topic, category, general_coarse_k)
            except Exception as e:
                print(f"[KnowledgeRetriever] 通用向量检索异常，回退关键词: {e}")

        if not result["general"]:
            try:
                result["general"] = self._retrieve_general_keyword(topic, category, top_k)
                for a in result["general"]:
                    a["_source"] = "keyword"
                general_should_rerank = False
            except Exception as e:
                print(f"[KnowledgeRetriever] 通用关键词检索异常: {e}")

        # 截断/重排
        if general_should_rerank and len(result["general"]) > top_k:
            result["general"] = self._apply_rerank(topic, result["general"], config.RERANK_FINAL_TOP_K)

        # 过滤低分噪声
        if is_domain_topic:
            # 命中领域库时，通用库仅保留高分（>=10%）风格锚点，至多 3 篇
            result["general"] = [a for a in result["general"] if a.get("score", 0) >= config.GENERAL_STYLE_MIN_SCORE]
            result["general"] = sorted(result["general"], key=lambda a: a.get("score", 0), reverse=True)[:3]
        else:
            result["general"] = result["general"][:top_k]
            result["general"] = [a for a in result["general"] if a.get("score", 0) >= config.GENERAL_MIN_SCORE]

        # ── 3. 领域知识库检索（每个命中库独立检索）──
        for kb_name in matched_kbs:
            kb = self._get_kb_config(kb_name)
            if not kb:
                continue

            domain_articles = []
            kb_collection = kb["collection"]
            kb_top_k = top_k
            domain_should_rerank = self._should_use_rerank(kb_collection)
            coarse_k = config.RERANK_COARSE_TOP_N if domain_should_rerank else max(kb_top_k, 3)

            # 路径A: 向量检索
            if self.use_vector:
                try:
                    domain_articles = self._retrieve_domain_vector(kb_name, topic, coarse_k)
                except Exception as e:
                    print(f"[KnowledgeRetriever] {kb['label']}向量检索异常，回退关键词: {e}")

            # 路径B: 关键词检索（回退）
            if not domain_articles:
                try:
                    domain_articles = self._retrieve_domain_keyword(kb_name, topic, coarse_k)
                    for a in domain_articles:
                        a["_source"] = "keyword"
                    domain_should_rerank = False
                except Exception as e:
                    print(f"[KnowledgeRetriever] {kb['label']}关键词检索异常: {e}")

            # 重排序
            if domain_should_rerank and len(domain_articles) > kb_top_k:
                domain_articles = self._apply_rerank(topic, domain_articles, kb_top_k)
            elif len(domain_articles) > max(kb_top_k, 3):
                domain_articles = domain_articles[:max(kb_top_k, 3)]

            # 实体增强（仅配置了 entity_fields 的库）
            if kb.get("entity_fields"):
                try:
                    boosted = self._retrieve_domain_by_entity(kb_name, topic, max_results=5)
                    if boosted:
                        boosted_map = {a["id"]: a for a in boosted}
                        new_count = 0
                        override_count = 0
                        for i, a in enumerate(domain_articles):
                            if a["id"] in boosted_map:
                                b = boosted_map.pop(a["id"])
                                if b["score"] > a.get("score", 0):
                                    domain_articles[i] = b
                                    override_count += 1
                                    print(f"[KnowledgeRetriever] {kb['label']}实体增强覆盖: [{b.get(kb['entity_fields'][0], '')}] {b.get(kb['entity_fields'][1], '') if len(kb['entity_fields']) > 1 else ''}: {b.get('title', '')[:40]} (vec={a['score']:.4f} -> entity={b['score']:.4f})")
                        for a in boosted_map.values():
                            domain_articles.append(a)
                            new_count += 1
                            print(f"[KnowledgeRetriever] {kb['label']}实体增强新增: [{a.get(kb['entity_fields'][0], '')}] {a.get(kb['entity_fields'][1], '') if len(kb['entity_fields']) > 1 else ''}: {a.get('title', '')[:40]} (score={a['score']})")
                        domain_articles.sort(key=lambda a: a.get("score", 0), reverse=True)
                        if new_count or override_count:
                            print(f"[KnowledgeRetriever] {kb['label']}实体增强: +{new_count}篇, 覆盖{override_count}篇, 合并后共{len(domain_articles)}篇")
                except Exception as e:
                    print(f"[KnowledgeRetriever] {kb['label']}实体增强异常: {e}")

            # 过滤低分噪声
            min_score = kb.get("min_score", 0.05)
            domain_articles = [a for a in domain_articles if a.get("score", 0) >= min_score]

            # 截断
            max_results = max(kb_top_k, 5)
            if len(domain_articles) > max_results:
                domain_articles = domain_articles[:max_results]

            result["domain"][kb_name] = domain_articles

        # ── 4. 日志 ──
        gen_src = result["general"][0].get("_source", "none") if result["general"] else "none"
        domain_total = sum(len(v) for v in result["domain"].values())
        total = len(result["general"]) + domain_total
        print(f"[KnowledgeRetriever] 检索完成 [{gen_src}]: topic='{topic}', "
              f"通用={len(result['general'])}篇, 领域={dict((k, len(v)) for k, v in result['domain'].items())}, 共{total}篇")
        for a in result["general"]:
            print(f"  - [通用/{a.get('category', '')}] {a.get('title', '')[:40]}... "
                  f"score={a.get('score', 0)} src={a.get('_source', '')}")
        for kb_name, articles in result["domain"].items():
            kb = self._get_kb_config(kb_name)
            ef = kb.get("entity_fields", [])
            for a in articles:
                entity_info = ""
                if ef:
                    entity_info = "/".join(str(a.get(f, "")) for f in ef if a.get(f))
                    entity_info = f" [{entity_info}]"
                print(f"  - [{kb.get('label', kb_name)}{entity_info}] {a.get('title', '')[:40]}... "
                      f"score={a.get('score', 0)} src={a.get('_source', '')}")

        # ── 5. 置信度评估 ──
        # 通用库: 分数高度集中（range<0.08）= 没有真正相关的文章 = 噪声，弃用
        # 领域库: 同源素材分数天然接近，不做 range 检测；命中关键词 + 有结果 = 有效置信度
        domain_total = sum(len(v) for v in result["domain"].values())

        gen_scores = [a.get("score", 0) for a in result["general"]]
        if not gen_scores:
            gen_conf = "none"
        elif len(gen_scores) >= 2:
            score_range = max(gen_scores) - min(gen_scores)
            if score_range < 0.08:
                gen_conf = "low"
                print(f"[KnowledgeRetriever] 通用库置信度: LOW (分数集中 range={score_range:.4f}), "
                      f"弃用全部{len(result['general'])}篇通用库匹配")
                result["general"] = []
            elif max(gen_scores) > sum(gen_scores) / len(gen_scores) * 1.12:
                gen_conf = "high"
            else:
                gen_conf = "medium"
        else:
            gen_conf = "medium"

        # 综合置信度: 领域库有结果 ≥ medium，不因通用库 low/none 而降级
        if domain_total > 0:
            if gen_conf == "high":
                result["_confidence"] = "high"
            else:
                result["_confidence"] = "medium"
        else:
            result["_confidence"] = gen_conf

        print(f"[KnowledgeRetriever] 置信度评估: {result['_confidence']} "
              f"(通用={gen_conf}, 领域命中={domain_total}篇)")

        return result

    # ═══════════════════════════════════════════════════════════════
    # 索引管理
    # ═══════════════════════════════════════════════════════════════

    def build_index(self) -> dict:
        """从 MySQL 全量构建通用知识库向量索引"""
        store = self.vector_store
        emb = self.embedder
        if not store or not emb:
            return {"ok": False, "error": "向量存储或 embedding 服务不可用"}

        articles = self._load_general_articles()
        if not articles:
            return {"ok": False, "error": "知识库中没有启用的文章"}

        texts = []
        for a in articles:
            parts = [a.get("title", ""), a.get("tags", ""), a.get("excerpt", "") or ""]
            texts.append("\n".join(p for p in parts if p))

        print(f"[KnowledgeRetriever] 开始向量化 {len(texts)} 篇通用文章...")
        embeddings = emb.embed_batch(texts)

        valid = sum(1 for e in embeddings if e)
        if valid == 0:
            return {"ok": False, "error": "所有文章向量化失败"}

        store.clear(config.GENERAL_KB_COLLECTION)
        store.add_articles(articles, embeddings, collection_name=config.GENERAL_KB_COLLECTION)

        return {"ok": True, "total": len(articles), "indexed": valid}

    def index_one(self, article_id: int) -> bool:
        """索引单篇通用文章"""
        store = self.vector_store
        emb = self.embedder
        if not store or not emb:
            return False

        try:
            sql = f"SELECT id, title, excerpt, category, tags, content, quality, author FROM {config.GENERAL_KB_TABLE} WHERE id = %s"
            with self.conn.cursor(pymysql.cursors.DictCursor) as cursor:
                cursor.execute(sql, (article_id,))
                article = cursor.fetchone()
            if not article:
                return False

            parts = [article.get("title", ""), article.get("tags", ""), article.get("excerpt", "") or ""]
            text = "\n".join(p for p in parts if p)
            vec = emb.embed(text)
            if not vec:
                return False

            store.add_articles([article], [vec], collection_name=config.GENERAL_KB_COLLECTION)
            return True
        except Exception as e:
            print(f"[KnowledgeRetriever] index_one({article_id}) 失败: {e}")
            return False

    def build_domain_index(self, kb_name: str) -> dict:
        """从 MySQL 全量构建指定领域知识库的向量索引"""
        kb = self._get_kb_config(kb_name)
        if not kb:
            return {"ok": False, "error": f"未知的知识库: {kb_name}"}

        store = self.vector_store
        emb = self.embedder
        if not store or not emb:
            return {"ok": False, "error": "向量存储或 embedding 服务不可用"}

        articles = self._load_domain_articles(kb_name)
        if not articles:
            return {"ok": False, "error": f"{kb['label']}知识库中没有启用的文章"}

        index_fields = kb.get("index_fields", ["title", "tags", "excerpt"])
        texts = []
        for a in articles:
            parts = [str(a.get(f, "")) for f in index_fields if a.get(f)]
            texts.append("\n".join(parts))

        print(f"[KnowledgeRetriever] 开始向量化 {kb['label']} {len(texts)} 篇文章...")
        embeddings = emb.embed_batch(texts)

        valid = sum(1 for e in embeddings if e)
        if valid == 0:
            return {"ok": False, "error": "所有文章向量化失败"}

        store.clear(kb["collection"])
        store.add_articles(articles, embeddings, collection_name=kb["collection"],
                          text_fields=index_fields)

        return {"ok": True, "kb": kb_name, "label": kb["label"], "total": len(articles), "indexed": valid}

    def domain_index_one(self, kb_name: str, article_id: int) -> bool:
        """索引单篇领域文章"""
        kb = self._get_kb_config(kb_name)
        if not kb:
            return False

        store = self.vector_store
        emb = self.embedder
        if not store or not emb:
            return False

        try:
            sql = f"SELECT * FROM {kb['table']} WHERE id = %s"
            with self.conn.cursor(pymysql.cursors.DictCursor) as cursor:
                cursor.execute(sql, (article_id,))
                article = cursor.fetchone()
            if not article:
                return False

            index_fields = kb.get("index_fields", ["title", "tags", "excerpt"])
            parts = [str(article.get(f, "")) for f in index_fields if article.get(f)]
            text = "\n".join(parts)
            vec = emb.embed(text)
            if not vec:
                return False

            store.add_articles([article], [vec], collection_name=kb["collection"],
                             text_fields=index_fields)
            return True
        except Exception as e:
            print(f"[KnowledgeRetriever] domain_index_one({kb_name}, {article_id}) 失败: {e}")
            return False


_retriever_instance = None


def get_retriever() -> KnowledgeRetriever:
    global _retriever_instance
    if _retriever_instance is None:
        _retriever_instance = KnowledgeRetriever()
    return _retriever_instance
