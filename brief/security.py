"""安全与隐私护栏：密钥误填拦截、日志脱敏、防 SSRF / XSS、防隐藏字符提示词注入。"""
from __future__ import annotations

import ipaddress
import os
import re
import socket
import warnings
from urllib.parse import urlsplit

from bs4 import BeautifulSoup, MarkupResemblesLocatorWarning

warnings.filterwarnings("ignore", category=MarkupResemblesLocatorWarning)

SECRET_ENV_NAMES = (
    "AI_API_KEY",
    "DEEPSEEK_API_KEY",
    "OPENAI_API_KEY",
    "GEMINI_API_KEY",
    "MAIL_USER",
    "MAIL_PASSWORD",
    "QQ_EMAIL",
    "QQ_SMTP_PASSWORD",
    "GMAIL_USER",
    "GMAIL_APP_PASSWORD",
    "MAIL_TO",
    "BARK_KEY",
    "BARK_URL",
    "WEBHOOK_URL",
    "READER_PROFILE",
)

# 常见 API Key / Token 格式
_SECRET_TOKEN_PATTERNS = (
    ("OpenAI/DeepSeek/通用 API Key", re.compile(r"\bsk-[A-Za-z0-9_-]{16,}\b")),
    ("Google/Gemini API Key", re.compile(r"\bAIza[0-9A-Za-z_-]{30,}\b")),
    ("GitHub Token", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}\b")),
    ("GitHub Fine-grained PAT", re.compile(r"\bgithub_pat_[A-Za-z0-9_]{20,}\b")),
)

# 带密钥的推送 Webhook / Bark URL
_WEBHOOK_PATTERNS = (
    ("Bark 推送地址", re.compile(r"https?://api\.day\.app/[^\s'\"<>]+", re.I)),
    ("企业微信 Webhook", re.compile(r"https?://qyapi\.weixin\.qq\.com/cgi-bin/webhook/[^\s'\"<>]+", re.I)),
    ("飞书 Webhook", re.compile(r"https?://open\.(?:feishu\.cn|larksuite\.com)/open-apis/bot/[^\s'\"<>]+", re.I)),
    ("Slack Webhook", re.compile(r"https?://hooks\.slack\.com/[^\s'\"<>]+", re.I)),
    ("Discord Webhook", re.compile(r"https?://(?:ptb\.|canary\.)?discord(?:app)?\.com/api/webhooks/[^\s'\"<>]+", re.I)),
    ("Telegram Bot API 地址", re.compile(r"https?://api\.telegram\.org/bot[^\s'\"<>]+", re.I)),
)

# YAML 中不应出现非空值的敏感键名
_SENSITIVE_YAML_KEY_RE = re.compile(
    r"^\s*(?:api_key|apikey|deepseek_api_key|openai_api_key|gemini_api_key|"
    r"password|passwd|smtp_password|app_password|mail_password|qq_smtp_password|"
    r"bark_key|bark_url|webhook_url|access_token|secret)\s*:\s*(.+?)\s*$",
    re.I,
)

_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")

_QUERY_SECRET_RE = re.compile(
    r"([?&](?:key|api_key|apikey|token|access_token|secret|password|auth)=)[^&\s'\"<>]+",
    re.I,
)

# 零宽字符、双向文本控制符、Unicode Tags（常用于隐藏提示词注入）
_INVISIBLE_CHARS_RE = re.compile(
    r"[\u0000-\u0008\u000b\u000c\u000e-\u001f\u007f"
    r"\u200b-\u200f\u202a-\u202e\u2060-\u206f\ufeff\U000e0000-\U000e007f]"
)

_BLOCKED_HOST_SUFFIXES = (".local", ".internal", ".localhost")
_BLOCKED_HOSTS = {"localhost", "metadata.google.internal", "metadata"}


def _strip_yaml_comment(line: str) -> str:
    """去掉非引号内的 YAML 行尾注释。"""
    in_single = in_double = False
    for i, ch in enumerate(line):
        if ch == "'" and not in_double:
            in_single = not in_single
        elif ch == '"' and not in_single:
            in_double = not in_double
        elif ch == "#" and not in_single and not in_double:
            return line[:i]
    return line


