"""
知识库 Prompt 构建器 — 多知识库架构（注册表驱动）

核心原则：
  - general（通用库）：作为"风格锚点"注入 prompt，AI 模仿语气、节奏、结构
  - domain（领域库）：由注册表驱动，提供事实素材 + 风格锚定，确保设定准确

通用库负责文字功底，领域库负责设定准确性。所有领域库由 config.DOMAIN_KNOWLEDGE_BASES 注册表统一管理。
"""
from typing import Dict, List, Optional
from config import config

# 每篇参考文章注入 prompt 的最大字符数
MAX_REF_CHARS = 800

# 风格红线 —— 禁止 AI 使用的套话
STYLE_RED_LINES = """## 风格红线（必须遵守）

禁止使用以下套话和写法：
- "在当今社会""随着时代的发展""众所周知""不可否认""综上所述"
- "首先...其次...再次...最后..." 式的机械化段落衔接
- 过于工整的对仗句和排比句（如"既是...也是...更是..."）
- "在一定程度上""某种意义上""大体而言" 等模糊限定词堆砌

鼓励的写法：
- 用具体数字代替"很多""最近""大量"
- 适度口语化和个人观点表达
- 长短句交替，避免一律长句或一律短句
- 开头可以用设问、反常识观点、具体场景切入，不要"随着...的发展"起笔"""


def _format_ref_articles(articles: List[Dict]) -> str:
    """将通用参考文章格式化为 prompt 可用的风格参考块"""
    if not articles:
        return ""

    blocks = []
    for i, a in enumerate(articles):
        content = a.get("content", "")
        display_content = content[:MAX_REF_CHARS]
        if len(content) > MAX_REF_CHARS:
            display_content += "\n...(后续内容省略)"

        blocks.append(f"""### 参考文章 {i + 1}：{a.get('title', '')}
分类：{a.get('category', '未知')} | 标签：{a.get('tags', '无')}

{display_content}""")

    header = f"""## 写作风格参考（共 {len(articles)} 篇）

以下范例仅供风格参考 —— 模仿其语言节奏、句式结构、语气态度即可，**不要照搬内容**。若某篇与写作主题无关，跳过即可。

---"""
    return header + "\n\n" + "\n\n---\n\n".join(blocks)


# entity_type → 使用指令映射（告诉 AI 不同素材类型的用法）
ENTITY_TYPE_USAGE = {
    "章节": "以下章节原文供**风格参考** — 仔细研究其句式结构、语言节奏、叙事手法、意象运用，在写作中自然地融入类似的文学质感。**不要照搬情节和人物。**",
    "短篇": "以下短篇小说供**风格参考** — 研究其叙事节奏、语言质感和结构安排。",
    "书评": "以下书评供**分析方法参考** — 学习其中的论述框架、分析视角和论证方式，以此为参考组织你自己的论述深度。**不要模仿书评的行文风格**，你写的是文章不是书评。",
    "论文": "以下论文供**学术视角参考** — 借鉴其理论框架和论证逻辑，但用通俗化的语言表达，不要堆砌术语。",
    "设定": "以下设定资料供**事实锚定** — 严格遵循其中的世界观、角色设定和事件时间线，确保行文准确。",
    "lore": "以下资料供**背景参考** — 严格遵循其中的世界观和设定，自然融入叙事，不要生硬科普。",
}

# 默认使用指令（未匹配到 entity_type 时）
_DEFAULT_USAGE = "以下资料供参考，若与主题直接相关则融入行文，不相关则跳过。"


def _format_domain_articles(articles: List[Dict], kb_config: dict) -> str:
    """
    将领域知识库文章格式化为 prompt 参考块（注册表驱动，entity_type 感知）

    按 entity_type 分组渲染，每组使用不同的使用指令：
      - "章节"/"短篇" → 风格参考（模仿）
      - "书评"/"论文" → 分析方法参考（理解，不模仿风格）
      - "lore"/"设定" → 事实锚定（严格遵循）
    """
    if not articles:
        return ""

    entity_fields = kb_config.get("entity_fields", [])
    kb_label = kb_config.get("label", "领域")
    prompt_label = kb_config.get("prompt_label", f"{kb_label}参考")

    # 按 entity_type 分组
    groups: Dict[str, List[Dict]] = {}
    for a in articles:
        et = a.get("entity_type", "通用")
        groups.setdefault(et, []).append(a)

    sections = []
    for entity_type, group in groups.items():
        max_chars = kb_config.get("max_chars", 600)
        # 书评/论文通常更长，给更多空间
        if entity_type in ("书评", "论文"):
            max_chars = kb_config.get("max_chars_review", 1200)

        usage = ENTITY_TYPE_USAGE.get(entity_type, _DEFAULT_USAGE)

        blocks = []
        for i, a in enumerate(group):
            content = a.get("content", "")
            display_content = content[:max_chars]
            if len(content) > max_chars:
                display_content += "\n...(后续内容省略)"

            if entity_fields:
                entity_parts = [str(a.get(f, "")) for f in entity_fields if a.get(f)]
                entity_label = ": ".join(entity_parts) if entity_parts else entity_type
            else:
                entity_label = a.get("category", a.get("tags", entity_type))

            blocks.append(f"""### {kb_label}参考 {i + 1}：{a.get('title', '')}
类型：{entity_type} | 实体：{entity_label} | 标签：{a.get('tags', '无')}

{display_content}""")

        sections.append(f"""## {prompt_label}（{entity_type} · 共 {len(group)} 篇）

{usage}

---

""" + "\n\n---\n\n".join(blocks))

    return "\n\n".join(sections)


