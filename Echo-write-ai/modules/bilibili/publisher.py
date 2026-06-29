"""
B站专栏发布器 —— 基于 Playwright 自动化发布文章到 B站专栏。

使用方式:
1. 首次运行需手动扫码登录，登录态保存至 bilibili_auth.json
2. 后续运行加载已保存的登录态，无需重复登录

登录流程（首次使用）:
    publisher = BilibiliPublisher()
    publisher.login()  # 打开浏览器，用户扫码登录，登录态自动保存

发布流程:
    publisher = BilibiliPublisher()
    publisher.load_state("bilibili_auth.json")
    result = publisher.publish(
        title="文章标题",
        content="<p>HTML正文</p>",
        category="游戏",
        tags=["标签1", "标签2"],
        original=True,
        ai_assisted=True,
    )
    print(result.url)  # 发布后的专栏链接
"""

import json
import time
import re
import random
from pathlib import Path
from dataclasses import dataclass, field
from typing import Optional

DEFAULT_STATE_PATH = Path(__file__).parent / "bilibili_auth.json"
DEFAULT_PROFILE_DIR = Path(__file__).parent / "bilibili_profile"
EDITOR_URL = "https://member.bilibili.com/read/editor/#/web"
DAILY_LIMIT = 3  # B站 LV5及以下用户每天最多3篇专栏
DAILY_COUNTER_FILE = DEFAULT_PROFILE_DIR / "daily_publish.json"

# 反检测：隐藏自动化特征
STEALTH_ARGS = [
    "--disable-blink-features=AutomationControlled",
    "--disable-features=IsolateOrigins,site-per-process",
    "--no-sandbox",
]


@dataclass
class PublishResult:
    success: bool
    url: str = ""
    message: str = ""
    article_id: str = ""


def _load_daily_counter() -> dict:
    """读取每日发布计数器"""
    if DAILY_COUNTER_FILE.exists():
        try:
            data = json.loads(DAILY_COUNTER_FILE.read_text(encoding="utf-8"))
            # 重置非今日的计数
            today = time.strftime("%Y-%m-%d")
            if data.get("date") != today:
                return {"date": today, "count": 0}
            return data
        except Exception:
            return {"date": time.strftime("%Y-%m-%d"), "count": 0}
    return {"date": time.strftime("%Y-%m-%d"), "count": 0}


def _save_daily_counter(data: dict):
    """保存每日发布计数器"""
    DAILY_COUNTER_FILE.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


def _check_daily() -> tuple[bool, str]:
    """检查每日限制，返回(是否可继续发, 消息)"""
    data = _load_daily_counter()
    if data["count"] >= DAILY_LIMIT:
        return False, f"今日发布已达上限 ({DAILY_LIMIT}篇/天)，请明天再试"
    return True, f"今日已发布 {data['count']}/{DAILY_LIMIT} 篇"


def _increment_daily():
    """发布成功后递增每日计数"""
    data = _load_daily_counter()
    data["count"] += 1
    _save_daily_counter(data)


@dataclass
class ArticleData:
    title: str                              # 标题（最多40字）
    content: str                            # 正文（HTML格式）
    category: str = "生活"                   # 分类：动画/游戏/影视/生活/兴趣/同人文/科技/画师
    tags: list = field(default_factory=list) # 标签列表，最多10个
    original: bool = True                    # 原创声明
    ai_assisted: bool = True                 # AI辅助创作声明
    cover_image: Optional[str] = None        # 封面图本地路径（可选）
    header_bvid: Optional[str] = None        # 头部视频 BVID（可选）
    scheduled_at: Optional[str] = None       # 定时发布时间（可选，ISO格式）
    visibility: str = "public"               # public / private


