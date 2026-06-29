# EchoWrite

AI 驱动的多平台内容创作与管理平台。自动抓取热点话题，通过大语言模型（LLM）结合领域知识库生成高质量文章。
支持多平台分发功能待办

**技术栈：Java 21 + Spring Boot 4 + Vue 3 + Python FastAPI + MySQL + ChromaDB**

---

## 演示视频

<iframe src="//player.bilibili.com/player.html?bvid=BV1TxK962EAc" scrolling="no" border="0" frameborder="no" framespacing="0" allowfullscreen="true" width="800" height="500"></iframe>

> 也可以直接访问 [B站视频链接](https://www.bilibili.com/video/BV1TxK962EAc/)

---

## 项目架构

```
┌──────────────────────────────────────────────────────┐
│                  Echo-Write-Fronted                   │
│              Vue 3 + Element Plus + Vite              │
│                    localhost:5173                      │
└──────────────────────┬───────────────────────────────┘
                       │ REST API (/api → localhost:8080)
┌──────────────────────▼───────────────────────────────┐
│                  Echo-Write-Server                     │
│             Spring Boot 4 + MyBatis + JWT              │
│                    localhost:8080                      │
└──────────────────────┬───────────────────────────────┘
                       │ HTTP WebClient
┌──────────────────────▼───────────────────────────────┐
│                   Echo-Write-AI                        │
│          Python FastAPI + ChromaDB + OpenAI SDK        │
│                    localhost:8001                      │
└──────────────────────┬───────────────────────────────┘
                       │ PyMySQL / SQLAlchemy
┌──────────────────────▼───────────────────────────────┐
│                  MySQL (echo_write)                    │
│                    localhost:3305                      │
└──────────────────────────────────────────────────────┘
```

### 核心模块

| 模块 | 技术 | 说明 |
|------|------|------|
| **后端服务** | Spring Boot 4.0.5, Java 21, MyBatis | REST API，OAuth2/JWT 双认证系统，平台模块化架构 |
| **前端界面** | Vue 3.5, Vite 8, Element Plus | SPA 单页应用，Pinia 状态管理，Axios 请求拦截 |
| **AI 撰稿引擎** | Python FastAPI, OpenAI SDK | 话题→稿件生成，流式输出（SSE），知识库增强 |
| **向量检索** | ChromaDB, BGE-M3 Embedding, BGE-Reranker | 知识库语义检索，Embedding 粗筛 + Cross-Encoder 精排 |
| **自动化发布** | Playwright | 浏览器自动化，B 站专栏发布，扫码登录 |

---

## 功能概览

### 撰稿人 AI（核心功能）

- **热点驱动撰稿**：自动抓取 B 站热榜 → 5D 综合评分 → LLM 生成文章 → 自动保存草稿
- **流式输出**：SSE（Server-Sent Events）实时流式生成，前端逐字渲染
- **知识库增强**：领域知识库（文学、游戏等）通过向量检索注入 prompt，提升文章质量
- **A/B 质量评测**：内置 LLM 自评系统，对比有/无知识库的文章质量，5 维度评分
- **风格定制**：支持文学、锐评、新闻等多种文风，可配置篇幅和受众

### 热点分析

- **B 站热榜**：全量/每周/实时热榜，完整视频数据（播放量、点赞、投币、弹幕等）
- **5D 评分模型**：热度(0.30) + 持续性(0.20) + 深度潜力(0.25) + 差异性(0.15) + 受众匹配(0.10)
- **历史快照**：定期同步热榜数据，支持趋势分析
- **分区映射**：B 站 34 个原始分区 → 8 个一级分区归一化

### 平台模块化架构

可插拔的 PlatformModule 接口，每个平台实现：`采集 → 评分 → 内容策略 → 发布`

| 平台 | 状态 | 发布方式 |
|------|------|----------|
| Bilibili | 完成 | Playwright 浏览器自动化 |
| 知乎 | 占位 | OpenClaw（规划中） |
| 微博 | 占位 | 第三方 API（规划中） |
| 头条 | 占位 | Toutiao API（规划中） |

### 文章管理

- 富文本编辑器（Quill），封面图片上传（阿里云 OSS）
- 多条件筛选（分类、平台、状态），分页查询
- Markdown 渲染浏览（marked），全屏阅读模式

### 用户系统

- JWT 双认证体系（用户 JWT + 管理员 JWT）
- OAuth2 授权码模式（Spring Security OAuth2 Authorization Server）
- 个人信息、头像（裁剪上传）、密码修改

### 知识库管理

- 知识文章 CRUD，质量评级（1-5 星），启用/停用控制
- ChromaDB 向量索引，支持全量重建和单篇增量索引
- 领域知识库注册表：原神世界观、马尔克斯作品，配置驱动、可扩展

---

## 数据库设计

核心表 14 张，覆盖用户、内容、AI 处理三大领域：

| 表名 | 用途 |
|------|------|
| `user` | 用户账户与个人信息 |
| `category` | 文章分类管理 |
| `article` | 文章主表，支持多平台标记 |
| `partition_mapping` | B 站分区 → 一级分区映射（34 条规则） |
| `hot_snapshot` | B 站热榜历史快照，含完整交互数据 |
| `raw_signal` | 多平台热点信号统一采集层（V2 架构） |
| `topic` | 跨平台话题归一化实体 |
| `signal_topic_rel` | 信号-话题多对多关联 |
| `ai_process_record` | AI 处理记录，防止重复生成 |
| `knowledge_article` | 知识库文章，AI 撰稿风格参考 |
| `article_publish_record` | 外部平台发布记录 |

---

## 快速启动

### 环境要求

- Java 21+
- Maven 3.9+
- Node.js 20+
- Python 3.11+
- MySQL 8.0（端口 3305）

### 1. 数据库

```bash
mysql -h localhost -P 3305 -u root -p < src/main/resources/echo_write.sql
```

### 2. 后端

```bash
cp src/main/resources/application.example.yml src/main/resources/application.yml
# 编辑 application.yml，填入数据库、OSS、JWT 密钥
mvn spring-boot:run
```

### 3. AI 服务

```bash
cd Echo-write-ai
pip install -r requirements.txt
cp .env.example .env
# 编辑 .env，填入 OPENAI_API_KEY 等
python main.py
```

### 4. 前端

```bash
cd Echo-write-fronted
npm install
npm run dev
```

访问 `http://localhost:5173`，API 文档 `http://localhost:8080/doc.html`。

---

## API 清单

### 后端（Spring Boot）

| 域 | 端点 | 方法 | 说明 |
|-----|------|------|------|
| 认证 | `/user/user/login` | POST | 用户登录，返回 JWT |
| 认证 | `/user/user/register` | POST | 用户注册 |
| 用户 | `/user/user/userInfo` | GET | 获取个人信息 |
| 用户 | `/user/user/updateAvatar` | PUT | 更新头像 |
| 用户 | `/user/user/updatePassword` | PUT | 修改密码 |
| 文章 | `/user/article/page` | GET | 分页查询 |
| 文章 | `/user/article/add` | POST | 新增文章 |
| 文章 | `/user/article/detail` | GET | 文章详情 |
| 文章 | `/user/article/update` | PUT | 更新文章 |
| 分类 | `/user/category/page` | GET | 分类分页查询 |
| 分类 | `/user/category/add` | POST | 新增分类 |
| 上传 | `/user/common/upload` | POST | 文件上传至 OSS |
| 撰稿 | `/user/writer/write` | POST | AI 撰稿 |
| 撰稿 | `/user/writer/write/stream` | POST | 流式 AI 撰稿（SSE） |
| 撰稿 | `/user/writer/write-from-hot` | POST | 热点话题撰稿 |
| 撰稿 | `/user/writer/auto-publish` | POST | 全自动评分→撰稿流水线 |
| 热点 | `/user/hot/topics` | GET | 热点话题 Top N |
| 热点 | `/user/hot/sync` | POST | 手动同步热榜 |
| 模块 | `/user/modules/status` | GET | 平台模块状态 |
| 模块 | `/user/modules/{platform}/pipeline` | POST | 触发平台流水线 |
| 知识库 | `/user/knowledge` | GET/POST | 知识库 CRUD |
| 知识库 | `/user/knowledge/enabled` | GET | 已启用知识库列表 |

### AI 服务（Python FastAPI）

| 端点 | 方法 | 说明 |
|------|------|------|
| `/health` | GET | 健康检查 |
| `/api/writer/write` | POST | AI 撰稿 |
| `/api/writer/write/stream` | POST | 流式撰稿（SSE） |
| `/api/writer/evaluate` | POST | A/B 质量评测 |
| `/api/bilibili/hot` | GET | B 站热榜 |
| `/api/bilibili/publish` | POST | B 站专栏发布 |
| `/api/knowledge/index` | POST | 构建向量索引 |
| `/api/knowledge/index/status` | GET | 索引状态查询 |
| `/api/knowledge/match` | GET | 知识库匹配检索 |

---

## 技术亮点

- **流式 AI 生成**：Spring Boot WebFlux + SSE + Python async generator，端到端实时流式传输
- **向量检索增强**：Embedding 粗筛（BGE-M3） + Cross-Encoder 精排（BGE-Reranker），两阶段检索提升 prompt 质量
- **可插拔平台架构**：PlatformModule 接口 + ModuleRegistry 自动发现，新增平台无需修改调度层
- **5D 热点评分模型**：多维度归一化评分，历史趋势分析，确保话题选题质量
- **OAuth2 授权服务器**：基于 Spring Security OAuth2 Authorization Server，支持授权码模式
- **双 JWT 体系**：用户 JWT（拦截 `/user/**`）+ 管理员 JWT（拦截 `/admin/**`），独立密钥和 TTL
- **Playwright 自动化**：扫码登录 + Cookie 持久化，B 站专栏一键发布
