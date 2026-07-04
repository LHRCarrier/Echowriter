# AI Agent 已知 Bug 记录

测试日期: 2026-07-04 | 测试文章: ID=32 "桑多涅的怀表与阿兰的剑：一场迟来五百年的赴约"

## Bug #1: 工具调用期间无流式输出 (严重)

**现象:** 发送"文中角色关系不太对...重写文章"，POST /api/user/agent/chat 耗时 ~60 秒返回。期间零文本流输出，用户看到空白助手消息 + "停止生成"按钮。

**根因:** LLM 生成大体积工具参数（全量文章改写）时，OpenAI 兼容 API 不流式输出 `delta.content`。工具参数在 `finish_reason=tool_calls` 时才原子返回。DeepSeek V3 生成 ~3000 字文章约需 50-60 秒。

**请求数据:**
```
POST /api/user/agent/chat → 200 OK, duration: 59444ms
Content-Type: text/event-stream
```

**状态:** 已知无解（API 层面不支持流式工具参数）

**缓解方案:**
- [ ] 前端显示"正在生成中..."加载指示器
- [ ] 大篇幅改写考虑拆分多次小工具调用
- [ ] 添加 `rewrite_article` 工具全量替换 article.content

---

## Bug #2: paragraph_index 模式仅替换一段，旧内容残留 (严重)

**现象:** LLM 将全量改写内容放入 `replace_section(paragraph_index=1, new_content=<整篇文章>)`，工具只替换了第 1 段。旧段落 2-16 保留，导致文章内容自相矛盾（新父女关系 + 旧暧昧关系共存）。

**根因:**
1. LLM 没有在全量改写时使用多个 tool call 分批替换
2. 系统提示词未引导 LLM 对"重写文章"类请求做正确的工具调用策略

**状态:** 待修复

**修复方向:**
- [ ] 添加 `rewrite_article` 工具直接替换 article.content
- [ ] 系统提示词中说明：全量改写应使用多次 `replace_section` 而非单次
- [ ] 或在 system prompt 中加入 critical rule：禁止将超过 500 字的内容放入 paragraph_index 替换

---

## Bug #3: paragraph_index 模式破坏 HTML 格式 (已修复)

**现象:** `execReplaceSection` paragraph_index 分支将全文 split + map 为 `<p>` 标签，丢失所有富文本格式（标题、列表等）。

**修复:** 提交 `fd30b33` — 优先按 `<p>` 标签边界分割，仅替换目标段落，保留其他 HTML 不变。无 `<p>` 标签时才回退到纯文本模式。

**状态:** ✅ 已修复

---

## Bug #4: Vue 响应式流式输出失效 (已修复)

**现象:** `assistantMsg.content = 'xxx'` 操作裸对象，绕过 Vue 3 Proxy set trap，模板不重新渲染。流式文本全部堆积到 `loading=false` 时一次性显示。

**修复:** 提交 `5383c3e` — 使用 `messages.value[msgIndex].content` 通过 reactive 数组索引触发 Proxy。

**状态:** ✅ 已修复

---

## Bug #5: LLM 收到 HTML 无法识别文章结构 (已修复)

**现象:** article.content 存储为 HTML（`<p>text</p>`），原样发送给 LLM。LLM 无法解析结构，`section_heading` 模式频繁失败。

**修复:** Python context.py `_strip_html()` + JS AgentPanel.vue `stripHtml()` 双侧剥离。

**状态:** ✅ 已修复

---

## Bug #6: replace_section 重复标题 (已修复)

**现象:** `section_heading` 模式中，LLM 的 `new_content` 包含标题本身，工具代码额外保留 `match[1]`（原标题），导致双标题。

**修复:** 从 `newContent` 开头检测并剥离匹配的标题前缀。

**状态:** ✅ 已修复

---

## Bug #7: DeepSeek V4 Pro 响应极慢 (已缓解)

**现象:** V4 Pro 在 SiliconFlow 上 15-17s 响应，TTFB ~8s。

**缓解:** 切换为 DeepSeek V3（~2-6s 简单响应，~60s 全量改写）

**状态:** 模型已切换，但大内容场景仍慢（Bug #1）
