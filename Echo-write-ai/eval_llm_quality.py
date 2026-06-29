"""
LLM量化评测批量测试脚本

目的: 系统化评测知识库对文章质量的提升效果
方法: 20个测试话题, 每个话题生成两篇文章 (有KB / 无KB), LLM自评打分

用法:
  python eval_llm_quality.py              # 全部运行
  python eval_llm_quality.py --resume     # 从断点继续
  python eval_llm_quality.py --analyze    # 仅分析已有结果
"""
import json
import os
import sys
import time
import argparse
from datetime import datetime
from pathlib import Path
from typing import Optional

import requests

# 配置
API_BASE = os.getenv("EVAL_API_BASE", "http://localhost:8001")
OUTPUT_DIR = Path(__file__).parent / "eval_results"
PROGRESS_FILE = OUTPUT_DIR / "progress.json"
REPORT_FILE = OUTPUT_DIR / "report.md"
RESULTS_FILE = OUTPUT_DIR / "results.json"

# 20个测试话题, 按类别分组
TEST_TOPICS = [
    # ===== 通用文学/哲思类 (8个) — 测试通用KB (鲁迅+马尔克斯文风模板) =====
    {"topic": "孤独与命运", "style": "literary", "category": "通用-文学"},
    {"topic": "记忆与时间的河流", "style": "literary", "category": "通用-文学"},
    {"topic": "故乡与他乡", "style": "literary", "category": "通用-文学"},
    {"topic": "生命的重量与轻盈", "style": "literary", "category": "通用-文学"},
    {"topic": "现代人的精神困境", "style": "sharp", "category": "通用-评论"},
    {"topic": "科技与人性的博弈", "style": "journalistic", "category": "通用-评论"},
    {"topic": "自由与枷锁", "style": "sharp", "category": "通用-评论"},
    {"topic": "沉默的力量", "style": "literary", "category": "通用-文学"},

    # ===== 原神领域 (6个) — 测试原神KB =====
    {"topic": "钟离与契约精神的神性", "style": "literary", "category": "原神"},
    {"topic": "雷电将军的永恒之道", "style": "sharp", "category": "原神"},
    {"topic": "须弥的智慧与愚昧之辨", "style": "literary", "category": "原神"},
    {"topic": "枫丹的正义审判", "style": "journalistic", "category": "原神"},
    {"topic": "旅行者与派蒙的羁绊", "style": "literary", "category": "原神"},
    {"topic": "愚人众执行官的棋局", "style": "sharp", "category": "原神"},

    # ===== 马尔克斯领域 (6个) — 测试马尔克斯KB =====
    {"topic": "百年孤独中的宿命轮回", "style": "literary", "category": "马尔克斯"},
    {"topic": "魔幻现实主义的叙事魅力", "style": "literary", "category": "马尔克斯"},
    {"topic": "马孔多的兴衰启示录", "style": "journalistic", "category": "马尔克斯"},
    {"topic": "布恩迪亚家族的爱与孤独", "style": "literary", "category": "马尔克斯"},
    {"topic": "香蕉公司与大屠杀的隐喻", "style": "sharp", "category": "马尔克斯"},
    {"topic": "拉美文学的时间迷宫", "style": "literary", "category": "马尔克斯"},
]

DIMENSION_LABELS = {
    "style_match": "文风匹配度",
    "depth": "内容深度",
    "naturalness": "自然度/人味",
    "structure": "结构清晰度",
    "overall": "整体质量",
}


def api_health() -> bool:
    try:
        r = requests.get(f"{API_BASE}/health", timeout=5)
        return r.status_code == 200
    except Exception:
        return False


