"""全领域信息收集器：支持关键词监控、RSS、行情汇率、多联赛体育比分、HN、GitHub、论文。"""
from __future__ import annotations

import hashlib
import logging
import os
import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qsl, quote, quote_plus, urlencode, urlsplit, urlunsplit
from zoneinfo import ZoneInfo

import feedparser
import requests
from bs4 import BeautifulSoup

from . import security

log = logging.getLogger("musebrief")

UA = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0 Safari/537.36 MuseBrief/1.0"
)
session = requests.Session()
session.headers.update({"User-Agent": UA, "Accept-Language": "en-US,en;q=0.9,zh-CN;q=0.8"})
TIMEOUT = 25


# ----------------------------------------------------------------- 数据结构
@dataclass
class Item:
    title: str
    url: str
    source: str
    snippet: str = ""
    published: datetime | None = None
    score: float = 0.0
    meta: dict = field(default_factory=dict)

    @property
    def key(self) -> str:
        return hashlib.sha1(normalize_url(self.url).encode()).hexdigest()[:16]

    @property
    def title_key(self) -> str:
        return re.sub(r"[\W_]+", "", self.title.lower())[:60]


_DROP_PARAMS = {"ref", "fbclid", "gclid", "guccounter", "cmpid", "ito", "src"}


def normalize_url(url: str) -> str:
    try:
        p = urlsplit(url.strip())
        query = [
            (k, v)
            for k, v in parse_qsl(p.query)
            if not k.lower().startswith("utm_") and k.lower() not in _DROP_PARAMS
        ]
        host = p.netloc.lower().removeprefix("www.")
        return urlunsplit(("https", host, p.path.rstrip("/"), urlencode(query), ""))
    except Exception:
        return url


def _struct_dt(st) -> datetime | None:
    try:
        return datetime(*st[:6], tzinfo=timezone.utc) if st else None
    except Exception:
        return None


def _iso_dt(s: str | None) -> datetime | None:
    if not s:
        return None
    try:
        dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except Exception:
        return None


def _get(url: str, validate_dns: bool = False, **kw) -> requests.Response:
    if not security.is_safe_public_url(url, resolve_dns=validate_dns):
        raise ValueError("已拦截不安全或非公网 URL")
    r = session.get(url, timeout=TIMEOUT, **kw)
    if not security.is_safe_public_url(r.url):
        raise ValueError("重定向目标非安全公网 URL，已拦截")
    r.raise_for_status()
    return r


# ----------------------------------------------------------------- 1. RSS / Atom
def fetch_rss(src: dict, ctx: dict) -> list[Item]:
    url = str(src.get("url") or "").strip()
    if not security.is_safe_public_url(url, resolve_dns=True):
        raise ValueError("自定义 RSS 地址未通过安全校验（仅允许公开 http/https 域名）")
    resp = _get(url, validate_dns=True)
    feed = feedparser.parse(resp.content)
    name = security.sanitize_external_text(src.get("name") or feed.feed.get("title") or "RSS", 60)
    items: list[Item] = []
    for e in feed.entries[: src.get("limit", 40)]:
        title = security.sanitize_external_text(e.get("title"), 300)
        link = str(e.get("link") or "").strip()
        if not title or not security.is_safe_public_url(link):
            continue
        items.append(
            Item(
                title=title,
                url=link,
                source=name,
                snippet=security.sanitize_external_text(e.get("summary") or e.get("description"), 420),
                published=_struct_dt(e.get("published_parsed") or e.get("updated_parsed")),
            )
        )
    return items


