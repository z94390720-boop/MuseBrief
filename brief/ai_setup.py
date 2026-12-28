"""一句话定制关注领域 / 一键套用预设模板：
python -m brief.ai_setup --preset general
python -m brief.ai_setup --topics "新能源汽车, AI 工具, 全球财经, 英超"
"""
from __future__ import annotations

import argparse
import json
import logging
import re
import sys
from pathlib import Path

import requests
import yaml

from . import render, security
from .summarize import resolve_ai_config

ROOT = Path(__file__).resolve().parent.parent
PRESETS_DIR = ROOT / "presets"
log = logging.getLogger("musebrief")

# 内置频道目录（无 AI Key 时也能按关键词自动匹配）
CHANNEL_CATALOG: list[dict] = [
    {
        "match": ("新闻", "国际", "全球", "热点", "时事", "world", "news"),
        "section": {
            "id": "world", "title": "全球要闻", "emoji": "🌍", "max_items": 8,
            "ai_hint": "挑选全球最重要的政治、经济与社会大事，合并重复报道。",
            "sources": [
                {"type": "rss", "name": "BBC World", "url": "https://feeds.bbci.co.uk/news/world/rss.xml"},
                {"type": "rss", "name": "New York Times", "url": "https://rss.nytimes.com/services/xml/rss/nyt/World.xml"},
                {"type": "rss", "name": "NPR", "url": "https://feeds.npr.org/1004/rss.xml"},
            ],
        },
    },
    {
        "match": ("ai", "人工智能", "科技", "大模型", "tech", "芯片", "数码"),
        "section": {
            "id": "tech", "title": "AI 与前沿科技", "emoji": "🤖", "max_items": 10,
            "ai_hint": "优先 AI 模型、重要产品与科技行业动态，过滤营销软文。",
            "sources": [
                {"type": "hackernews", "min_points": 180, "limit": 35},
                {"type": "rss", "name": "TechCrunch", "url": "https://techcrunch.com/feed/"},
                {"type": "rss", "name": "The Verge AI", "url": "https://www.theverge.com/rss/ai-artificial-intelligence/index.xml", "lookback_hours": 96},
                {"type": "rss", "name": "IT之家", "url": "https://www.ithome.com/rss/", "lookback_hours": 24},
            ],
        },
    },
    {
        "match": ("财经", "股票", "美股", "a股", "港股", "基金", "汇率", "黄金", "加密", "比特币", "btc", "finance", "market", "经济"),
        "section": {
            "id": "market", "title": "金融市场与汇率", "emoji": "📈", "max_items": 6,
            "ai_hint": "总结市场行情、汇率与宏观政策变化，写出关键涨跌幅。",
            "sources": [
                {"type": "market", "symbols": ["SP500", "NASDAQ", "HSI", "SSE", "GOLD", "BTC"], "fx": ["CNY", "EUR", "HKD", "JPY"]},
                {"type": "rss", "name": "BBC Business", "url": "https://feeds.bbci.co.uk/news/business/rss.xml"},
            ],
        },
    },
    {
        "match": ("开源", "github", "编程", "程序员", "代码", "开发", "developer", "open source"),
        "section": {
            "id": "github", "title": "开源与开发者", "emoji": "⭐", "max_items": 8,
            "ai_hint": "用一句话说明项目用途与热门原因。",
            "sources": [
                {"type": "github_trending", "since": "daily", "limit": 25},
                {"type": "rss", "name": "V2EX", "url": "https://www.v2ex.com/index.xml", "lookback_hours": 48},
            ],
        },
    },
    {
        "match": ("论文", "学术", "科研", "arxiv", "paper", "research"),
        "section": {
            "id": "papers", "title": "学术与科研论文", "emoji": "📄", "max_items": 8,
            "lookback_hours": 120,
            "ai_hint": "挑选有影响力的研究，用通俗中文总结核心贡献。",
            "sources": [
                {"type": "hf_papers", "limit": 25},
                {"type": "arxiv", "categories": ["cs.AI", "cs.LG", "cs.CL", "cs.CV"], "limit": 40},
            ],
        },
    },
    {
        "match": ("nba", "篮球"),
        "section": {
            "id": "nba", "title": "NBA 赛场速递", "emoji": "🏀", "max_items": 8,
            "ai_hint": "关注重要赛果、球员数据、交易与伤病消息。",
            "sources": [
                {"type": "espn_sports", "league": "nba"},
                {"type": "rss", "name": "CBS Sports NBA", "url": "https://www.cbssports.com/rss/headlines/nba/"},
            ],
        },
    },
    {
        "match": ("足球", "英超", "欧冠", "西甲", "soccer", "football", "epl", "ucl"),
        "section": {
            "id": "soccer", "title": "足球联赛速递", "emoji": "⚽", "max_items": 8,
            "ai_hint": "汇总焦点比赛结果、积分形势与转会消息。",
            "sources": [
                {"type": "espn_sports", "league": "epl"},
                {"type": "espn_sports", "league": "ucl"},
                {"type": "keywords", "when": "2d", "per_query": 8, "queries": ["英超 欧冠 西甲 足球"]},
            ],
        },
    },
    {
        "match": ("健康", "养生", "医学", "营养", "睡眠", "health"),
        "section": {
            "id": "health", "title": "健康与生活", "emoji": "🌱", "max_items": 6,
            "ai_hint": "筛选可信的健康科普与实用生活资讯。",
            "sources": [
                {"type": "rss", "name": "BBC Health", "url": "https://feeds.bbci.co.uk/news/health/rss.xml", "lookback_hours": 72},
            ],
        },
    },
]