def scan_config_text(raw_yaml: str) -> list[str]:
    """扫描公开 config.yaml 文本，拦截误填的密钥、Webhook、密码字段和邮箱地址。"""
    findings: list[str] = []
    seen: set[str] = set()

    def _add(msg: str) -> None:
        if msg not in seen:
            seen.add(msg)
            findings.append(msg)

    for lineno, raw_line in enumerate(raw_yaml.splitlines(), 1):
        stripped = raw_line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        code = _strip_yaml_comment(raw_line)
        if not code.strip():
            continue

        for label, pat in _SECRET_TOKEN_PATTERNS:
            if pat.search(code):
                _add(f"第 {lineno} 行检测到疑似 {label}，请移除并改填到 GitHub Secrets")
        for label, pat in _WEBHOOK_PATTERNS:
            if pat.search(code):
                _add(f"第 {lineno} 行检测到疑似 {label}，请移除并改填到 GitHub Secrets")

        m_key = _SENSITIVE_YAML_KEY_RE.match(code)
        if m_key:
            val = m_key.group(1).strip().strip("'\"").lower()
            if val and val not in ("null", "~", "none", "true", "false"):
                _add(f"第 {lineno} 行检测到敏感配置项被填入明文值，请移除并改填到 GitHub Secrets")

        if _EMAIL_RE.search(code):
            _add(f"第 {lineno} 行检测到邮箱地址，为保护隐私请不要写在公开 config.yaml 中，改填到 GitHub Secrets")

    return findings


def redact(text: str | object) -> str:
    """对日志和公开报错信息进行脱敏，杜绝密钥/Webhook/邮箱泄露。"""
    out = str(text or "")
    for name in SECRET_ENV_NAMES:
        val = os.getenv(name, "").strip()
        if len(val) >= 4:
            out = out.replace(val, "[REDACTED]")
            compact = val.replace(" ", "")
            if len(compact) >= 4 and compact != val:
                out = out.replace(compact, "[REDACTED]")

    for _, pat in _SECRET_TOKEN_PATTERNS:
        out = pat.sub("[REDACTED]", out)
    for _, pat in _WEBHOOK_PATTERNS:
        out = pat.sub("[REDACTED_WEBHOOK]", out)
    out = _QUERY_SECRET_RE.sub(r"\1[REDACTED]", out)
    out = _EMAIL_RE.sub("[REDACTED_EMAIL]", out)
    return out


def _is_blocked_ip(ip: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    return (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_reserved
        or ip.is_multicast
        or ip.is_unspecified
    )


def is_safe_public_url(url: str | None, resolve_dns: bool = False) -> bool:
    """校验 URL 仅使用 http/https 且不指向本机、内网或云元数据地址。"""
    if not url or not isinstance(url, str):
        return False
    raw = url.strip()
    if any(ch in raw for ch in ("\r", "\n", "\x00")):
        return False
    try:
        parsed = urlsplit(raw)
    except Exception:
        return False
    if parsed.scheme.lower() not in ("http", "https"):
        return False
    host = (parsed.hostname or "").strip().lower().rstrip(".")
    if not host or host in _BLOCKED_HOSTS or host.endswith(_BLOCKED_HOST_SUFFIXES):
        return False

    try:
        ip = ipaddress.ip_address(host)
        if _is_blocked_ip(ip):
            return False
        return True
    except ValueError:
        pass

    if resolve_dns:
        port = parsed.port or (443 if parsed.scheme.lower() == "https" else 80)
        try:
            infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
        except OSError:
            return False
        if not infos:
            return False
        for info in infos:
            addr = info[4][0]
            try:
                ip = ipaddress.ip_address(addr)
            except ValueError:
                return False
            if _is_blocked_ip(ip):
                return False
    return True


def sanitize_external_text(raw: str | None, limit: int = 400) -> str:
    """清洗外部网页/RSS 文本：去除 HTML 标签、控制字符与隐形注入字符。"""
    if not raw:
        return ""
    text = str(raw)
    if "<" in text or "&" in text:
        text = BeautifulSoup(text, "html.parser").get_text(" ")
    text = _INVISIBLE_CHARS_RE.sub("", text)
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) > limit:
        text = text[:limit] + "…"
    return text
