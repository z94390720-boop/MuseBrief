# 📰 MuseBrief · 零代码可定制的全领域每日简报助手

**想关注什么领域，自己说了算。** 基于 **GitHub Actions + GitHub Pages** 免费定时运行，不需要电脑开机，也不需要买服务器，把你关心的任何行业、话题、市场行情与体育比分汇总成清爽的中文简报，同步送达 **iPhone 手机网页 / 邮箱 / 手机锁屏推送 / Meta Muse**。

---

## ✨ 核心亮点

- **全领域自由定制（零门槛）**：
  - 内置全球要闻、AI 科技、商业创投、金融市场与汇率、开源项目、学术论文、升学留学、数码工具、游戏动漫、影视文化、多联赛体育（NBA / 英超 / 欧冠 / 西甲）、健康与职场等 **12 个常用频道**。
  - 支持 **任意关键词全网追踪**：哪怕是「宠物医疗」「固态电池」「某个品牌或城市」等小众主题，填关键词就能自动搜集，不用懂 RSS。
- **3 种傻瓜式配置方式**：
  1. **一句话自动配好**：在 Actions 里输入一句大白话，自动生成配置并上线。
  2. **网页可视化勾选**：打开网页右上角 **「⚙️ 定制领域」**（`setup.html`），像点菜一样勾频道、加关键词，一键复制/下载 `config.yaml`。
  3. **5 套现成模板**：大众综合版、科技开发者版、商业财经版、学术科研版、体育文娱版。
- **多端送达**：
  - 📱 **iPhone 主屏幕 Web App**：Safari 打开 → 分享 → **添加到主屏幕**，支持深色模式、往期归档和站内关键词搜索。
  - 📧 **全主流邮箱自动识别**：QQ 邮箱、163/126 邮箱、Gmail、Outlook、iCloud。
  - 🔔 **手机锁屏 & 群聊推送（可选）**：iPhone **Bark**、飞书、企业微信、Discord、通用 Webhook。
  - 🤖 **原生支持 Meta Muse**：每次运行自动生成 `briefs/latest.md` 与 `MUSE.md`，Muse 连上仓库即可直接阅读并提醒你。
- **多 AI 模型兼容**：原生支持 **DeepSeek / OpenAI / Gemini / 硅基流动 / 通义千问 / Kimi** 等任意 OpenAI 兼容接口（不填 API Key 也能正常生成原文简报）。
- **默认隐私与安全加固**：防密钥误填拦截、日志自动脱敏、防 SSRF / XSS、严格 CSP（网页物理阻断第三方请求）、防提示词注入，且 `MUSE.md` 默认不写入任何个人画像。详见 [SECURITY.md](SECURITY.md)。

---

## 🚀 3 步零代码上手

### 第 1 步：创建你自己的副本
点击本仓库页面右上角的绿色按钮 **「Use this template」→「Create a new repository」**，起一个你喜欢的仓库名（如 `my-brief`）。
> 第一次运行 Actions 时，程序会自动清空模板里的演示历史记录，让你的简报库从零开始干干净净。

- **选公开仓库（Public）**：GitHub Actions 无限免费分钟数，GitHub Pages 免费。
- **选私有仓库（Private）**：仓库内容仅自己可见（GitHub Free 账号下 Pages 需要公开仓库或 GitHub Pro，私有仓库仍可正常使用邮件、Bark/Webhook 推送和 Muse 读取）。

### 第 2 步：设定你想收集的领域（任选一种）
- **方法 A（最省事）**：进入你仓库的 **Actions → ✨ 定制我的关注领域 → Run workflow**，在 `topics` 里用一句话写下你的兴趣（例如：`新能源汽车, AI工具, 全球财经, 英超`），或者直接从 `preset` 下拉菜单选一套模板。
- **方法 B（可视化点选）**：打开你的简报网页里的 **「⚙️ 定制领域」**（`setup.html`），勾选频道、添加关键词，一键复制生成的 YAML，粘贴保存回你仓库的 `config.yaml`。
- **方法 C（直接改文件）**：在电脑或 iPhone 的 GitHub App 里直接编辑 `config.yaml`（或把 `presets/` 下的模板复制过来）。