class BilibiliPublisher:
    """B站专栏发布器"""

    def __init__(self, headless: bool = False, state_path: str = None):
        self.headless = headless
        self.state_path = Path(state_path) if state_path else DEFAULT_STATE_PATH
        self.profile_dir = DEFAULT_PROFILE_DIR
        self.context = None
        self.page = None
        self.playwright = None

    def _ensure_playwright(self):
        """延迟加载 Playwright"""
        if self.playwright is None:
            from playwright.sync_api import sync_playwright
            self._pw = sync_playwright().start()
        return self._pw

    # ─── 登录 ────────────────────────────────────────────

    def login(self) -> bool:
        """
        打开持久化浏览器让用户手动扫码登录。
        使用与 playwright-cli --persistent 相同的机制，完整保留浏览器指纹。
        """
        pw = self._ensure_playwright()
        self.profile_dir.mkdir(parents=True, exist_ok=True)

        try:
            self.context = pw.chromium.launch_persistent_context(
                user_data_dir=str(self.profile_dir),
                channel="msedge",
                headless=False,
            )
        except Exception:
            self.context = pw.chromium.launch_persistent_context(
                user_data_dir=str(self.profile_dir),
                headless=False,
            )

        self.page = self.context.new_page()
        self.page.goto("https://www.bilibili.com/", wait_until="domcontentloaded")

        print("[Publisher] 请在浏览器中扫码登录 B站...")
        print("[Publisher] 登录完成后关闭浏览器窗口即可自动保存")

        try:
            self.page.wait_for_event("close", timeout=300000)
        except Exception:
            pass

        print(f"[Publisher] 登录态已保存至持久化 profile: {self.profile_dir}")
        return True

    # ─── 状态管理 ─────────────────────────────────────────

    def load_state(self, path: str = None) -> bool:
        """检查持久化 profile 是否已登录（回退到 storage_state JSON 文件）"""
        # 优先检查持久化 profile
        if self.profile_dir.exists() and (self.profile_dir / "Local State").exists():
            print(f"[Publisher] 使用持久化 profile: {self.profile_dir}")
            return True
        # 回退到旧版 storage_state JSON
        target = Path(path) if path else self.state_path
        if target.exists():
            print(f"[Publisher] 使用 storage_state: {target}")
            return True
        print(f"[Publisher] 未找到登录态，请先运行 login() 扫码登录")
        return False

    def _setup_browser(self):
        """初始化浏览器并加载登录态（优先持久化 profile + 反检测参数）"""
        pw = self._ensure_playwright()

        # 优先使用持久化 profile（与 playwright-cli --persistent 一致，保留浏览器指纹）
        if self.profile_dir.exists() and (self.profile_dir / "Local State").exists():
            try:
                self.context = pw.chromium.launch_persistent_context(
                    user_data_dir=str(self.profile_dir),
                    channel="msedge",
                    headless=self.headless,
                    args=STEALTH_ARGS,
                )
            except Exception:
                self.context = pw.chromium.launch_persistent_context(
                    user_data_dir=str(self.profile_dir),
                    headless=self.headless,
                    args=STEALTH_ARGS,
                )
        else:
            # 回退到 storage_state JSON（旧版兼容）
            try:
                self.browser = pw.chromium.launch(
                    channel="msedge",
                    headless=self.headless,
                    args=STEALTH_ARGS,
                )
            except Exception:
                self.browser = pw.chromium.launch(headless=self.headless, args=STEALTH_ARGS)

            if self.state_path.exists():
                self.context = self.browser.new_context(
                    storage_state=str(self.state_path)
                )
            else:
                self.context = self.browser.new_context()

        # 反检测：注入脚本隐藏 webdriver 标记
        self.page = self.context.new_page()
        self.page.add_init_script("""
            Object.defineProperty(navigator, 'webdriver', { get: () => undefined });
            Object.defineProperty(navigator, 'plugins', { get: () => [1, 2, 3, 4, 5] });
            Object.defineProperty(navigator, 'languages', { get: () => ['zh-CN', 'zh', 'en'] });
        """)

    # ─── 人性化延迟 ──────────────────────────────────────

    @staticmethod
    def _human_delay(min_ms: int = 200, max_ms: int = 800):
        """模拟人类操作间隔（随机延迟）"""
        time.sleep(random.randint(min_ms, max_ms) / 1000.0)

    # ─── 发布 ────────────────────────────────────────────

    def publish(self, article: ArticleData) -> PublishResult:
        """
        发布文章到 B站专栏。
        返回 PublishResult，包含成功状态和文章链接。
        """
        # 每日发布限制检查
        can_publish, limit_msg = _check_daily()
        if not can_publish:
            return PublishResult(success=False, message=limit_msg)

        print(f"[Publisher] {limit_msg}")

        self._setup_browser()

        try:
            self._open_editor()
            self._human_delay(500, 1200)
            self._fill_title(article.title)
            self._human_delay(300, 700)
            self._fill_content(article.content)
            self._human_delay(800, 1500)
            self._expand_settings()
            self._human_delay(400, 800)
            self._set_category(article.category)
            self._human_delay(200, 500)
            self._set_tags(article.tags)
            self._set_declaration(article.original, article.ai_assisted)
            self._set_visibility(article.visibility)
            self._agree_terms()
            self._human_delay(500, 1000)
            self._submit()

            result = self._wait_for_result()
            if result.success:
                _increment_daily()
            return result

        except Exception as e:
            return PublishResult(
                success=False,
                message=f"发布失败: {e}"
            )
        finally:
            if self.context:
                self.context.close()

    # ─── 内部步骤 ────────────────────────────────────────

    def _open_editor(self):
        """Step 1: 进入编辑器"""
        self.page.goto(EDITOR_URL, wait_until="domcontentloaded")
        # B站编辑器是 Vue SPA，需要等 JS 渲染完成
        self.page.wait_for_timeout(4000)

        # 检测是否需要登录
        if "login" in self.page.url.lower() or "passport" in self.page.url.lower():
            raise RuntimeError("登录态已过期，请重新运行 login() 扫码登录")

        print("[Publisher] 编辑器已打开")

    def _fill_title(self, title: str):
        """Step 2: 填写标题"""
        title = title[:40]  # B站限制40字
        # 先用 placeholder 定位，失败则用 role
        try:
            title_input = self.page.locator('input[placeholder*="标题"]').first
            title_input.wait_for(state="visible", timeout=8000)
        except Exception:
            title_input = self.page.get_by_placeholder("请输入标题").first
            title_input.wait_for(state="visible", timeout=5000)
        title_input.click()
        title_input.fill(title)
        print(f"[Publisher] 标题已填写: {title}")

    def _fill_content(self, content: str):
        """Step 3: 填写正文"""
        # B站编辑器使用 contenteditable div
        editor = self.page.locator('[contenteditable="true"]').first
        editor.wait_for(state="visible", timeout=10000)
        editor.click()

        # 清除默认文字
        self.page.keyboard.press("Control+a")
        self.page.keyboard.press("Backspace")

        # HTML 内容使用 innerHTML 注入，纯文本逐字输入
        if re.search(r"<[^>]+>", content):
            self.page.evaluate(
                '(html) => { document.querySelector(\'[contenteditable="true"]\').innerHTML = html; }',
                content
            )
        else:
            # 逐段输入，用 Shift+Enter 分段
            for paragraph in content.split("\n"):
                self.page.keyboard.type(paragraph.strip())
                self.page.keyboard.press("Enter")

        print(f"[Publisher] 正文已填写 ({len(content)} 字)")

    def _expand_settings(self):
        """Step 4: 展开更多设置"""
        more_btn = self.page.locator('text=更多设置').first
        more_btn.wait_for(state="visible", timeout=5000)
        more_btn.click()
        self.page.wait_for_timeout(500)
        print("[Publisher] 更多设置已展开")

    def _set_category(self, category: str):
        """Step 5: 设置专栏分类"""
        if not category:
            return
        try:
            btn = self.page.locator(f'button:has-text("{category}")').first
            btn.wait_for(state="visible", timeout=3000)
            btn.click()
            print(f"[Publisher] 分类已设置: {category}")
        except Exception:
            print(f"[Publisher] 分类设置跳过（可能已默认）: {category}")

    def _set_tags(self, tags: list):
        """Step 6: 添加标签"""
        if not tags:
            return
        try:
            # 找到"请添加标签"区域的输入框
            tag_input = self.page.locator(
                'text=请添加标签'
            ).locator('..').locator('..').locator('input').first
            tag_input.wait_for(state="visible", timeout=3000)

            for tag in tags[:10]:  # 最多10个
                tag_input.click()
                tag_input.fill(tag)
                self.page.keyboard.press("Enter")
                self.page.wait_for_timeout(300)

            print(f"[Publisher] 标签已添加: {tags}")
        except Exception:
            print("[Publisher] 标签添加跳过")

    def _set_declaration(self, original: bool, ai_assisted: bool):
        """Step 7: 创作声明（B站 bre-checkbox 是 Vue 组件，需用 JS 直接操作）"""
        if original:
            try:
                self._toggle_bre_checkbox("我声明此文章为原创")
                self.page.wait_for_timeout(800)

                # 弹窗1: "确认为我原创"
                confirm_btn = self.page.get_by_role("button", name="确认为我原创")
                if confirm_btn.count() > 0:
                    confirm_btn.first.click()
                    self.page.wait_for_timeout(500)

                # 弹窗2: "我知道了"
                agree_btn = self.page.get_by_role("button", name="我知道了")
                if agree_btn.count() > 0:
                    agree_btn.first.click()
                    self.page.wait_for_timeout(500)

                print("[Publisher] 原创声明已勾选 + 弹窗已处理")
            except Exception as e:
                print(f"[Publisher] 原创声明设置失败: {e}")

        if ai_assisted:
            try:
                self._toggle_bre_checkbox("AI辅助创作声明")
                self.page.wait_for_timeout(300)
                print("[Publisher] AI辅助创作声明已勾选")
            except Exception as e:
                print(f"[Publisher] AI声明设置失败: {e}")

    def _toggle_bre_checkbox(self, name: str):
        """切换 B站 bre-checkbox Vue 组件"""
        el = self.page.get_by_role("checkbox", name=name)
        el.wait_for(state="attached", timeout=5000)
        # 先滚动到可见区域
        el.scroll_into_view_if_needed()
        self.page.wait_for_timeout(200)

        is_checked = el.evaluate("el => el.classList.contains('is-checked')")
        if not is_checked:
            # 直接用 dispatchEvent 触发 Vue 的点击处理
            el.evaluate("""el => {
                const event = new MouseEvent('click', {
                    bubbles: true,
                    cancelable: true,
                    view: window
                });
                el.dispatchEvent(event);
            }""")
            self.page.wait_for_timeout(500)
            # 验证状态改变
            new_state = el.evaluate("el => el.classList.contains('is-checked')")
            if not new_state:
                print(f"  [警告] checkbox '{name}' 状态未改变，重试...")
                el.evaluate("el => el.click()")
                self.page.wait_for_timeout(300)

    def _set_visibility(self, visibility: str):
        """Step 8: 可见范围"""
        if visibility == "public":
            return  # 默认公开
        try:
            private_radio = self.page.locator('text=只有你自己可见').first
            private_radio.click()
            print("[Publisher] 可见范围已设为仅自己")
        except Exception:
            pass

    def _agree_terms(self):
        """Step 9: 同意协议"""
        try:
            self._toggle_bre_checkbox("我已阅读并接受")
            self.page.wait_for_timeout(500)

            agree_btn = self.page.get_by_role("button", name="我知道了")
            if agree_btn.count() > 0:
                agree_btn.first.click()
                self.page.wait_for_timeout(500)

            print("[Publisher] 协议已同意")
        except Exception as e:
            print(f"[Publisher] 协议勾选失败: {e}")

    def _has_captcha(self) -> bool:
        """检测 B站 是否弹出了"请完成验证"图形验证码弹窗"""
        try:
            # B站验证码弹窗特征：包含"请完成验证"文字 + "换一张" + "确定"按钮
            verify_text = self.page.locator('text=请完成验证')
            if verify_text.count() > 0:
                return True
            # 备选：body 文本中包含"请完成验证"
            body = self.page.locator('body').inner_text()
            if '请完成验证' in body:
                return True
        except Exception:
            pass
        return False

    def _submit(self):
        """Step 10: 提交文章（处理B站验证码弹窗）"""
        submit_btn = self.page.locator('button:has-text("提交文章")').first
        submit_btn.wait_for(state="visible", timeout=5000)
        submit_btn.click()
        self.page.wait_for_timeout(1500)
        print("[Publisher] 已点击提交")

        if self._has_captcha():
            if self.headless:
                print("[Publisher] [WARN] B站要求验证码，无头模式无法处理")
            else:
                print("[Publisher] [WARN] B站弹出验证码，请在浏览器中手动完成验证...")
                try:
                    self.page.locator('text=请完成验证').wait_for(state="hidden", timeout=60000)
                    self.page.wait_for_timeout(1000)
                    # 验证码关闭后，B站可能不会自动提交，需要再次点击提交
                    if self.page.locator('button:has-text("提交文章")').first.is_visible():
                        self.page.locator('button:has-text("提交文章")').first.click()
                        self.page.wait_for_timeout(1500)
                        print("[Publisher] 验证码已处理，已重新提交")
                except Exception:
                    pass

    def _wait_for_result(self, timeout: int = 60) -> PublishResult:
        """
        等待发布结果。
        成功 → 跳转到文章页面 或 编辑器URL带aid参数 或 标题被清空
        失败 → 捕获错误提示
        """
        start = time.time()
        while time.time() - start < timeout:
            url = self.page.url

            # 成功标志1: 跳转到文章页面 /read/cvXXX 或 /opus/XXX
            if url != EDITOR_URL and ("/read/" in url or "/opus/" in url):
                article_id = self._extract_article_id(url)
                return PublishResult(
                    success=True,
                    url=url,
                    article_id=article_id,
                    message="发布成功"
                )

            # 成功标志2: 编辑器URL带了 aid= 参数（新编辑器发布成功后的URL）
            if "aid=" in url:
                article_id = self._extract_article_id(url)
                return PublishResult(
                    success=True,
                    url=url,
                    article_id=article_id,
                    message="发布成功"
                )

            # 成功标志3: 标题输入框被清空（编辑器重置 = 发布成功）
            try:
                title_input = self.page.locator('input[placeholder*="标题"]').first
                title_val = title_input.input_value()
                if not title_val:
                    # 确认不是页面未加载完成
                    article_id = self._extract_article_id(url)
                    return PublishResult(
                        success=True,
                        url=url,
                        article_id=article_id,
                        message="发布成功"
                    )
            except Exception:
                pass

            # 检查是否有验证码弹窗
            if self._has_captcha():
                if self.headless:
                    return PublishResult(
                        success=False,
                        message="B站要求验证码，无法在无头模式下完成。请改用有头模式。"
                    )
                self.page.wait_for_timeout(2000)
                continue

            # 检查是否有错误提示
            try:
                error_text = self.page.locator('[class*="error"]').first.text_content()
                if error_text and error_text.strip():
                    return PublishResult(
                        success=False,
                        message=f"发布被拒绝: {error_text}"
                    )
            except Exception:
                pass

            # 检查B站限制提示（如 LV5以下每天3篇）
            try:
                body_text = self.page.locator('body').inner_text()
                if '每天可发' in body_text or '已达上限' in body_text:
                    for line in body_text.split('\n'):
                        if '篇' in line and ('可发' in line or '上限' in line):
                            return PublishResult(
                                success=False,
                                message=f"B站限制: {line.strip()}"
                            )
            except Exception:
                pass

            time.sleep(1)

        return PublishResult(
            success=False,
            message="发布超时：未在预期时间内跳转到文章页面"
        )

    def _extract_article_id(self, url: str) -> str:
        """从文章URL提取ID（兼容新旧URL格式）"""
        # 格式1: https://www.bilibili.com/read/cv12345678
        match = re.search(r'/read/(cv\d+)', url)
        if match:
            return match.group(1)
        # 格式2: https://member.bilibili.com/read/editor/#/web?aid=50951569
        match = re.search(r'[?&]aid=(\d+)', url)
        if match:
            return f'aid:{match.group(1)}'
        # 格式3: https://www.bilibili.com/opus/1218803214883749957
        opus_match = re.search(r'/opus/(\d+)', url)
        if opus_match:
            return f'opus:{opus_match.group(1)}'
        return ""

    # ─── 清理 ────────────────────────────────────────────

    def close(self):
        """关闭浏览器"""
        if self.context:
            self.context.close()
            self.context = None
            self.page = None


# ─── 便捷函数 ────────────────────────────────────────────

def login_bilibili():
    """首次使用：扫码登录并保存登录态"""
    publisher = BilibiliPublisher()
    publisher.login()
    publisher.close()


def publish_article(
    title: str,
    content: str,
    category: str = "生活",
    tags: list = None,
    original: bool = True,
    ai_assisted: bool = True,
    headless: bool = True,
) -> PublishResult:
    """
    发布一篇文章到 B站专栏。

    Args:
        title: 文章标题（最多40字）
        content: 文章正文（HTML格式）
        category: 专栏分类
        tags: 标签列表
        original: 是否原创
        ai_assisted: 是否AI辅助创作
        headless: 是否无头模式

    Returns:
        PublishResult
    """
    article = ArticleData(
        title=title,
        content=content,
        category=category,
        tags=tags or [],
        original=original,
        ai_assisted=ai_assisted,
    )
    publisher = BilibiliPublisher(headless=headless)
    if not publisher.load_state():
        return PublishResult(
            success=False,
            message="未找到登录态，请先运行 login_bilibili() 扫码登录"
        )
    return publisher.publish(article)