_ALLOWED_SOURCE_TYPES = {"rss", "keywords", "market", "hackernews", "github_trending", "hf_papers", "arxiv", "espn_sports"}


def _validate_sections(sections: list[dict]) -> list[dict]:
    clean: list[dict] = []
    used_ids: set[str] = set()
    for i, sec in enumerate(sections, 1):
        if not isinstance(sec, dict):
            continue
        title = security.sanitize_external_text(sec.get("title"), 40)
        if not title:
            continue
        sid = re.sub(r"[^a-z0-9_]+", "_", str(sec.get("id") or f"topic_{i}").lower()).strip("_") or f"topic_{i}"
        while sid in used_ids:
            sid = f"{sid}_{i}"
        used_ids.add(sid)
        valid_sources = []
        for src in sec.get("sources") or []:
            if not isinstance(src, dict):
                continue
            st = str(src.get("type") or "").strip()
            if st not in _ALLOWED_SOURCE_TYPES:
                continue
            if st == "rss" and not security.is_safe_public_url(src.get("url"), resolve_dns=False):
                continue
            valid_sources.append(src)
        if not valid_sources:
            valid_sources.append({"type": "keywords", "when": "3d", "per_query": 10, "queries": [title]})
        row = {
            "id": sid,
            "title": title,
            "emoji": security.sanitize_external_text(sec.get("emoji") or "🔖", 4) or "🔖",
            "max_items": max(3, min(15, int(sec.get("max_items") or 8))),
            "ai_hint": security.sanitize_external_text(sec.get("ai_hint") or "精选权威、时效性强的核心信息。", 200),
            "sources": valid_sources,
        }
        if sec.get("lookback_hours"):
            row["lookback_hours"] = max(12, min(240, int(sec["lookback_hours"])))
        clean.append(row)
    return clean


def _rule_based_sections(topics_text: str) -> list[dict]:
    parts = [p.strip() for p in re.split(r"[,，、;；\n]+", topics_text) if p.strip()]
    sections: list[dict] = []
    matched_ids: set[str] = set()
    for part in parts:
        low = part.lower()
        hit_any = False
        for entry in CHANNEL_CATALOG:
            if any(k in low for k in entry["match"]):
                sec = json.loads(json.dumps(entry["section"]))
                if sec["id"] not in matched_ids:
                    matched_ids.add(sec["id"])
                    sections.append(sec)
                hit_any = True
        if not hit_any:
            sections.append({
                "id": f"custom_{len(sections) + 1}",
                "title": part[:24],
                "emoji": "🔖",
                "max_items": 8,
                "ai_hint": f"围绕「{part}」筛选权威、时效性强的新鲜资讯，合并重复报道。",
                "sources": [{"type": "keywords", "when": "3d", "per_query": 10, "queries": [part]}],
            })
    return _validate_sections(sections)