# ----------------------------------------------------------------- 2. 任意关键词监控（兼容 google_news）
def fetch_keywords(src: dict, ctx: dict) -> list[Item]:
    queries = [str(q).strip() for q in src.get("queries", []) if str(q).strip()]
    if not queries:
        return []
    items, errors = [], []
    when = str(src.get("when", "2d")).strip() or "2d"
    for q in queries:
        zh = bool(re.search(r"[\u4e00-\u9fff]", q))
        hl, gl, ceid = ("zh-CN", "CN", "CN:zh-Hans") if zh else ("en-US", "US", "US:en")
        url = (
            f"https://news.google.com/rss/search?q={quote_plus(f'{q} when:{when}')}"
            f"&hl={hl}&gl={gl}&ceid={ceid}"
        )
        try:
            feed = feedparser.parse(_get(url).content)
        except Exception as exc:
            errors.append(f"{q}: {security.redact(exc)}")
            continue
        for e in feed.entries[: src.get("per_query", 10)]:
            publisher = security.sanitize_external_text((e.get("source") or {}).get("title") or "资讯聚合", 60)
            title = security.sanitize_external_text(e.get("title"), 300)
            link = str(e.get("link") or "").strip()
            if not title or not security.is_safe_public_url(link):
                continue
            if publisher and title.endswith(f" - {publisher}"):
                title = title[: -len(publisher) - 3]
            items.append(
                Item(
                    title=title,
                    url=link,
                    source=publisher,
                    published=_struct_dt(e.get("published_parsed")),
                    meta={"query": q},
                )
            )
    if errors and not items:
        raise RuntimeError("; ".join(errors))
    return items


# ----------------------------------------------------------------- 3. 财经行情与汇率快照
_SYMBOL_ALIASES: dict[str, tuple[str, str]] = {
    "SP500": ("^GSPC", "标普500"),
    "NASDAQ": ("^IXIC", "纳斯达克"),
    "DJI": ("^DJI", "道琼斯"),
    "HSI": ("^HSI", "恒生指数"),
    "SSE": ("000001.SS", "上证指数"),
    "CSI300": ("000300.SS", "沪深300"),
    "N225": ("^N225", "日经225"),
    "GOLD": ("GC=F", "现货黄金"),
    "OIL": ("CL=F", "WTI原油"),
    "BTC": ("BTC-USD", "比特币 BTC"),
    "ETH": ("ETH-USD", "以太坊 ETH"),
    "SOL": ("SOL-USD", "Solana SOL"),
    "DXY": ("DX-Y.NYB", "美元指数"),
}


def _resolve_symbol(entry) -> tuple[str, str]:
    if isinstance(entry, dict):
        raw_sym = str(entry.get("symbol") or "").strip()
        sym, default_name = _SYMBOL_ALIASES.get(raw_sym.upper(), (raw_sym, raw_sym))
        name = security.sanitize_external_text(entry.get("name") or default_name, 40)
        return sym, name
    raw_sym = str(entry).strip()
    return _SYMBOL_ALIASES.get(raw_sym.upper(), (raw_sym, raw_sym))


def _fetch_yahoo_quote(sym: str) -> tuple[float, float | None] | None:
    enc = quote(sym, safe="")
    for host in ("https://query1.finance.yahoo.com", "https://query2.finance.yahoo.com"):
        url = f"{host}/v8/finance/chart/{enc}?interval=1d&range=5d"
        if not security.is_safe_public_url(url):
            continue
        try:
            r = requests.get(
                url,
                headers={"User-Agent": "Mozilla/5.0", "Accept": "application/json"},
                timeout=TIMEOUT,
            )
            if r.status_code != 200:
                continue
            result = ((r.json().get("chart") or {}).get("result") or [None])[0]
            if not result:
                continue
            meta = result.get("meta") or {}
            price = meta.get("regularMarketPrice")
            if price is None:
                continue
            prev = meta.get("chartPreviousClose") or meta.get("previousClose")
            return float(price), (float(prev) if prev else None)
        except Exception:
            continue
    return None


def _fetch_coinbase_spot(sym: str) -> float | None:
    if not sym.upper().endswith("-USD"):
        return None
    url = f"https://api.coinbase.com/v2/prices/{quote(sym.upper(), safe='')}/spot"
    if not security.is_safe_public_url(url):
        return None
    try:
        r = requests.get(url, headers={"User-Agent": "Mozilla/5.0", "Accept": "application/json"}, timeout=TIMEOUT)
        if r.status_code == 200:
            amt = ((r.json().get("data")) or {}).get("amount")
            return float(amt) if amt is not None else None
    except Exception:
        return None
    return None


