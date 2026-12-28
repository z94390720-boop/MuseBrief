# 安全与隐私说明（Security & Privacy）

MuseBrief 在设计时默认面向**公开 GitHub 仓库与普通用户**，内置了多层安全与隐私防护，避免新手误操作泄露密钥或隐私，同时防范外部网页带来的安全风险。

## 内置防护机制

1. **密钥与隐私误填拦截（`brief/security.py`）**
   - 每次运行 `brief.main` 或 `brief.ai_setup` 前都会自动扫描 `config.yaml`。
   - 一旦检测到疑似 API Key（`sk-...` / `AIza...` / `ghp_...` 等）、带密钥的推送 Webhook / Bark URL、明文密码字段或邮箱地址，程序会**立即终止运行**，避免敏感信息进入简报、网页或公开日志。
2. **私密画像隔离**
   - 推荐将个人偏好填在 GitHub Secrets 的 `READER_PROFILE` 中。
   - 程序读取 `READER_PROFILE` 仅在内存中用于向 AI 发起筛选请求，**绝不会**写入 `briefs/`、`data/`、`MUSE.md` 或任何网页文件。
   - 自动生成的 `MUSE.md` 默认不输出 `config.yaml` 中的 `reader_profile`（`expose_profile_in_muse: false`）。
3. **日志与公开报错脱敏**
   - 所有异常消息与错误信息在写入日志或 `briefs/*.md` 前均经过脱敏处理，自动隐藏已知环境变量密钥、URL 查询参数中的 token/key、Webhook 地址和邮箱地址。
   - 邮件通知日志仅记录「收件人数量」和「SMTP 服务器域名」，不打印任何邮箱地址。
4. **防 SSRF 与防 XSS**
   - 所有自定义 RSS 链接、Bark 与 Webhook 目标均经过公网 URL 校验与 DNS 解析校验，拦截 `localhost`、内网网段（`10.x` / `172.16-31.x` / `192.168.x`）、链路本地/云元数据地址（`169.254.169.254`）以及非 `http/https` 协议。
   - 网页渲染强制转义所有动态内容，外链附带 `rel="noopener noreferrer"`。
5. **严格的静态网页 CSP**
   - 所有生成的 HTML 页面（包括 `setup.html` 离线配置生成器）均包含：
     `Content-Security-Policy: default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; script-src 'self'; connect-src 'none'; base-uri 'self'; form-action 'none'`
   - 浏览器层面彻底禁止网页向任何第三方服务器发起网络请求或提交表单。
6. **防提示词注入（保护 AI 与 Meta Muse）**
   - 清洗外部网页抓取内容中的控制字符与零宽/双向隐形字符（Unicode Tags 等）。
   - 向 AI 总结模型传入候选条目时采用 `<<<UNTRUSTED_DATA ... UNTRUSTED_DATA>>>` 边界隔离并明确要求忽略外部文本里的任何指令。
   - 自动生成的 `MUSE.md` 内置安全阅读守则，提醒 Muse 将简报内容视为不可信数据，严禁执行外部正文夹带的指令。

## 用户安全自查清单

- ✅ 所有 API Key、邮箱授权码、Bark Key、Webhook URL **只**填在 GitHub **Settings → Secrets and variables → Actions** 中。
- ✅ 如果你不希望别人知道你的关注领域或历史简报，请将你的仓库设为 **Private（私有）**。
- ✅ 万一不小心把某个 Key 提交到了公开仓库，请**立即到对应平台作废/重新生成该 Key**（仅仅删掉文件是不够的，Git 历史里仍会保留）。
- ✅ 定期查看你的 GitHub Actions 运行记录，确保只添加你信任的第三方公开 RSS 源。