def _ai_generate_sections(topics_text: str, cfg: dict) -> list[dict]:
    key, base, model = resolve_ai_config(cfg)
    if not key or not security.is_safe_public_url(base):
        log.info("未配置 AI Key，使用内置频道匹配 + 关键词监控自动生成配置")
        return _rule_based_sections(topics_text)

    prompt = (
        "请根据用户的关注领域，生成 MuseBrief 的 sections 配置 JSON。\n"
        f"用户描述：{topics_text}\n\n"
        "可用 source type：\n"
        '- {"type": "keywords", "when": "2d"|"3d", "per_query": 10, "queries": ["中英文关键词1", "关键词2"]}\n'
        '- {"type": "market", "symbols": ["SP500","NASDAQ","HSI","SSE","GOLD","BTC"], "fx": ["CNY","EUR","HKD","JPY"]}\n'
        '- {"type": "espn_sports", "league": "nba"|"epl"|"ucl"|"laliga", "teams": []}\n'
        '- {"type": "hackernews", "min_points": 180, "limit": 35}\n'
        '- {"type": "github_trending", "since": "daily", "limit": 25}\n'
        '- {"type": "hf_papers", "limit": 25}\n'
        '- {"type": "arxiv", "categories": ["cs.AI","cs.LG"], "limit": 40}\n'
        '- 可选公认权威公开 RSS（仅限确信存在且公开可访问的 https 地址，不确定请直接用 keywords！）\n\n'
        "要求：\n"
        "1. 拆分成 3-7 个清晰板块；严禁包含任何密码、密钥或邮箱。\n"
        '2. 只输出合法 JSON：{"sections": [{"id": "英文id", "title": "中文标题", "emoji": "一个emoji", "max_items": 8, "ai_hint": "筛选提示", "sources": [...]}]}'
    )
    try:
        r = requests.post(
            f"{base}/chat/completions",
            headers={"Authorization": f"Bearer {key}"},
            json={
                "model": model,
                "messages": [
                    {"role": "system", "content": "你是资讯订阅配置助手，只输出合法 JSON。"},
                    {"role": "user", "content": prompt},
                ],
                "temperature": 0.2,
                "max_tokens": 2500,
                "response_format": {"type": "json_object"},
            },
            timeout=120,
        )
        r.raise_for_status()
        raw = r.json()["choices"][0]["message"]["content"]
        raw = re.sub(r"^```(?:json)?|```$", "", raw.strip(), flags=re.M).strip()
        data = json.loads(raw[raw.find("{") : raw.rfind("}") + 1])
        sections = _validate_sections(data.get("sections") or [])
        if sections:
            return sections
    except Exception as exc:
        log.warning("AI 生成配置失败，改用内置规则匹配：%s", security.redact(exc))
    return _rule_based_sections(topics_text)


def _save_cfg(cfg: dict) -> None:
    dumped = yaml.safe_dump(cfg, allow_unicode=True, sort_keys=False, width=100)
    issues = security.scan_config_text(dumped)
    if issues:
        for msg in issues:
            log.error("安全拦截：%s", msg)
        sys.exit(2)
    header = (
        "# ============================================================\n"
        "#  MuseBrief 配置文件 —— 可直接编辑或通过网页「定制领域」重新生成\n"
        "#  ⚠️ 安全提示：请勿填写 API Key、密码、Webhook 或私人邮箱\n"
        "# ============================================================\n\n"
    )
    (ROOT / "config.yaml").write_text(header + dumped, encoding="utf-8")
    (ROOT / "MUSE.md").write_text(render.to_muse_markdown(cfg), encoding="utf-8")
    log.info("已更新 config.yaml 和 MUSE.md（共 %d 个板块）", len(cfg.get("sections", [])))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--preset", help="预设模板名：general / tech-developer / finance-business / academic-research / sports-entertainment")
    ap.add_argument("--topics", help="用自然语言描述你想关注的领域")
    ap.add_argument("--title", help="可选：自定义简报名称")
    ap.add_argument("--timezone", help="可选：时区，例如 Asia/Shanghai 或 America/Los_Angeles")
    args = ap.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    preset = (args.preset or "").strip()
    topics = (args.topics or "").strip()

    if topics:
        issues = security.scan_config_text(topics)
        if issues:
            log.error("输入内容触发安全检查，已取消：%s", "; ".join(issues))
            sys.exit(2)
        base_cfg = yaml.safe_load((ROOT / "config.yaml").read_text(encoding="utf-8")) or {}
        base_cfg["expose_profile_in_muse"] = False
        base_cfg["sections"] = _ai_generate_sections(topics, base_cfg)
        if args.title and args.title.strip():
            base_cfg["site_title"] = security.sanitize_external_text(args.title, 30)
        if args.timezone and args.timezone.strip():
            base_cfg["timezone"] = args.timezone.strip()
        _save_cfg(base_cfg)
        return

    if preset:
        target = PRESETS_DIR / f"{preset}.yaml"
        if not target.is_file():
            log.error("未找到预设模板：%s", preset)
            sys.exit(1)
        cfg = yaml.safe_load(target.read_text(encoding="utf-8")) or {}
        if args.title and args.title.strip():
            cfg["site_title"] = security.sanitize_external_text(args.title, 30)
        if args.timezone and args.timezone.strip():
            cfg["timezone"] = args.timezone.strip()
        cfg["expose_profile_in_muse"] = False
        _save_cfg(cfg)
        return

    ap.error("请至少提供 --preset 或 --topics")


if __name__ == "__main__":
    main()