def fetch_market(src: dict, ctx: dict) -> list[Item]:
    facts: list[str] = ctx["facts"]
    quotes: list[str] = []
    for entry in src.get("symbols", []):
        sym, name = _resolve_symbol(entry)
        if not sym:
            continue
        try:
            res = _fetch_yahoo_quote(sym)
            if res is None:
                spot = _fetch_coinbase_spot(sym)
                if spot is not None:
                    res = (spot, None)
            if res is None:
                continue
            price_f, prev = res
            fmt_p = f"{price_f:,.2f}" if price_f >= 1 else f"{price_f:.4f}"
            if prev:
                pct = (price_f - prev) / prev * 100.0
                arrow = "📈" if pct > 0 else ("📉" if pct < 0 else "➖")
                quotes.append(f"{name} {fmt_p}（{arrow} {pct:+.2f}%）")
            else:
                quotes.append(f"{name} {fmt_p}")
        except Exception as exc:
            log.warning("Market symbol %s failed: %s", sym, security.redact(exc))

    if quotes:
        facts.append("市场行情：" + " ｜ ".join(quotes))

    fx_codes = [str(c).strip().upper() for c in src.get("fx", []) if str(c).strip()]
    if fx_codes:
        try:
            data = _get("https://open.er-api.com/v6/latest/USD", headers={"Accept": "application/json"}).json()
            rates = data.get("rates") or {}
            parts = []
            for code in fx_codes:
                val = rates.get(code)
                if val is not None:
                    parts.append(f"USD/{code} {float(val):.4f}")
            if parts:
                facts.append("美元汇率参考：" + " ｜ ".join(parts))
        except Exception as exc:
            log.warning("FX fetch failed: %s", security.redact(exc))

    return []


# ----------------------------------------------------------------- 4. Hacker News
def fetch_hackernews(src: dict, ctx: dict) -> list[Item]:
    data = _get(
        "https://hn.algolia.com/api/v1/search",
        params={"tags": "front_page", "hitsPerPage": src.get("limit", 40)},
    ).json()
    items = []
    for h in data.get("hits", []):
        points = h.get("points") or 0
        title = security.sanitize_external_text(h.get("title"), 300)
        if points < src.get("min_points", 0) or not title:
            continue
        discuss = f"https://news.ycombinator.com/item?id={h['objectID']}"
        link = str(h.get("url") or discuss).strip()
        if not security.is_safe_public_url(link):
            link = discuss
        items.append(
            Item(
                title=title,
                url=link,
                source="Hacker News",
                snippet=f"{points} points · {h.get('num_comments') or 0} comments",
                published=datetime.fromtimestamp(h.get("created_at_i", 0), timezone.utc),
                score=points,
                meta={"discussion": discuss},
            )
        )
    return items


# ----------------------------------------------------------------- 5. GitHub Trending
def fetch_github_trending(src: dict, ctx: dict) -> list[Item]:
    lang = quote(str(src.get("language") or "").strip(), safe="")
    since = str(src.get("since") or "daily").strip()
    url = f"https://github.com/trending{'/' + lang if lang else ''}?since={quote_plus(since)}"
    soup = BeautifulSoup(_get(url).text, "html.parser")
    items = []
    for row in soup.select("article.Box-row")[: src.get("limit", 25)]:
        a = row.select_one("h2 a")
        if not a:
            continue
        href = a.get("href", "").strip()
        name = re.sub(r"\s+", "", href.strip("/"))
        if not name:
            continue
        desc = row.select_one("p")
        plang = row.select_one('[itemprop="programmingLanguage"]')
        total = row.select_one('a[href$="/stargazers"]')
        today = row.select_one("span.d-inline-block.float-sm-right")
        today_n = int(re.sub(r"\D", "", today.get_text()) or 0) if today else 0
        parts = [security.sanitize_external_text(desc.get_text(), 300) if desc else ""]
        if plang:
            parts.append(f"语言 {security.sanitize_external_text(plang.get_text(), 30)}")
        if total:
            parts.append(f"Star {security.sanitize_external_text(total.get_text(), 30)}（今日 +{today_n}）")
        items.append(
            Item(
                title=name,
                url=f"https://github.com/{name}",
                source="GitHub Trending",
                snippet=" · ".join(p for p in parts if p),
                score=today_n,
            )
        )
    if not items:
        return _github_search_fallback(src)
    return items


