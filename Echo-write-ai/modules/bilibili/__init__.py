"""
B站平台模块 —— 完整的 爬取→评分→生成→发布 闭环

B站特点:
- 内容载体: 专栏
- 热点信号: 播放量/互动数据 (UApiPro SDK)
- 发布方式: Playwright 浏览器自动化
- 内容风格: 2000-4000字深度/可视化内容

组件:
- crawler: UApiPro SDK 热榜抓取
- scorer: 5维度评分模型
- strategy: 专栏内容生成策略（prompt构建）
- publisher: Playwright 自动化发布
"""