def generate_article(topic: str, style: str, use_kb: bool) -> dict:
    """调用撰稿API生成文章"""
    payload = {
        "topic": topic,
        "style": style,
        "length": 1500,
        "use_knowledge": use_kb,
        "generate_summary": False,
    }
    try:
        r = requests.post(
            f"{API_BASE}/api/writer/write",
            json=payload,
            timeout=300,
        )
        if r.status_code == 200:
            data = r.json()
            return {
                "topic": topic,
                "style": style,
                "use_kb": use_kb,
                "content": data.get("content", ""),
                "title": data.get("title", ""),
                "article_id": data.get("article_id", ""),
                "model_used": data.get("model_used", ""),
                "error": None,
            }
        else:
            return {"topic": topic, "style": style, "use_kb": use_kb,
                    "content": "", "title": "", "article_id": "",
                    "error": f"HTTP {r.status_code}: {r.text[:200]}"}
    except Exception as e:
        return {"topic": topic, "style": style, "use_kb": use_kb,
                "content": "", "title": "", "article_id": "", "error": str(e)}


def evaluate_pair(topic: str, style: str, article_kb: str, article_nokb: str, blind: bool = True, rounds: int = 2) -> dict:
    """调用LLM评测API对比两篇文章"""
    payload = {
        "topic": topic,
        "article_with_kb": article_kb,
        "article_without_kb": article_nokb,
        "style": style,
        "blind": blind,
        "rounds": rounds,
    }
    try:
        r = requests.post(
            f"{API_BASE}/api/writer/evaluate",
            json=payload,
            timeout=120,
        )
        if r.status_code == 200:
            return r.json()
        else:
            return {"error": f"HTTP {r.status_code}: {r.text[:200]}"}
    except Exception as e:
        return {"error": str(e)}


def calc_avg(scores: dict) -> float:
    """计算五个维度的平均分"""
    dims = ["style_match", "depth", "naturalness", "structure", "overall"]
    vals = []
    for d in dims:
        v = scores.get(d, {})
        if isinstance(v, dict):
            vals.append(v.get("score", 0))
    return round(sum(vals) / len(vals), 2) if vals else 0


def load_progress() -> dict:
    if PROGRESS_FILE.exists():
        return json.loads(PROGRESS_FILE.read_text(encoding="utf-8"))
    return {"completed": [], "results": []}


def save_progress(progress: dict):
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    PROGRESS_FILE.write_text(json.dumps(progress, ensure_ascii=False, indent=2), encoding="utf-8")