def _github_search_fallback(src: dict) -> list[Item]:
    since = (datetime.now(timezone.utc) - timedelta(days=7)).strftime("%Y-%m-%d")
    headers = {"Accept": "application/vnd.github+json"}
    token = os.getenv("GITHUB_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token}"
    data = _get(
        "https://api.github.com/search/repositories",
        headers=headers,
        params={
            "q": f"created:>{since}",
            "sort": "stars",
            "order": "desc",
            "per_page": src.get("limit", 25),
        },
    ).json()
    return [
        Item(
            title=security.sanitize_external_text(r.get("full_name"), 120),
            url=r["html_url"],
            source="GitHub 新项目",
            snippet=(
                f"{security.sanitize_external_text(r.get('description'), 280)} · "
                f"语言 {r.get('language') or '-'} · Star {r.get('stargazers_count', 0)}"
            ),
            score=r.get("stargazers_count", 0),
        )
        for r in data.get("items", [])
        if security.is_safe_public_url(r.get("html_url"))
    ]


# ----------------------------------------------------------------- 6. 学术论文（HF Daily Papers & arXiv）
def fetch_hf_papers(src: dict, ctx: dict) -> list[Item]:
    data = _get("https://huggingface.co/api/daily_papers", params={"limit": src.get("limit", 30)}).json()
    items = []
    for p in data:
        paper = p.get("paper", {})
        pid = str(paper.get("id") or "").strip()
        if not pid or not re.match(r"^[0-9]{4}\.[0-9]{4,5}(?:v\d+)?$", pid):
            continue
        up = int(paper.get("upvotes") or 0)
        title = security.sanitize_external_text(paper.get("title") or p.get("title"), 300)
        if not title:
            continue
        items.append(
            Item(
                title=title,
                url=f"https://arxiv.org/abs/{pid}",
                source="HF 热门论文",
                snippet=f"Upvotes {up} · " + security.sanitize_external_text(paper.get("summary"), 420),
                published=_iso_dt(p.get("publishedAt")),
                score=up + 1000,
            )
        )
    return items


def fetch_arxiv(src: dict, ctx: dict) -> list[Item]:
    cats = [str(c).strip() for c in src.get("categories", ["cs.AI"]) if str(c).strip()]
    query = " OR ".join(f"cat:{c}" for c in cats)
    resp = _get(
        "https://export.arxiv.org/api/query",
        params={
            "search_query": query,
            "sortBy": "submittedDate",
            "sortOrder": "descending",
            "max_results": src.get("limit", 50),
        },
    )
    items = []
    for e in feedparser.parse(resp.content).entries:
        link = str(e.get("id") or e.get("link") or "").strip()
        title = security.sanitize_external_text(e.get("title"), 300)
        if not title or not security.is_safe_public_url(link):
            continue
        cat = (e.get("arxiv_primary_category") or {}).get("term", "")
        authors = ", ".join(security.sanitize_external_text(a.get("name"), 60) for a in e.get("authors", [])[:3])
        items.append(
            Item(
                title=title,
                url=link,
                source=f"arXiv {cat}".strip(),
                snippet=f"{authors} · " + security.sanitize_external_text(e.get("summary"), 420),
                published=_struct_dt(e.get("published_parsed")),
            )
        )
    return items


# ----------------------------------------------------------------- 7. 多体育赛事（ESPN 公开接口）
_LEAGUES = {
    "nba": ("basketball/nba", "NBA"),
    "epl": ("soccer/eng.1", "英超"),
    "ucl": ("soccer/uefa.champions", "欧冠"),
    "laliga": ("soccer/esp.1", "西甲"),
}

_NBA_ZH = {
    "ATL": "老鹰", "BOS": "凯尔特人", "BKN": "篮网", "CHA": "黄蜂", "CHI": "公牛", "CLE": "骑士",
    "DAL": "独行侠", "DEN": "掘金", "DET": "活塞", "GS": "勇士", "GSW": "勇士", "HOU": "火箭",
    "IND": "步行者", "LAC": "快船", "LAL": "湖人", "MEM": "灰熊", "MIA": "热火", "MIL": "雄鹿",
    "MIN": "森林狼", "NO": "鹈鹕", "NOP": "鹈鹕", "NY": "尼克斯", "NYK": "尼克斯", "OKC": "雷霆",
    "ORL": "魔术", "PHI": "76人", "PHX": "太阳", "POR": "开拓者", "SAC": "国王", "SA": "马刺",
    "SAS": "马刺", "TOR": "猛龙", "UTAH": "爵士", "UTA": "爵士", "WSH": "奇才", "WAS": "奇才",
}

_ESPN_HOSTS = ("https://site.web.api.espn.com", "https://site.api.espn.com")


def _team_label(team_obj: dict, league: str) -> str:
    abbr = str(team_obj.get("abbreviation") or "").upper()
    if league == "nba" and abbr in _NBA_ZH:
        return _NBA_ZH[abbr]
    return security.sanitize_external_text(
        team_obj.get("shortDisplayName") or team_obj.get("displayName") or abbr, 40
    )


def _espn(sport_path: str, path: str, **params) -> dict:
    last = None
    for host in _ESPN_HOSTS:
        try:
            return _get(
                f"{host}/apis/site/v2/sports/{sport_path}{path}",
                params=params or None,
                headers={"Accept": "application/json"},
            ).json()
        except Exception as exc:
            last = exc
    raise last  # type: ignore[misc]


def _standing_zh(s: str) -> str:
    m = re.match(r"(\d+)\w*\s+in\s+(\w+)\s+(Conference|Division)", s or "")
    if not m:
        return security.sanitize_external_text(s, 40)
    area = {
        "Western": "西部",
        "Eastern": "东部",
        "Southwest": "西南赛区",
        "Northwest": "西北赛区",
        "Pacific": "太平洋赛区",
        "Atlantic": "大西洋赛区",
        "Central": "中部赛区",
        "Southeast": "东南赛区",
    }.get(m.group(2), m.group(2))
    return f"{area}第 {m.group(1)}"


def _top_scorer(competitor: dict) -> str:
    try:
        for cat in competitor.get("leaders", []):
            if cat.get("name") in ("points", "pointsPerGame"):
                top = cat["leaders"][0]
                return f" · 最高分 {security.sanitize_external_text(top['athlete']['displayName'], 40)} {top['displayValue']}"
    except Exception:
        pass
    return ""


def fetch_espn_sports(src: dict, ctx: dict) -> list[Item]:
    league = str(src.get("league") or "nba").strip().lower()
    if league not in _LEAGUES:
        raise ValueError(f"不支持的联赛：{league}（可选 nba / epl / ucl / laliga）")
    sport_path, league_zh = _LEAGUES[league]
    focus = [str(t).strip().upper() for t in src.get("teams", []) if str(t).strip()]
    local_tz: ZoneInfo = ctx["tz"]
    now_et = datetime.now(ZoneInfo("America/New_York"))

    focus_lines: list[str] = []
    other_scores: list[str] = []
    upcoming: list[str] = []
    seen: set[str] = set()

    for day in (now_et - timedelta(days=1), now_et):
        data = _espn(sport_path, "/scoreboard", dates=day.strftime("%Y%m%d"))
        for ev in data.get("events", []):
            eid = str(ev.get("id") or "")
            if not eid or eid in seen:
                continue
            seen.add(eid)
            comp = (ev.get("competitions") or [{}])[0]
            side = {c.get("homeAway"): c for c in comp.get("competitors", [])}
            home, away = side.get("home"), side.get("away")
            if not home or not away:
                continue
            ha = str((home.get("team") or {}).get("abbreviation") or "").upper()
            aa = str((away.get("team") or {}).get("abbreviation") or "").upper()
            hl = _team_label(home.get("team") or {}, league)
            al = _team_label(away.get("team") or {}, league)
            status = ((comp.get("status") or ev.get("status")) or {}).get("type") or {}
            is_focus = bool(focus) and (ha in focus or aa in focus)
            score = f"{al} {away.get('score', '')} : {home.get('score', '')} {hl}"

            if status.get("completed"):
                if is_focus:
                    me = home if ha in focus else away
                    result = "胜 ✅" if me.get("winner") else ("负 ❌" if me.get("winner") is False else "平")
                    leader = _top_scorer(me) if league == "nba" else ""
                    focus_lines.append(f"[{league_zh}] 已结束：{score}（{_team_label(me.get('team') or {}, league)}{result}）{leader}")
                else:
                    other_scores.append(score)
            elif status.get("state") == "in":
                if is_focus:
                    focus_lines.append(f"[{league_zh}] 进行中：{score}（{status.get('shortDetail', '')}）")
            elif is_focus:
                start = _iso_dt(ev.get("date"))
                when = start.astimezone(local_tz).strftime("%m-%d %H:%M") if start else ""
                upcoming.append(f"{when} {al} @ {hl}")

    facts: list[str] = ctx["facts"]
    for abbr in focus:
        try:
            team = _espn(sport_path, f"/teams/{quote(abbr.lower(), safe='')}").get("team", {})
            rec = next(
                (i.get("summary") for i in (team.get("record") or {}).get("items", []) if i.get("type") == "total"),
                None,
            ) or "-"
            standing = _standing_zh(team.get("standingSummary", ""))
            line = f"[{league_zh}] {_team_label(team, league)}：战绩 {rec}" + (f"，{standing}" if standing else "")
            nxt = (team.get("nextEvent") or [{}])[0]
            start = _iso_dt(nxt.get("date"))
            if start and start > datetime.now(timezone.utc):
                short = security.sanitize_external_text(nxt.get("shortName"), 60)
                line += f"；下一场 {start.astimezone(local_tz):%m-%d %H:%M} {short}"
            facts.append(line)
        except Exception as exc:
            log.warning("ESPN team %s/%s failed: %s", league, abbr, security.redact(exc))

    facts.extend(focus_lines)
    if upcoming:
        facts.append(f"[{league_zh}] 关注赛程：" + "；".join(upcoming[:6]))
    if other_scores:
        facts.append(f"[{league_zh}] 近期比分：" + "；".join(other_scores[:10]))
    return []


# ----------------------------------------------------------------- 汇总分发
FETCHERS = {
    "rss": fetch_rss,
    "keywords": fetch_keywords,
    "google_news": fetch_keywords,  # 兼容旧配置别名
    "market": fetch_market,
    "hackernews": fetch_hackernews,
    "github_trending": fetch_github_trending,
    "hf_papers": fetch_hf_papers,
    "arxiv": fetch_arxiv,
    "espn_sports": fetch_espn_sports,
    "espn_nba": fetch_espn_sports,  # 兼容旧配置别名
}


def collect_section(sec: dict, ctx: dict) -> tuple[list[Item], list[str], list[str]]:
    items, facts, errors = [], [], []
    now = datetime.now(timezone.utc)
    for src in sec.get("sources", []):
        stype = str(src.get("type") or "").strip()
        label = f"{sec['title']} / {src.get('name') or stype}"
        fn = FETCHERS.get(stype)
        if not fn:
            errors.append(f"{label}: 未知的信息源类型 {stype}")
            continue
        try:
            got = fn(src, {**ctx, "facts": facts})
        except Exception as exc:
            safe_err = security.redact(exc)
            log.warning("%s failed: %s", label, safe_err)
            errors.append(f"{label}: {safe_err}")
            continue
        hours = src.get("lookback_hours", sec.get("lookback_hours", ctx["lookback_hours"]))
        cutoff = now - timedelta(hours=hours)
        got = [
            i for i in got
            if security.is_safe_public_url(i.url) and (i.published is None or i.published >= cutoff)
        ]
        log.info("%s: %d items", label, len(got))
        items.extend(got)
    return items, facts, errors