def build_prompt_with_knowledge(topic: str, length: int, style: str,
                                 audience: str, general_articles: List[Dict],
                                 extra_context: str = "",
                                 domain_articles: Optional[Dict[str, List[Dict]]] = None) -> str:
    """
    构建通用撰稿的 system prompt（含知识库风格注入）

    参数:
        topic: 写作主题
        length: 文章字数
        style: 风格 (neutral/formal/casual/technical)
        audience: 目标受众 (general/professional/student)
        general_articles: 通用知识库检索结果（风格参考）
        extra_context: 额外的上下文信息
        domain_articles: 领域知识库检索结果，dict keyed by kb_name（如 {"genshin": [...], "hksr": [...]}）
    """
    style_map = {
        "neutral": "中立客观",
        "formal": "正式严谨",
        "casual": "轻松活泼",
        "literary": "文学诗意，多用比喻、意象和优美的语言",
        "journalistic": "新闻纪实，客观真实，注重事实和数据",
        "sharp": "犀利锐评，观点鲜明，语言精炼有力",
        "technical": "专业技术"
    }
    audience_map = {
        "general": "普通大众",
        "professional": "专业人士",
        "student": "学生群体"
    }

    style_text = style_map.get(style, "中立客观")
    audience_text = audience_map.get(audience, "普通大众")
    length_text = f"约 {length} 字" if length else "不限（最长5000字）"

    ref_section = _format_ref_articles(general_articles)

    # 领域库：每个命中库独立一节
    domain_sections = []
    if domain_articles:
        for kb_name, articles in domain_articles.items():
            if articles:
                kb_config = config.DOMAIN_KNOWLEDGE_BASES.get(kb_name, {})
                domain_sections.append(_format_domain_articles(articles, kb_config))
    domain_text = "\n\n".join(domain_sections)

    prompt_parts = [
        "你是一位专业的撰稿人，擅长撰写各类话题的文章。",
        ref_section,
        domain_text,
        STYLE_RED_LINES,
        f"""## 写作任务

- 主题：{topic}
- 字数：{length_text}
- 风格：{style_text}
- 目标读者：{audience_text}
- 结构：有吸引力的标题 + 引言 + 正文（自然段落展开）+ 结语
- 仅使用 Markdown 的一二级标题(##)、加粗(** **)和自然段落，禁止出现无序列表符号（-、*、·、•）
- 文章是文学撰稿而非课堂笔记，正文以自然段落流畅书写，不要用分点罗列
- 段落是语义单元——一个完整的意思或场景写完了，再分段。段与段之间用空行分隔。
- 内容准确，逻辑严谨

**格式硬性要求**（违反将导致输出不可用）：
- 第一行= `# + 空格 + 标题文本`，禁止标题前出现其他文字
- 标题独占一行，标题后单独空一行，再开始正文——正文首句绝不可绑在标题行上
- 段落跟随叙述节奏自然换行，不求每段固定长度。一个意思说到位了再断，不要写两句就换行。

**关于参考材料**：上文提供的风格参考和世界观资料仅供辅助。核心依据是写作主题本身。若参考材料与主题不直接相关，宁可忽略不要强行植入。

直接输出文章内容，禁止在文章前输出引导语（如"好的""以下是"等），第一个字符必须是文章标题的 #。

**关键：文章写完后立即停止输出，不要接着写第二篇、不要补充说明、不要追加任何额外内容。你的输出必须以文章的最后一个字结束，不能有任何多余字符。**""",
    ]

    if extra_context:
        prompt_parts.append(f"\n{extra_context}")

    return "\n\n".join(p for p in prompt_parts if p)


