"""多渠道通知：主流邮箱（QQ/163/126/Gmail/Outlook/iCloud）+ iPhone Bark + 飞书/企微/Discord/通用 Webhook。"""
from __future__ import annotations

import logging
import os
import smtplib
from email.header import Header
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.utils import formataddr

import requests

from . import security

log = logging.getLogger("musebrief")

_DEFAULT_SMTP: dict[str, tuple[str, int]] = {
    "qq.com": ("smtp.qq.com", 465),
    "foxmail.com": ("smtp.qq.com", 465),
    "163.com": ("smtp.163.com", 465),
    "126.com": ("smtp.126.com", 465),
    "gmail.com": ("smtp.gmail.com", 465),
    "outlook.com": ("smtp-mail.outlook.com", 587),
    "hotmail.com": ("smtp-mail.outlook.com", 587),
    "icloud.com": ("smtp.mail.me.com", 587),
}


def _normalize_addr(addr: str) -> str:
    addr = addr.strip()
    return f"{addr}@qq.com" if addr.isdigit() else addr


def _resolve_smtp(sender: str) -> tuple[str, int]:
    domain = sender.rsplit("@", 1)[-1].lower() if "@" in sender else ""
    default_host, default_port = _DEFAULT_SMTP.get(domain, ("smtp.qq.com", 465))
    host = os.getenv("SMTP_HOST", "").strip() or default_host
    port = int(os.getenv("SMTP_PORT", "").strip() or default_port)
    return host, port


def send_email(subject: str, html_body: str, text_body: str, site_title: str = "MuseBrief") -> bool:
    user = (os.getenv("MAIL_USER") or os.getenv("QQ_EMAIL") or os.getenv("GMAIL_USER") or "").strip()
    if user.isdigit():
        user = f"{user}@qq.com"
    password = (
        os.getenv("MAIL_PASSWORD")
        or os.getenv("QQ_SMTP_PASSWORD")
        or os.getenv("GMAIL_APP_PASSWORD")
        or ""
    ).replace(" ", "").strip()
    if not user or not password:
        log.info("未配置邮箱 Secret，跳过邮件通知")
        return False

    to = [_normalize_addr(x) for x in (os.getenv("MAIL_TO") or user).split(",") if x.strip()]
    if not to:
        return False

    msg = MIMEMultipart("alternative")
    msg["Subject"] = str(Header(subject, "utf-8"))
    msg["From"] = formataddr((str(Header(site_title, "utf-8")), user))
    msg["To"] = ", ".join(to)
    msg.attach(MIMEText(text_body, "plain", "utf-8"))
    msg.attach(MIMEText(html_body, "html", "utf-8"))

    host, port = _resolve_smtp(user)
    if port == 587:
        s = smtplib.SMTP(host, port, timeout=60)
        try:
            s.ehlo()
            s.starttls()
            s.ehlo()
            s.login(user, password)
            s.sendmail(user, to, msg.as_string())
        finally:
            try:
                s.quit()
            except Exception:
                pass
    else:
        s = smtplib.SMTP_SSL(host, port, timeout=60)
        try:
            s.login(user, password)
            s.sendmail(user, to, msg.as_string())
        finally:
            try:
                s.quit()
            except Exception:
                pass

    # 隐私保护：日志仅输出收件人数量与服务器域名，绝不打印邮箱地址
    log.info("邮件通知已发送（收件人 %d 个，经由 %s:%d）", len(to), host, port)
    return True


def send_bark(title: str, highlights: list[str], site_url: str = "") -> bool:
    bark_url = os.getenv("BARK_URL", "").strip()
    bark_key = os.getenv("BARK_KEY", "").strip()
    if not bark_url and not bark_key:
        return False

    endpoint = bark_url if bark_url else f"https://api.day.app/{bark_key}/"
    if not security.is_safe_public_url(endpoint, resolve_dns=True):
        log.warning("Bark 地址未通过公网安全校验，已跳过")
        return False

    body = "\n".join(highlights[:3]) if highlights else "新一期简报已生成，点击查看详情。"
    payload: dict = {"title": title, "body": body, "group": "MuseBrief"}
    if site_url and security.is_safe_public_url(site_url):
        payload["url"] = site_url

    resp = requests.post(endpoint, json=payload, timeout=20)
    resp.raise_for_status()
    log.info("Bark 锁屏推送已发送")
    return True


def send_webhook(title: str, highlights: list[str], site_url: str = "") -> bool:
    url = os.getenv("WEBHOOK_URL", "").strip()
    if not url:
        return False
    if not security.is_safe_public_url(url, resolve_dns=True):
        log.warning("Webhook 地址未通过公网安全校验，已跳过")
        return False

    lines = [title] + [f"• {h}" for h in highlights[:5]]
    if site_url and security.is_safe_public_url(site_url):
        lines.append(f"\n查看完整简报：{site_url}")
    text = "\n".join(lines)

    lower = url.lower()
    if "feishu.cn" in lower or "larksuite.com" in lower:
        payload: dict = {"msg_type": "text", "content": {"text": text}}
    elif "qyapi.weixin.qq.com" in lower:
        payload = {"msgtype": "text", "text": {"content": text}}
    elif "discord.com/api/webhooks" in lower or "discordapp.com/api/webhooks" in lower:
        payload = {"content": text[:1900]}
    else:
        payload = {"text": text}

    resp = requests.post(url, json=payload, timeout=20)
    resp.raise_for_status()
    log.info("Webhook 通知已发送")
    return True


def notify_all(brief: dict, cfg: dict, html_body: str, md_body: str, site_url: str) -> None:
    title = f"📰 {cfg.get('site_title', 'MuseBrief')} · {brief['date']} {brief['edition']}"
    highlights = brief.get("highlights") or []
    for name, fn in (
        ("邮件", lambda: send_email(title, html_body, md_body, cfg.get("site_title", "MuseBrief"))),
        ("Bark", lambda: send_bark(title, highlights, site_url)),
        ("Webhook", lambda: send_webhook(title, highlights, site_url)),
    ):
        try:
            fn()
        except Exception as exc:
            # 脱敏后记录，防止 Webhook/Bark Key 或邮箱出现在公开日志中
            log.error("%s通知发送失败：%s", name, security.redact(exc))