### 第 3 步：填写密钥（GitHub Secrets）并开启网页
打开你的仓库：**Settings → Secrets and variables → Actions → New repository secret**。以下全部为**可选**，按需填写即可：

#### 1) AI 总结（填任意一个即可）
| Secret 名称 | 说明 |
| --- | --- |
| `DEEPSEEK_API_KEY` | DeepSeek API Key（默认推荐，性价比高） |
| `OPENAI_API_KEY` | OpenAI API Key（默认模型 `gpt-4o-mini`） |
| `GEMINI_API_KEY` | Google Gemini API Key（默认模型 `gemini-2.5-flash`） |
| `AI_API_KEY` + `AI_BASE_URL` + `AI_MODEL` | 任意 OpenAI 兼容接口（硅基流动、通义千问、Kimi、OpenRouter 等） |
| `READER_PROFILE` | **推荐**：你的个人兴趣偏好描述（存在 Secret 里，不会暴露在公开仓库中） |

#### 2) 邮件通知（自动识别 SMTP）
| Secret 名称 | 说明 |
| --- | --- |
| `MAIL_USER` | 发信邮箱（支持 QQ / 163 / 126 / Gmail / Outlook / iCloud；也兼容 `QQ_EMAIL` / `GMAIL_USER`） |
| `MAIL_PASSWORD` | 邮箱 **SMTP 授权码 / 应用专用密码**（不是登录密码；也兼容 `QQ_SMTP_PASSWORD` / `GMAIL_APP_PASSWORD`） |
| `MAIL_TO` | 可选：收件邮箱（多个用英文逗号分隔；不填默认发回 `MAIL_USER`） |

> **提示**：QQ 邮箱在 `mail.qq.com` → 设置 → 账号与安全 → 安全设置 → 开启 **IMAP/SMTP 服务** 获取 16 位授权码；163/126 邮箱同理；Gmail 需要开启两步验证后生成应用专用密码。

#### 3) 手机锁屏 / 群聊推送（可选）
| Secret 名称 | 说明 |
| --- | --- |
| `BARK_KEY` 或 `BARK_URL` | iPhone 免费 App「Bark」的推送 Key 或自建地址 |
| `WEBHOOK_URL` | 飞书机器人、企业微信机器人、Discord 或通用 Webhook 地址 |

#### 4) 开启 GitHub Pages 手机网页（公开仓库）
1. 进入 **Settings → Pages**，在 **Build and deployment → Source** 选择 **GitHub Actions**。
2. 进入 **Settings → Actions → General → Workflow permissions**，选择 **Read and write permissions** 并保存。
3. 进入 **Actions → 每日简报 → Run workflow** 手动运行一次，几分钟后访问 `https://<你的用户名>.github.io/<你的仓库名>/`。
4. 在 iPhone **Safari** 打开该网址 → 点底部「分享」→ **添加到主屏幕**。

---

## 🤖 连接 Meta Muse

1. 在 Muse 中进入 **Settings → Connectors**，连接 GitHub 并授权你的 MuseBrief 仓库。
2. 对 Muse 说：
   > 请读取我的 GitHub 仓库 `<你的用户名>/<你的仓库名>` 里的 `MUSE.md`，以后我问你今天有什么值得关注的资讯，就去读 `briefs/latest.md`；遇到重要截止日期或政策变化时重点提醒我。

---

## ⏰ 修改更新频率

默认在北京时间 **07:45** 和 **19:45** 左右触发（UTC `45 23 * * *` 与 `45 11 * * *`）。如需调整，编辑 `.github/workflows/brief.yml` 里的 `cron` 表达式即可。

---

## 🔒 隐私与信息安全

- **绝不要**在 `config.yaml` 或网页定制页填写任何 API Key、密码、Webhook 或私人邮箱；程序会在运行时自动拦截误填并报错提醒。
- 个人偏好请优先填在 GitHub Secrets 的 **`READER_PROFILE`** 中，而不是公开的 `config.yaml`。
- 完整安全机制说明请查看 [SECURITY.md](SECURITY.md)。

---

## 📜 开源协议

基于 [MIT License](LICENSE) 开源，欢迎 Fork、定制与分享。