def run_evaluation():
    """主评测流程"""
    if not api_health():
        print("[ERROR] AI服务未运行, 请先启动 echo-write-ai 服务")
        sys.exit(1)

    progress = load_progress()
    completed_topics = set(progress["completed"])
    all_results = progress["results"]

    total = len(TEST_TOPICS)
    print("=" * 70)
    print(f"LLM量化评测 - {total}个话题批量测试")
    print(f"已完成: {len(completed_topics)}/{total}")
    print("=" * 70)
    print()

    for i, item in enumerate(TEST_TOPICS):
        topic = item["topic"]
        style = item.get("style", "literary")
        cat = item.get("category", "未知")

        if topic in completed_topics:
            print(f"[{i+1}/{total}] SKIP(已完成): {topic}")
            continue

        print()
        print("-" * 70)
        print(f"[{i+1}/{total}] TOPIC: {topic}  [{cat}]  style={style}")
        print("-" * 70)

        # Step 1: 生成有KB的文章
        print("  [1/3] 生成有知识库文章...")
        t0 = time.time()
        result_kb = generate_article(topic, style, use_kb=True)
        t1 = time.time()
        if result_kb.get("error"):
            print(f"  WARN 有KB文章生成失败: {result_kb['error']}")
            all_results.append({
                "topic": topic, "style": style, "category": cat,
                "error": f"KB生成失败: {result_kb['error']}",
                "timestamp": datetime.now().isoformat(),
            })
            progress["completed"].append(topic)
            save_progress(progress)
            continue
        print(f"  OK 有KB文章生成完成 ({t1-t0:.1f}s, {len(result_kb['content'])}字)")

        # Step 2: 生成无KB的文章
        print("  [2/3] 生成无知识库文章...")
        t0 = time.time()
        result_nokb = generate_article(topic, style, use_kb=False)
        t1 = time.time()
        if result_nokb.get("error"):
            print(f"  WARN 无KB文章生成失败: {result_nokb['error']}")
            all_results.append({
                "topic": topic, "style": style, "category": cat,
                "error": f"无KB生成失败: {result_nokb['error']}",
                "timestamp": datetime.now().isoformat(),
            })
            progress["completed"].append(topic)
            save_progress(progress)
            continue
        print(f"  OK 无KB文章生成完成 ({t1-t0:.1f}s, {len(result_nokb['content'])}字)")

        # Step 3: LLM量化评测
        print("  [3/3] LLM量化评测...")
        t0 = time.time()
        eval_result = evaluate_pair(
            topic, style,
            result_kb["content"], result_nokb["content"]
        )
        t1 = time.time()
        print(f"  OK 评测完成 ({t1-t0:.1f}s)")

        # 汇总记录
        record = {
            "topic": topic,
            "style": style,
            "category": cat,
            "timestamp": datetime.now().isoformat(),
            "kb_article": {
                "title": result_kb["title"],
                "content": result_kb["content"],
                "length": len(result_kb["content"]),
            },
            "nokb_article": {
                "title": result_nokb["title"],
                "content": result_nokb["content"],
                "length": len(result_nokb["content"]),
            },
            "evaluation": eval_result,
        }

        # 计算分数
        if "error" not in eval_result:
            scores_a = eval_result.get("a", {})
            scores_b = eval_result.get("b", {})
            avg_a = calc_avg(scores_a)
            avg_b = calc_avg(scores_b)
            record["kb_avg"] = avg_a
            record["nokb_avg"] = avg_b
            record["delta"] = round(avg_a - avg_b, 2)
            verdict = eval_result.get("verdict", "")
            winner = "KB" if avg_a > avg_b else ("NoKB" if avg_b > avg_a else "TIE")
            print(f"  SCORE KB={avg_a} vs NoKB={avg_b}  Delta={record['delta']}  Winner: {winner}")
            if verdict:
                print(f"  VERDICT: {verdict}")
        else:
            record["kb_avg"] = 0
            record["nokb_avg"] = 0
            record["delta"] = 0
            print(f"  WARN 评测异常: {eval_result.get('error', '未知')}")

        all_results.append(record)
        progress["completed"].append(topic)
        save_progress(progress)

        # 话题间隔, 避免API限流
        time.sleep(2)

    # 全部完成后保存最终结果
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    RESULTS_FILE.write_text(
        json.dumps(all_results, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print()
    print("=" * 70)
    print(f"评测完成! 结果已保存至: {RESULTS_FILE}")
    print("=" * 70)


def analyze_results():
    """分析已有结果并生成报告"""
    if not RESULTS_FILE.exists():
        print(f"[ERROR] 结果文件不存在: {RESULTS_FILE}")
        print("请先运行 python eval_llm_quality.py 生成结果")
        sys.exit(1)

    results = json.loads(RESULTS_FILE.read_text(encoding="utf-8"))
    valid = [r for r in results if "error" not in r and r.get("evaluation") and "error" not in r.get("evaluation", {})]
    errors = [r for r in results if "error" in r]

    print()
    print("=" * 70)
    print(f"结果分析: {len(valid)}有效 / {len(errors)}失败 / {len(results)}总计")
    print("=" * 70)

    if not valid:
        print("没有有效结果可供分析")
        return

    # 总体统计
    kb_avgs = [r["kb_avg"] for r in valid]
    nokb_avgs = [r["nokb_avg"] for r in valid]
    deltas = [r["delta"] for r in valid]

    kb_wins = sum(1 for d in deltas if d > 0)
    nokb_wins = sum(1 for d in deltas if d < 0)
    ties = sum(1 for d in deltas if d == 0)

    print()
    print("## 总体统计")
    print("| 指标 | KB增强 | 无KB | Delta |")
    print("|------|--------|------|-------|")
    print(f"| 平均分 | {sum(kb_avgs)/len(kb_avgs):.2f} | {sum(nokb_avgs)/len(nokb_avgs):.2f} | {sum(deltas)/len(deltas):+.2f} |")
    print(f"| 胜场 | {kb_wins} | {nokb_wins} | 平{ties} |")

    # 按类别统计
    print()
    print("## 按类别统计")
    categories = {}
    for r in valid:
        cat = r.get("category", "未知")
        if cat not in categories:
            categories[cat] = {"kb": [], "nokb": [], "delta": []}
        categories[cat]["kb"].append(r["kb_avg"])
        categories[cat]["nokb"].append(r["nokb_avg"])
        categories[cat]["delta"].append(r["delta"])

    print("| 类别 | 数量 | KB均分 | 无KB均分 | Delta均值 | KB胜 | 无KB胜 | 效果 |")
    print("|------|------|--------|----------|-----------|-------|--------|------|")
    for cat, data in sorted(categories.items()):
        c_kb_avg = sum(data["kb"]) / len(data["kb"])
        c_nokb_avg = sum(data["nokb"]) / len(data["nokb"])
        c_delta = sum(data["delta"]) / len(data["delta"])
        c_kb_w = sum(1 for d in data["delta"] if d > 0)
        c_nokb_w = sum(1 for d in data["delta"] if d < 0)
        if c_delta > 0.3:
            effect = "++ 提升"
        elif abs(c_delta) <= 0.3:
            effect = "~~ 持平"
        else:
            effect = "-- 降低"
        print(f"| {cat} | {len(data['kb'])} | {c_kb_avg:.2f} | {c_nokb_avg:.2f} | {c_delta:+.2f} | {c_kb_w} | {c_nokb_w} | {effect} |")

    # 按维度统计
    print()
    print("## 按维度统计")
    dims = ["style_match", "depth", "naturalness", "structure", "overall"]
    dim_scores = {d: {"kb": [], "nokb": [], "delta": []} for d in dims}
    for r in valid:
        ev = r["evaluation"]
        for d in dims:
            score_a = ev.get("a", {}).get(d, {}).get("score", 0)
            score_b = ev.get("b", {}).get(d, {}).get("score", 0)
            dim_scores[d]["kb"].append(score_a)
            dim_scores[d]["nokb"].append(score_b)
            dim_scores[d]["delta"].append(score_a - score_b)

    print("| 维度 | KB均分 | 无KB均分 | Delta | KB胜 | 无KB胜 | 效果 |")
    print("|------|--------|----------|-------|-------|--------|------|")
    for d in dims:
        d_kb = sum(dim_scores[d]["kb"]) / len(dim_scores[d]["kb"])
        d_nokb = sum(dim_scores[d]["nokb"]) / len(dim_scores[d]["nokb"])
        d_delta = sum(dim_scores[d]["delta"]) / len(dim_scores[d]["delta"])
        d_kb_w = sum(1 for x in dim_scores[d]["delta"] if x > 0)
        d_nokb_w = sum(1 for x in dim_scores[d]["delta"] if x < 0)
        if d_delta > 0.3:
            effect = "++ 提升"
        elif abs(d_delta) <= 0.3:
            effect = "~~ 持平"
        else:
            effect = "-- 降低"
        print(f"| {DIMENSION_LABELS[d]} | {d_kb:.2f} | {d_nokb:.2f} | {d_delta:+.2f} | {d_kb_w} | {d_nokb_w} | {effect} |")

    # 详细结果表
    print()
    print("## 各话题详细结果")
    print("| # | 话题 | 类别 | KB均分 | 无KB均分 | Delta | 胜者 | 判定 |")
    print("|---|------|------|--------|----------|-------|------|------|")
    for i, r in enumerate(valid):
        verdict = r.get("evaluation", {}).get("verdict", "")[:40]
        winner = "KB" if r["delta"] > 0 else ("NoKB" if r["delta"] < 0 else "TIE")
        print(f"| {i+1} | {r['topic']} | {r.get('category','?')} | {r['kb_avg']:.1f} | {r['nokb_avg']:.1f} | {r['delta']:+.1f} | {winner} | {verdict} |")

    # 异常记录
    if errors:
        print()
        print(f"## 异常记录 ({len(errors)}条)")
        for e in errors:
            print(f"- {e['topic']}: {e.get('error', '未知')}")

    # 生成Markdown报告
    generate_markdown_report(valid, errors, categories, dim_scores, dims)
    print()
    print(f"Markdown报告已保存至: {REPORT_FILE}")


def generate_markdown_report(valid, errors, categories, dim_scores, dims):
    """生成详细的Markdown评测报告"""
    kb_avgs = [r["kb_avg"] for r in valid]
    nokb_avgs = [r["nokb_avg"] for r in valid]
    deltas = [r["delta"] for r in valid]
    kb_wins = sum(1 for d in deltas if d > 0)
    nokb_wins = sum(1 for d in deltas if d < 0)
    ties = sum(1 for d in deltas if d == 0)

    lines = []
    lines.append("# LLM量化评测报告")
    lines.append("")
    lines.append(f"**生成时间**: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    lines.append(f"**有效评测**: {len(valid)} | **失败**: {len(errors)} | **总计**: {len(valid)+len(errors)}")
    lines.append("")

    # 结论摘要
    overall_delta = sum(deltas) / len(deltas) if deltas else 0
    if overall_delta > 0.5:
        conclusion = "**结论: 知识库显著提升文章质量**"
    elif overall_delta > 0.2:
        conclusion = "**结论: 知识库轻微提升文章质量**"
    elif overall_delta > -0.2:
        conclusion = "**结论: 知识库对文章质量影响不大 (持平)**"
    elif overall_delta > -0.5:
        conclusion = "**结论: 知识库轻微降低文章质量**"
    else:
        conclusion = "**结论: 知识库显著降低文章质量**"

    lines.append(f"## 结论")
    lines.append("")
    lines.append(conclusion)
    lines.append("")
    lines.append(f"- KB平均分: **{sum(kb_avgs)/len(kb_avgs):.2f}** / 10")
    lines.append(f"- 无KB平均分: **{sum(nokb_avgs)/len(nokb_avgs):.2f}** / 10")
    lines.append(f"- 平均差值: **{overall_delta:+.2f}**")
    lines.append(f"- KB胜: **{kb_wins}** | 无KB胜: **{nokb_wins}** | 平: **{ties}**")
    lines.append(f"- KB胜率: **{kb_wins/len(valid)*100:.1f}%**" if valid else "")

    lines.append("")
    lines.append("## 类别统计")
    lines.append("")
    lines.append("| 类别 | 数量 | KB均分 | 无KB均分 | Delta均值 | KB胜 | 无KB胜 | 效果 |")
    lines.append("|------|------|--------|----------|-----------|-------|--------|------|")
    for cat, data in sorted(categories.items()):
        c_kb_avg = sum(data["kb"]) / len(data["kb"])
        c_nokb_avg = sum(data["nokb"]) / len(data["nokb"])
        c_delta = sum(data["delta"]) / len(data["delta"])
        c_kb_w = sum(1 for d in data["delta"] if d > 0)
        c_nokb_w = sum(1 for d in data["delta"] if d < 0)
        if c_delta > 0.3:
            effect = "++ 提升"
        elif abs(c_delta) <= 0.3:
            effect = "~~ 持平"
        else:
            effect = "-- 降低"
        lines.append(f"| {cat} | {len(data['kb'])} | {c_kb_avg:.2f} | {c_nokb_avg:.2f} | {c_delta:+.2f} | {c_kb_w} | {c_nokb_w} | {effect} |")

    lines.append("")
    lines.append("## 维度统计")
    lines.append("")
    lines.append("| 维度 | KB均分 | 无KB均分 | Delta | KB胜 | 无KB胜 | 效果 |")
    lines.append("|------|--------|----------|-------|-------|--------|------|")
    for d in dims:
        d_kb = sum(dim_scores[d]["kb"]) / len(dim_scores[d]["kb"])
        d_nokb = sum(dim_scores[d]["nokb"]) / len(dim_scores[d]["nokb"])
        d_delta = sum(dim_scores[d]["delta"]) / len(dim_scores[d]["delta"])
        d_kb_w = sum(1 for x in dim_scores[d]["delta"] if x > 0)
        d_nokb_w = sum(1 for x in dim_scores[d]["delta"] if x < 0)
        if d_delta > 0.3:
            effect = "++ 提升"
        elif abs(d_delta) <= 0.3:
            effect = "~~ 持平"
        else:
            effect = "-- 降低"
        lines.append(f"| {DIMENSION_LABELS[d]} | {d_kb:.2f} | {d_nokb:.2f} | {d_delta:+.2f} | {d_kb_w} | {d_nokb_w} | {effect} |")

    lines.append("")
    lines.append("## 各话题详情")
    lines.append("")
    for i, r in enumerate(valid):
        verdict = r.get("evaluation", {}).get("verdict", "")
        if r["delta"] > 0:
            winner = "++KB"
        elif r["delta"] < 0:
            winner = "--NoKB"
        else:
            winner = "~~TIE"
        lines.append(f"### {i+1}. {r['topic']} [{r.get('category','?')}]")
        lines.append("")
        lines.append(f"- **KB均分**: {r['kb_avg']:.1f} | **无KB均分**: {r['nokb_avg']:.1f} | **Delta**: {r['delta']:+.1f} -> {winner}")
        lines.append(f"- **判定**: {verdict}")
        lines.append(f"- **KB文章长度**: {r['kb_article']['length']}字 | **无KB文章长度**: {r['nokb_article']['length']}字")

        ev = r.get("evaluation", {})
        lines.append("")
        lines.append("| 维度 | KB得分 | KB点评 | 无KB得分 | 无KB点评 |")
        lines.append("|------|--------|--------|----------|----------|")
        for d in dims:
            a_score = ev.get("a", {}).get(d, {}).get("score", "?")
            a_comment = ev.get("a", {}).get(d, {}).get("comment", "")[:40]
            b_score = ev.get("b", {}).get(d, {}).get("score", "?")
            b_comment = ev.get("b", {}).get(d, {}).get("comment", "")[:40]
            lines.append(f"| {DIMENSION_LABELS[d]} | {a_score} | {a_comment} | {b_score} | {b_comment} |")
        lines.append("")

    # 改进建议
    lines.append("## 评测系统改进建议")
    lines.append("")
    lines.append("基于本次评测的经验, 以下是可以迭代优化的方向:")
    lines.append("")
    lines.append("1. **评测一致性校准**: 同一对文章多次评测取均值, 减少LLM随机性干扰")
    lines.append("2. **评测维度细化**: 增加'事实准确性''创意性''信息密度'等维度")
    lines.append("3. **评测锚定**: 引入标准参考文章作为评分锚点, 减少分数漂移")
    lines.append("4. **知识库检索质量评估**: 记录每次检索到的参考文章及匹配分数, 分析KB是否真的'命中'了相关内容")
    lines.append("5. **盲评模式**: 不告诉LLM哪篇是有KB的, 消除标签偏见")
    lines.append("6. **字数控制**: 确保两篇文章长度相近, 避免长度偏差影响评分")
    lines.append("7. **多模型交叉验证**: 用不同模型评测同一对文章, 取一致性结果")

    REPORT_FILE.parent.mkdir(parents=True, exist_ok=True)
    REPORT_FILE.write_text("\n".join(lines), encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description="LLM量化评测批量测试")
    parser.add_argument("--resume", action="store_true", help="从断点继续")
    parser.add_argument("--analyze", action="store_true", help="仅分析已有结果")
    parser.add_argument("--topic", type=str, help="仅测试指定话题 (用于调试)")
    args = parser.parse_args()

    if args.analyze:
        analyze_results()
        return

    if args.topic:
        # 单话题调试模式
        if not api_health():
            print("[ERROR] AI服务未运行")
            sys.exit(1)
        topic = args.topic
        print(f"单话题调试: {topic}")
        r_kb = generate_article(topic, "literary", True)
        r_nokb = generate_article(topic, "literary", False)
        if r_kb.get("error") or r_nokb.get("error"):
            print(f"生成失败: kb={r_kb.get('error')} nokb={r_nokb.get('error')}")
            return
        ev = evaluate_pair(topic, "literary", r_kb["content"], r_nokb["content"])
        print(json.dumps(ev, ensure_ascii=False, indent=2))
        return

    run_evaluation()
    analyze_results()


if __name__ == "__main__":
    main()
