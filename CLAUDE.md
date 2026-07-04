# CLAUDE.md

## Project

"Echo Writer"  — AI-powered content management platform. Three components:

| Component | Dir | Stack |
|-----------|-----|-------|
| Backend | `src/` | Spring Boot 4.0.5, Java 21, MyBatis, MySQL (port 3305, db: `echo_write`) |
| Frontend | `Echo-write-fronted/` | Vue 3, Vite, Element Plus, Pinia |
| AI Service | `Echo-write-ai/` | Python FastAPI, OpenAI SDK |

## Run

```bash
mvn spring-boot:run                                    # Backend :8080
cd Echo-write-fronted && npm run dev                   # Frontend :5173 (Vite proxies /api → :8080)
cd Echo-write-ai && python main.py                     # AI :8001 (needs .env: OPENAI_API_KEY, OPENAI_BASE_URL, UAPIPRO_API_KEY)
```

## Architecture

**Platform Module + Shared Kernel** — each platform (Bilibili/Zhihu/Weibo/Toutiao) is an independent module implementing `PlatformModule` interface. Cross-cutting concerns (AI engine, content store, dedup, account mgmt) live in shared kernel. Bilibili is the only complete module; the rest are placeholders.

**AI Writing Agent (Phase 2)** — multi-turn chat + tool calling for article editing. Follows the 3-tier SSE streaming pattern: `AgentPanel.vue` → `AgentController` (Java) → `agent_service.py` (Python) → LLM. Tools: `update_title`, `replace_section`, `append_content`. Implementation record: `docs/ai-writing-agent-implementation.md`.

**Dual JWT Auth** — Spring Security OAuth2 Resource Server (Bearer JWT on all routes) + custom interceptors (`JwtTokenUserInterceptor` for `/user/**`, `JwtTokenAdminInterceptor` for `/admin/**`). JWT keys in `application.yml` under `bubbles.jwt.*`.

**Response convention** — `Result<T>` wrapper: `code` (0=ok, 1=error), `message`, `data`. Pagination via `Result<PageResult>` (`.total`, `.records`).

## Tech Stack Rules

These are **not to be changed without explicit discussion**:

| Layer | MUST use | Do NOT introduce |
|-------|----------|-----------------|
| ORM | MyBatis with XML mappers (`src/main/resources/mapper/*.xml`) | MyBatis-Plus, JPA, Hibernate annotations |
| Pagination | `PageHelper.startPage()` before mapper query | Any other pagination approach |
| Auth | jjwt 0.12.5 + HMAC-SHA256, Spring Security OAuth2 | Other JWT libraries, session-based auth |
| HTTP client (Java→Python) | Spring WebClient | RestTemplate, OkHttp, Apache HttpClient |
| Frontend state | Pinia (persisted to localStorage) | Vuex |
| Frontend HTTP | Axios (`src/utils/request.js` — auto-attaches Bearer JWT) | Fetch API directly, other HTTP libs |
| File upload | Aliyun OSS | Local filesystem, other cloud vendors |
| LLM calls | OpenAI-compatible SDK (via SiliconFlow proxy) | Direct model APIs, other SDKs |
| API docs | springdoc-openapi 3.0.2 (`/doc.html`) | Swagger UI manually, SpringFox |

## Critical Pitfalls

- **PageHelper**: MUST be called on the line immediately before the mapper query. Any code in between silently breaks pagination.
- **MyBatis**: when SQL fails, check BOTH the interface method AND the XML mapper.
- **Frontend proxy**: Vite strips `/api` prefix when forwarding to `:8080`. Local dev URLs must start with `/api`.

## Agent Testing (AI 写作助手)

**路由:** 文章预览页 → 编辑对话框 + 右下角 FAB 浮动按钮

| 操作 | URL | 说明 |
|------|-----|------|
| 登录 | `http://localhost:5173/login` | 夏目驰 / 123321 |
| 文章管理 | `http://localhost:5173/article/manage` | 点击操作栏第1个按钮→预览 |
| 文章预览 | `http://localhost:5173/article/preview?id=32` | 点击"编辑"→编辑对话框 + 右下角 AI 按钮 |
| Agent 面板 | 右下角浮动按钮 `title="AI 写作助手"` | CSS: `.agent-fab` / `.agent-panel` |

**Playwright 快速测试:**
```bash
playwright-cli -s=msedge open --browser=msedge --headed http://localhost:5173
# 登录
playwright-cli -s=msedge fill e101 "夏目驰"
playwright-cli -s=msedge fill e103 "123321"
playwright-cli -s=msedge click "button:has-text('Sign In')"
# 进入文章管理 → 点击第1篇文章编辑按钮 → 预览页
playwright-cli -s=msedge goto http://localhost:5173/article/preview?id=32
# 打开 Agent 面板
playwright-cli -s=msedge click ".agent-fab"
# 输入消息
playwright-cli -s=msedge click ".agent-panel textarea"
playwright-cli -s=msedge type "帮我改一下标题"
# 发送
playwright-cli -s=msedge click ".agent-panel .el-button--primary"
```

**关键 CSS 选择器:**
- 登录用户名: `input[placeholder="请输入用户名"]`
- 登录密码: `input[placeholder="请输入密码"]`
- 登录按钮: `button.btn-primary[type="submit"]`
- Agent FAB: `.agent-fab`
- Agent 面板: `.agent-panel`
- 消息输入框: `.agent-panel textarea`
- 发送按钮: `.agent-panel .el-button--primary`
- 停止按钮: `.agent-panel .el-button--danger`
- 编辑对话框: 文章预览页点击"编辑"按钮

## Testing

- **Playwright E2E**: 优先使用 Edge 浏览器（`channel: 'msedge'`），系统已预装。Chrome 亦可但无需额外下载 Chromium。使用 `launchPersistentContext` 持久化登录态，避免每次测试重新登录。
- 登录测试账号: 夏目驰 / 123321，登录页选择器: `input[placeholder="请输入用户名"]` / `input[placeholder="请输入密码"]` / `button.btn-primary[type="submit"]`

## Docs

Project has many `.md` files — glob to discover. Key reference points:
- Auth/OAuth2 → `OAuth2认证系统文档.md`
- Platform module design → `撰稿人AI-平台化架构分析.md`
- Agent implementation → `docs/ai-writing-agent-implementation.md`
- Current API reference → `大事件接口与功能文档.md`