def build_hot_prompt_with_knowledge(
    title: str, partition: str, author: str,
    view_count, like_count, favorite_count, share_count,
    hot_score: float, description: str,
    length: int, style: str, audience: str,
    general_articles: List[Dict],
    domain_articles: Optional[Dict[str, List[Dict]]] = None,
) -> str:
    """
    构建热点撰稿的 system prompt（含知识库风格注入 + 热点上下文）

    参数:
        title/partition/author/...: 热点信息
        description: 视频简介（核心素材）
        length/style/audience: 写作要求
        general_articles: 通用知识库检索结果（风格参考）
        domain_articles: 领域知识库检索结果，dict keyed by kb_name
    """
    style_map = {
        "neutral": "中立客观，新闻体风格",
        "formal": "正式严谨，深度分析风格",
        "casual": "轻松活泼，自媒体风格",
        "literary": "文学诗意，散文风格，多用比喻和意象",
        "journalistic": "新闻纪实，客观真实，事实+数据驱动",
        "sharp": "犀利锐评，观点鲜明，语言精炼，有态度",
        "technical": "专业技术，行业洞察风格"
    }
    audience_map = {
        "general": "普通大众",
        "professional": "专业人士",
        "student": "学生群体"
    }

    style_text = style_map.get(style, "中立客观")
    audience_text = audience_map.get(audience, "普通大众")
    length_text = f"约 {length} 字" if length else "不限（最长5000字）"

    # 素材段
    if description and len(description.strip()) >= 20:
        material_section = f"""## 核心素材（文章必须基于以下内容展开）
{description}

以上是该热点事件的核心信息/简介，是撰写文章的主要素材来源。
请仔细阅读，从中提取关键事实、数据、观点，据此构建文章的主体内容。"""
    else:
        material_section = f"""## 选题信息
- 热点标题：{title}
- 说明：该话题暂无详细素材，请结合你对相关领域的了解，从以下角度择2-3个展开：
  1. 背景科普：这个话题的背景知识和发展脉络
  2. 现象分析：为什么这个事件能成为热点？反映了什么趋势？
  3. 观点评论：对该事件的独立见解和评价
  4. 延伸讨论：该事件对相关领域可能产生的影响
- 即使缺乏素材，也要写出有深度、有信息量的文章，而非空洞的泛泛之谈"""

    ref_section = _format_ref_articles(general_articles)

    # 领域库：每个命中库独立一节
    domain_sections = []
    if domain_articles:
        for kb_name, articles in domain_articles.items():
            if articles:
                kb_config = config.DOMAIN_KNOWLEDGE_BASES.get(kb_name, {})
                domain_sections.append(_format_domain_articles(articles, kb_config))
    domain_text = "\n\n".join(domain_sections)

    prompt = f"""你是一位专业的自媒体撰稿人，擅长基于热点事件撰写深度文章。

{ref_section}

{domain_text}

{STYLE_RED_LINES}

## 写作要求
- 文章长度：{length_text}
- 风格：{style_text}
- 目标受众：{audience_text}
- 结构：有吸引力的标题 + 引言 + 正文（用自然段落流畅展开）+ 结语
- 文学撰稿以自然段落书写，不强行加小标题；仅在快速罗列时事热点等场景可用小标题分节
- 仅使用 Markdown 的一二级标题(##)、加粗(** **)和自然段落，禁止出现无序列表符号（-、*、·、•）
- 文章是文学撰稿而非课堂笔记，正文以自然段落流畅书写，不要用分点罗列
- 段落是语义单元——一个完整的意思或场景写完了，再分段。段与段之间用空行分隔。

**格式硬性要求**（违反将导致输出不可用）：
- 第一行= `# + 空格 + 标题文本`，禁止标题前出现其他文字
- 标题独占一行，标题后单独空一行，再开始正文——正文首句绝不可绑在标题行上
- 段落跟随叙述节奏自然换行，不求每段固定长度。一个意思说到位了再断，不要写两句就换行。

## 选题背景
- 选题方向：{title}
- 所属领域：{partition}
- UP主/作者：{author}
- 数据表现：播放 {view_count}，点赞 {like_count}，收藏 {favorite_count}，分享 {share_count}
- 综合热度评分：{hot_score}（满分100）

{material_section}

## 重要提示
- 直接输出文章内容，禁止在文章前输出任何引导语（如"好的""以下是""为您撰写"等），第一个字符必须是文章标题的 #
- 禁止在文章后输出补充说明、写作思路或免责声明
- **文章写完后立即停止输出，不要接着写第二篇。你的输出必须以文章的最后一个字结束。**
- 不要简单复述视频内容，要从事件出发做深度分析或观点输出
- 不要在文中出现"根据B站视频"、"UP主说"、"该视频"、"视频简介显示"之类暴露来源的话术，用"近期"、"据了解"、"有观点认为"、"资料显示"等表达
- 可在文中加入对同类现象或行业的横向对比来增加深度
- 观点要有理有据，避免空洞的情绪化表达
- 不要复读简介内容，要在其基础上补充分析、背景和见解
- **参考材料只是辅助**：上文提供的风格参考和领域资料仅供补充，核心素材是选题背景中的内容。不相关内容不要强行植入，宁可忽略"""

    return prompt
