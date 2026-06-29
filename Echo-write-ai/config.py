"""
AI服务配置文件
负责加载环境变量和配置参数
"""
import os
from pathlib import Path

# 在加载任何其他模块之前清除代理环境变量
for proxy_key in ['HTTP_PROXY', 'HTTPS_PROXY', 'http_proxy', 'https_proxy', 'ALL_PROXY', 'all_proxy']:
    os.environ.pop(proxy_key, None)

from dotenv import load_dotenv

# 尝试加载.env文件
env_path = Path(__file__).parent / ".env"
load_dotenv(env_path)
print(f"[配置] 正在从 {env_path} 加载环境变量...")


def _parse_kb_keywords(env_key: str, default: str) -> list:
    """解析逗号分隔的关键词列表"""
    return [kw.strip() for kw in os.getenv(env_key, default).split(",") if kw.strip()]


class Config:
    """服务配置类"""

    # AI模型配置
    OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")
    OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-3.5-turbo")
    OPENAI_BASE_URL = os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1")

    # UApiPro 配置
    UAPIPRO_API_KEY = os.getenv("UAPIPRO_API_KEY", "")
    UAPIPRO_BASE_URL = os.getenv("UAPIPRO_BASE_URL", "https://api.uapipro.com")

    # 服务配置
    HOST = os.getenv("HOST", "0.0.0.0")
    PORT = int(os.getenv("PORT", 8001))

    # 请求配置
    TIMEOUT = 60
    MAX_RETRIES = 3

    # MySQL 配置（知识库直读）
    MYSQL_HOST = os.getenv("MYSQL_HOST", "localhost")
    MYSQL_PORT = int(os.getenv("MYSQL_PORT", 3305))
    MYSQL_USER = os.getenv("MYSQL_USER", "root")
    MYSQL_PASSWORD = os.getenv("MYSQL_PASSWORD", "root")
    MYSQL_DATABASE = os.getenv("MYSQL_DATABASE", "echo_write")

    # 知识库检索配置
    KNOWLEDGE_TOP_K = int(os.getenv("KNOWLEDGE_TOP_K", 3))
    KNOWLEDGE_MIN_SIMILARITY = float(os.getenv("KNOWLEDGE_MIN_SIMILARITY", 0.03))
    GENERAL_MIN_SCORE = float(os.getenv("GENERAL_MIN_SCORE", 0.05))
    GENERAL_STYLE_MIN_SCORE = float(os.getenv("GENERAL_STYLE_MIN_SCORE", 0.07))

    # Embedding 向量检索配置
    EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", "BAAI/bge-m3")
    CHROMA_DATA_PATH = os.getenv("CHROMA_DATA_PATH",
                                 str(Path(__file__).parent / "chroma_data"))
    EMBEDDING_ENABLED = os.getenv("EMBEDDING_ENABLED", "true").lower() == "true"

    # Rerank 重排序配置 (Phase 4: 召回 + 重排)
    RERANK_ENABLED = os.getenv("RERANK_ENABLED", "true").lower() == "true"
    RERANK_MODEL = os.getenv("RERANK_MODEL", "BAAI/bge-reranker-v2-m3")
    RERANK_COARSE_TOP_N = int(os.getenv("RERANK_COARSE_TOP_N", 20))
    RERANK_FINAL_TOP_K = int(os.getenv("RERANK_FINAL_TOP_K", 3))
    RERANK_AUTO_THRESHOLD = int(os.getenv("RERANK_AUTO_THRESHOLD", 30))

    # ═══════════════════════════════════════════════════════════════
    # 通用知识库 (always-on style anchor, no topic detection needed)
    # ═══════════════════════════════════════════════════════════════
    GENERAL_KB_TABLE = "knowledge_article"
    GENERAL_KB_COLLECTION = "knowledge_articles"

    # ═══════════════════════════════════════════════════════════════
    # 领域知识库注册表
    # 加新库只需在这里加一段配置，不需要改任何业务代码。
    #
    # 每条配置的字段说明:
    #   label            — 中文名称 (日志/提示用)
    #   table            — MySQL 表名
    #   collection       — ChromaDB 集合名
    #   keywords         — 话题检测关键词列表 (topic 包含任一即触发)
    #   entity_fields    — 实体字段名列表 (用于实体 LIKE 增强检索)
    #   index_fields     — 参与向量索引和关键词匹配的字段
    #   prompt_label     — 注入 prompt 时的章节标题
    #   prompt_note      — 注入 prompt 时的使用说明
    #   max_chars        — 每篇注入 prompt 的最大字符数
    #   min_score        — 最低分数阈值 (低于此的匹配被过滤)
    #   min_keyword_sim  — 关键词路径最低 Jaccard 相似度
    #   enabled          — 是否启用
    # ═══════════════════════════════════════════════════════════════
    DOMAIN_KNOWLEDGE_BASES = {
        "genshin": {
            "label": "原神",
            "table": "genshin_knowledge",
            "collection": "genshin_knowledge",
            "keywords": _parse_kb_keywords("GENSHIN_KEYWORDS",
                "原神,Genshin,提瓦特,钟离,胡桃,甘雨,刻晴,雷电将军,温迪,公子,魈,"
                "莫娜,阿贝多,流浪者,妮露,艾尔海森,纳西妲,芙宁娜,枫原万叶,神里绫华,"
                "宵宫,八重神子,须弥,枫丹,璃月,蒙德,稻妻,至冬,愚人众,执行官,"
                "魔神任务,传说任务,世界任务,旅行者,派蒙,"
                "仆人,少女,木偶,博士,丑角,富人,队长,公鸡,散兵,"
                "西风骑士团,千岩军,教令院,深渊"),
            "entity_fields": ["entity_type", "entity_name"],
            "index_fields": ["title", "entity_name", "entity_type", "tags", "excerpt"],
            "prompt_label": "原神世界观参考",
            "prompt_note": (
                "以下是与写作主题可能相关的原神资料。使用时请注意：\n"
                "- **高度相关**：若资料内容与主题直接相关（同名角色、同一事件、同一地区），则严格遵循设定，自然融入叙事\n"
                "- **低度相关**：若资料只是背景设定或不同时期/地区的内容，**切勿强行挂钩**，可以忽略\n"
                "- **不要求**用上全部参考材料，宁缺毋滥"
            ),
            "max_chars": 600,
            "min_score": 0.05,
            "min_keyword_sim": 0.08,
            "enabled": os.getenv("GENSHIN_KB_ENABLED", "true").lower() == "true",
        },
        "marquez": {
            "label": "加西亚·马尔克斯",
            "table": "marquez_knowledge",
            "collection": "marquez_knowledge",
            "keywords": _parse_kb_keywords("MARQUEZ_KEYWORDS",
                "百年孤独,马尔克斯,加西亚马尔克斯,马孔多,布恩迪亚,拉美文学,魔幻现实主义,"
                "霍乱时期的爱情,枯枝败叶,没有人给他写信的上校,"
                "阿尔卡蒂奥,奥雷里亚诺,乌尔苏拉,梅尔基亚德斯,香蕉园,"
                "阿玛兰妲,丽贝卡,蕾梅黛丝,费尔南达,庇拉尔,赫里内勒多,佩特拉,"
                "梅梅,桑塔索菲亚,加斯通,蒙卡达,吉普赛人,里正,"
                "猪尾巴,失眠症,失忆,炼金术,四年大雨,升天,不伦之恋,"
                "狂欢节,大罢工,屠杀,铁路,钢琴,羊皮卷,溺死,处决,鬼魂,食土,发疯,"
                "修道院,美人儿,斗鸡,食土癖,香蕉公司,私生子,养殖业,预言,美人,"
                "冰块,磁铁,行刑队,陌生化,万物有灵,黄花雨,床单,鲜血报信,暴雨,洪水,"
                "飓风,蚂蚁,大屠杀"),
            "entity_fields": ["entity_type", "entity_name"],
            "index_fields": ["title", "entity_name", "entity_type", "tags", "excerpt"],
            "prompt_label": "马尔克斯作品参考",
            "prompt_note": (
                "以下是与写作主题相关的马尔克斯作品资料。使用时请注意：\n"
                "- **作品章节**：供风格参考，模仿其句式结构、语言节奏和魔幻现实主义叙事手法，**不要照搬情节和人物**\n"
                "- **书评分析**：供分析方法参考，学习其中的论述框架和分析视角，**不要模仿书评的行文风格**\n"
                "- **不要求**用上全部参考材料，宁缺毋滥"
            ),
            "max_chars": 600,
            "max_chars_review": 1200,
            "min_score": 0.05,
            "min_keyword_sim": 0.08,
            "enabled": os.getenv("MARQUEZ_KB_ENABLED", "true").lower() == "true",
        },
    }

    @classmethod
    def get_enabled_domain_kbs(cls) -> dict:
        """返回所有已启用的领域知识库"""
        return {
            name: kb for name, kb in cls.DOMAIN_KNOWLEDGE_BASES.items()
            if kb.get("enabled", True)
        }

    @classmethod
    def print_config(cls):
        """打印当前配置（用于调试）"""
        print(f"[配置] OPENAI_API_KEY: {'已设置 (长度: ' + str(len(cls.OPENAI_API_KEY)) + ')' if cls.OPENAI_API_KEY else '未设置'}")
        print(f"[配置] OPENAI_MODEL: {cls.OPENAI_MODEL}")
        print(f"[配置] OPENAI_BASE_URL: {cls.OPENAI_BASE_URL}")
        print(f"[配置] UAPIPRO_API_KEY: {'已设置 (长度: ' + str(len(cls.UAPIPRO_API_KEY)) + ')' if cls.UAPIPRO_API_KEY else '未设置'}")
        print(f"[配置] UAPIPRO_BASE_URL: {cls.UAPIPRO_BASE_URL}")
        print(f"[配置] HOST: {cls.HOST}, PORT: {cls.PORT}")
        print(f"[配置] HTTP_PROXY: {os.environ.get('HTTP_PROXY', '未设置')}")
        print(f"[配置] HTTPS_PROXY: {os.environ.get('HTTPS_PROXY', '未设置')}")
        print(f"[配置] EMBEDDING_MODEL: {cls.EMBEDDING_MODEL}")
        print(f"[配置] EMBEDDING_ENABLED: {cls.EMBEDDING_ENABLED}")
        print(f"[配置] CHROMA_DATA_PATH: {cls.CHROMA_DATA_PATH}")
        print(f"[配置] RERANK_ENABLED: {cls.RERANK_ENABLED}, MODEL: {cls.RERANK_MODEL}")
        print(f"[配置] RERANK: coarse={cls.RERANK_COARSE_TOP_N} final={cls.RERANK_FINAL_TOP_K} threshold={cls.RERANK_AUTO_THRESHOLD}")
        print(f"[配置] 领域知识库: {list(cls.get_enabled_domain_kbs().keys())}")


config = Config()

# 启动时打印配置信息
config.print_config()
