"""入口：python -m brief.main [--no-ai] [--no-notify] [--dry-run] [--ignore-seen] [--only a,b]"""
from __future__ import annotations

import argparse
import json
import logging
import os
import shutil
import sys
from collections import OrderedDict
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import yaml

from . import collect, notifier, render, security
from .summarize import Summarizer

ROOT = Path(__file__).resolve().parent.parent
log = logging.getLogger("musebrief")


def load_dotenv() -> None:
    f = ROOT / ".env"
    if f.exists():
        for line in f.read_text(encoding="utf-8").splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip().strip('"'))


def interleave(items: list[collect.Item]) -> list[collect.Item]:
    groups: OrderedDict[str, list] = OrderedDict()
    for it in items:
        groups.setdefault(it.source, []).append(it)
    for g in groups.values():
        g.sort(key=lambda i: (i.score, i.published.timestamp() if i.published else 0), reverse=True)
    out, lists = [], list(groups.values())
    while any(lists):
        for g in lists:
            if g:
                out.append(g.pop(0))
    return out


def reset_if_cloned_repo(dry_run: bool) -> None:
    """当新用户通过 Use this template / Fork 在自己的仓库首次运行 Actions 时，自动清空旧历史数据。"""
    cur_repo = os.getenv("GITHUB_REPOSITORY", "").strip()
    if not cur_repo or dry_run:
        return
    meta_file = ROOT / "data" / "repo_meta.json"
    recorded = ""
    if meta_file.exists():
        try:
            recorded = str(json.loads(meta_file.read_text(encoding="utf-8")).get("repo") or "").strip()
        except Exception:
            recorded = ""
    if recorded and recorded != cur_repo:
        log.info("检测到新仓库（%s），正在清空模板继承的历史简报数据…", cur_repo)
        shutil.rmtree(ROOT / "data" / "briefs", ignore_errors=True)
        for p in (ROOT / "briefs").glob("20*"):
            shutil.rmtree(p, ignore_errors=True)
        seen_file = ROOT / "data" / "seen.json"
        if seen_file.exists():
            seen_file.unlink()
    if recorded != cur_repo:
        meta_file.parent.mkdir(parents=True, exist_ok=True)
        meta_file.write_text(json.dumps({"repo": cur_repo}, ensure_ascii=False, indent=2), encoding="utf-8")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-ai", action="store_true", help="不调用 AI，只输出原文列表")
    ap.add_argument("--no-notify", action="store_true", help="不发送邮件/Bark/Webhook 通知")
    ap.add_argument("--no-email", action="store_true", help="同 --no-notify（兼容参数）")
    ap.add_argument("--dry-run", action="store_true", help="不写入去重记录与 repo_meta")
    ap.add_argument("--ignore-seen", action="store_true", help="忽略去重记录")
    ap.add_argument("--only", help="只跑指定板块 id，逗号分隔")
    args = ap.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    load_dotenv()

    cfg_path = ROOT / "config.yaml"
    raw_cfg = cfg_path.read_text(encoding="utf-8")
    issues = security.scan_config_text(raw_cfg)
    if issues:
        log.error("安全检查未通过，已终止运行：")
        for msg in issues:
            log.error("  - %s", msg)
        sys.exit(2)

    cfg = yaml.safe_load(raw_cfg) or {}
    reset_if_cloned_repo(args.dry_run)

    tz = ZoneInfo(cfg.get("timezone", "Asia/Shanghai"))
    now = datetime.now(tz)
    am = now.hour < 14
    bid = f"{now:%Y-%m-%d}-{'am' if am else 'pm'}"

    seen_file = ROOT / "data" / "seen.json"
    seen: dict = json.loads(seen_file.read_text(encoding="utf-8")) if seen_file.exists() else {}
    cutoff = (now - timedelta(days=int(cfg.get("dedup_days", 14)))).isoformat()
    seen = {k: v for k, v in seen.items() if v >= cutoff}

    cur_brief_file = ROOT / "data" / "briefs" / f"{bid}.json"
    if cur_brief_file.exists():
        try:
            cur_data = json.loads(cur_brief_file.read_text(encoding="utf-8"))
            for sec_data in cur_data.get("sections", []):
                for item_data in sec_data.get("items", []):
                    url = item_data.get("url")
                    if url:
                        seen.pop(collect.Item(title="", url=url, source="").key, None)
        except Exception as exc:
            log.warning("读取当期历史简报失败：%s", security.redact(exc))

    ignore_seen = args.ignore_seen or os.getenv("IGNORE_SEEN", "").lower() == "true"

    ai = Summarizer(cfg, tz)
    if args.no_ai:
        ai.enabled = False
    log.info("AI 总结：%s", f"开启 ({ai.model})" if ai.enabled else "关闭")

    only = set(args.only.split(",")) if args.only else None
    ctx = {"tz": tz, "lookback_hours": int(cfg.get("lookback_hours", 48))}
    run_keys, run_titles, errors, sections = set(), set(), [], []

    for sec in cfg.get("sections", []):
        if only and sec.get("id") not in only:
            continue
        items, facts, errs = collect.collect_section(sec, ctx)
        errors += [security.redact(x) for x in errs]
        fresh = []
        for it in items:
            if (not ignore_seen and it.key in seen) or it.key in run_keys or (it.title_key and it.title_key in run_titles):
                continue
            run_keys.add(it.key)
            run_titles.add(it.title_key)
            fresh.append(it)
        candidates = interleave(fresh)[: int(cfg.get("max_candidates", 45))]
        log.info("[%s] 抓到 %d 条，新内容 %d 条，候选 %d 条", sec["id"], len(items), len(fresh), len(candidates))
        result = ai.pick(sec, candidates, facts)
        rows = []
        for r in result["items"]:
            it = r["item"]
            seen[it.key] = now.isoformat()
            rows.append({
                "title": it.title,
                "title_zh": r["title_zh"],
                "summary": r["summary"],
                "url": it.url,
                "source": it.source,
                "published": it.published.isoformat() if it.published else None,
                "published_local": it.published.astimezone(tz).strftime("%m-%d %H:%M") if it.published else "",
                "meta": it.meta,
            })
        sections.append({
            "id": sec["id"],
            "title": sec["title"],
            "emoji": sec.get("emoji", ""),
            "overview": result["overview"],
            "facts": facts,
            "items": rows,
        })

    brief = {
        "id": bid,
        "date": f"{now:%Y-%m-%d}",
        "edition": "早报" if am else "晚报",
        "generated_at": now.isoformat(timespec="seconds"),
        "generated_local": f"{now:%Y-%m-%d %H:%M}",
        "ai": ai.enabled,
        "highlights": ai.highlights(sections),
        "sections": sections,
        "errors": [security.redact(x) for x in (errors + ai.errors)],
    }

    # ---------- 写文件：Markdown + 自动更新 MUSE.md + 结构化 JSON
    data_dir = ROOT / "data" / "briefs"
    md_dir = ROOT / "briefs" / bid[:4] / bid[5:7]
    data_dir.mkdir(parents=True, exist_ok=True)
    md_dir.mkdir(parents=True, exist_ok=True)
    (data_dir / f"{bid}.json").write_text(json.dumps(brief, ensure_ascii=False, indent=1), encoding="utf-8")
    md = render.to_markdown(brief, cfg)
    (md_dir / f"{bid}.md").write_text(md, encoding="utf-8")
    (ROOT / "briefs" / "latest.md").write_text(md, encoding="utf-8")
    (ROOT / "MUSE.md").write_text(render.to_muse_markdown(cfg), encoding="utf-8")

    all_briefs = sorted(
        (json.loads(p.read_text(encoding="utf-8")) for p in data_dir.glob("*.json")),
        key=lambda b: b["id"],
        reverse=True,
    )
    (ROOT / "briefs" / "INDEX.md").write_text(render.index_markdown(all_briefs, cfg), encoding="utf-8")
    if not args.dry_run:
        seen_file.write_text(json.dumps(seen, ensure_ascii=False, indent=0, sort_keys=True), encoding="utf-8")

    # ---------- 网页
    site_url = os.getenv("SITE_URL", "")
    render.build_site(all_briefs, cfg, ROOT / "_site", ROOT / "static", site_url)
    log.info("网页已生成到 _site/（含定制页 setup.html）")

    # ---------- 多渠道通知
    skip_notify = args.no_notify or args.no_email or os.getenv("SEND_NOTIFY", os.getenv("SEND_EMAIL", "true")).lower() == "false"
    if not skip_notify:
        notifier.notify_all(brief, cfg, render.to_email_html(brief, cfg, site_url), md, site_url)

    total = sum(len(s["items"]) for s in sections)
    log.info("完成：%s，共 %d 条，失败的信息源 %d 个", bid, total, len(brief["errors"]))


if __name__ == "__main__":
    main()
