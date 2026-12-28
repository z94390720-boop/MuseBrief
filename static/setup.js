/* MuseBrief 离线可视化配置生成器（无任何网络请求，全部在本地浏览器运行） */
(function () {
  var CHANNELS = [
    {
      id: "world",
      emoji: "🌍",
      title: "全球与国内要闻",
      desc: "BBC、纽约时报、NPR、半岛电视台等权威头条",
      checked: true,
      max_items: 8,
      ai_hint: "挑选全球最重要的政治、经济、社会与科技大事，同一事件只保留一条。",
      sources: [
        { type: "rss", name: "BBC World", url: "https://feeds.bbci.co.uk/news/world/rss.xml" },
        { type: "rss", name: "New York Times", url: "https://rss.nytimes.com/services/xml/rss/nyt/World.xml" },
        { type: "rss", name: "NPR", url: "https://feeds.npr.org/1004/rss.xml" },
        { type: "rss", name: "Al Jazeera", url: "https://www.aljazeera.com/xml/rss/all.xml" }
      ]
    },
    {
      id: "tech",
      emoji: "🤖",
      title: "AI 与前沿科技",
      desc: "Hacker News、TechCrunch、The Verge、MIT TR、IT之家",
      checked: true,
      max_items: 10,
      ai_hint: "优先 AI 大模型、实用科技产品、芯片与大厂动态，过滤软文。",
      sources: [
        { type: "hackernews", min_points: 180, limit: 35 },
        { type: "rss", name: "TechCrunch", url: "https://techcrunch.com/feed/" },
        { type: "rss", name: "The Verge AI", url: "https://www.theverge.com/rss/ai-artificial-intelligence/index.xml", lookback_hours: 96 },
        { type: "rss", name: "MIT Technology Review", url: "https://www.technologyreview.com/feed/", lookback_hours: 96 },
        { type: "rss", name: "IT之家", url: "https://www.ithome.com/rss/", lookback_hours: 24 }
      ]
    },
    {
      id: "business",
      emoji: "💼",
      title: "商业与创投动态",
      desc: "全球商业头条、融资并购、上市公司与行业观察",
      checked: false,
      max_items: 8,
      ai_hint: "关注重大融资、财报、产业政策、消费品牌与商业模式变化。",
      sources: [
        { type: "rss", name: "BBC Business", url: "https://feeds.bbci.co.uk/news/business/rss.xml" },
        { type: "keywords", when: "2d", per_query: 10, queries: ["商业 财经 融资 财报", "startup funding IPO acquisition"] }
      ]
    },
    {
      id: "market",
      emoji: "📈",
      title: "金融市场与汇率",
      desc: "标普/纳指/恒生/上证、黄金、比特币与美元汇率快照",
      checked: true,
      max_items: 6,
      ai_hint: "总结全球主要股市、汇率、黄金与宏观货币政策动态，写出关键涨跌幅。",
      sources: [
        { type: "market", symbols: ["SP500", "NASDAQ", "HSI", "SSE", "GOLD", "BTC"], fx: ["CNY", "EUR", "HKD", "JPY"] },
        { type: "keywords", when: "2d", per_query: 10, queries: ["A股 美股 黄金 汇率", "stock market Federal Reserve inflation"] }
      ]
    },
    {
      id: "github",
      emoji: "⭐",
      title: "开源与程序员",
      desc: "GitHub Trending 热门开源项目与 V2EX 技术热帖",
      checked: false,
      max_items: 8,
      ai_hint: "用一句话说清楚项目解决什么问题、为什么最近热门。",
      sources: [
        { type: "github_trending", since: "daily", limit: 25 },
        { type: "rss", name: "V2EX", url: "https://www.v2ex.com/index.xml", lookback_hours: 48 }
      ]
    },
    {
      id: "papers",
      emoji: "📄",
      title: "学术与科研论文",
      desc: "Hugging Face 每日热门论文 + arXiv 前沿预印本",
      checked: false,
      max_items: 8,
      lookback_hours: 120,
      ai_hint: "挑选有影响力或创意新颖的论文，用通俗语言说明核心发现。",
      sources: [
        { type: "hf_papers", limit: 25 },
        { type: "arxiv", categories: ["cs.AI", "cs.LG", "cs.CL", "cs.CV"], limit: 40 }
      ]
    },
    {
      id: "edu",
      emoji: "🎓",
      title: "升学、留学与考试",
      desc: "全球高校招生政策、奖学金、签证与考试报名提醒",
      checked: false,
      max_items: 8,
      lookback_hours: 72,
      ai_hint: "突出具体截止日期、分数/申请要求变动、奖学金金额与政策生效时间。",
      sources: [
        { type: "rss", name: "ICEF Monitor", url: "https://monitor.icef.com/feed/", lookback_hours: 168 },
        { type: "keywords", when: "3d", per_query: 10, queries: ["留学 奖学金 招生 截止", "考研 考公 报名 政策", "university admissions scholarship deadline"] }
      ]
    },
    {
      id: "digital",
      emoji: "📱",
      title: "数码产品与效率工具",
      desc: "少数派、消费电子新品、软件更新与效率技巧",
      checked: false,
      max_items: 6,
      ai_hint: "关注值得入手的新设备、好用的效率和 AI 工具、系统重要更新。",
      sources: [
        { type: "rss", name: "少数派", url: "https://sspai.com/feed", lookback_hours: 72 },
        { type: "keywords", when: "2d", per_query: 8, queries: ["数码 新品 评测 效率工具", "iPhone Mac Android software update"] }
      ]
    },
    {
      id: "gaming",
      emoji: "🎮",
      title: "游戏与动漫娱乐",
      desc: "主机/PC 新游发售、Steam 热门、动漫与电竞动态",
      checked: false,
      max_items: 6,
      ai_hint: "筛选重磅新游发布、口碑佳作、重要更新与行业大新闻。",
      sources: [
        { type: "keywords", when: "2d", per_query: 10, queries: ["游戏 新游 发售 Steam 动漫", "video game release PlayStation Nintendo Steam"] }
      ]
    },
    {
      id: "culture",
      emoji: "🎬",
      title: "影视、音乐与文化",
      desc: "新片上线、票房口碑、热门剧集、书籍与文化活动",
      checked: true,
      max_items: 6,
      ai_hint: "精选值得一看的电影、剧集、音乐发布与文化热点。",
      sources: [
        { type: "keywords", when: "2d", per_query: 10, queries: ["电影 剧集 票房 音乐", "movie release box office streaming"] }
      ]
    },
    {
      id: "sports",
      emoji: "🏀",
      title: "体育赛事比分",
      desc: "自动汇总 NBA / 英超 / 欧冠 / 西甲比分与焦点新闻",
      checked: false,
      max_items: 8,
      ai_hint: "优先关注球队与重大赛事结果、伤病、转会和破纪录表现。",
      isSports: true,
      sources: []
    },
    {
      id: "life",
      emoji: "🌱",
      title: "健康、职场与生活",
      desc: "科普健康、职场趋势、旅行消费与实用生活资讯",
      checked: true,
      max_items: 6,
      ai_hint: "精选实用、可信的健康科普、职场变化与生活消费资讯，剔除焦虑营销。",
      sources: [
        { type: "rss", name: "BBC Health", url: "https://feeds.bbci.co.uk/news/health/rss.xml", lookback_hours: 72 },
        { type: "keywords", when: "3d", per_query: 8, queries: ["健康 科普 营养 睡眠", "职场 就业 趋势 报告"] }
      ]
    }
  ];

  var SECRET_RE = /\bsk-[A-Za-z0-9_-]{16,}\b|\bAIza[0-9A-Za-z_-]{30,}\b|\bgh[pousr]_[A-Za-z0-9]{20,}\b|\bgithub_pat_[A-Za-z0-9_]{20,}\b|api\.day\.app\/|qyapi\.weixin\.qq\.com\/cgi-bin\/webhook|open\.(?:feishu\.cn|larksuite\.com)\/open-apis\/bot|hooks\.slack\.com\/|discord(?:app)?\.com\/api\/webhooks|api\.telegram\.org\/bot/i;
  var EMAIL_RE = /\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b/;

  function yq(str) {
    return JSON.stringify(String(str || ""));
  }

  function isSafeRssUrl(raw) {
    var u = String(raw || "").trim();
    if (!u) return true;
    try {
      var p = new URL(u);
      if (p.protocol !== "http:" && p.protocol !== "https:") return false;
      var h = p.hostname.toLowerCase();
      if (!h || h === "localhost" || h.endsWith(".local") || h.endsWith(".internal")) return false;
      if (/^(127\.|10\.|192\.168\.|169\.254\.|0\.)/.test(h)) return false;
      if (/^172\.(1[6-9]|2\d|3[01])\./.test(h)) return false;
      return true;
    } catch (e) {
      return false;
    }
  }

  var channelGrid = document.getElementById("channel-grid");
  var sportsOpts = document.getElementById("sports-opts");
  var customList = document.getElementById("custom-list");
  var output = document.getElementById("yaml-output");
  var warnBox = document.getElementById("setup-warn");
  if (!channelGrid || !output) return;

  var customCount = 0;

  CHANNELS.forEach(function (ch) {
    var label = document.createElement("label");
    label.className = "ch-item";
    var cb = document.createElement("input");
    cb.type = "checkbox";
    cb.className = "ch-chk";
    cb.value = ch.id;
    cb.checked = !!ch.checked;
    var wrap = document.createElement("div");
    var b = document.createElement("b");
    b.textContent = ch.emoji + " " + ch.title;
    var s = document.createElement("small");
    s.textContent = ch.desc;
    wrap.appendChild(b);
    wrap.appendChild(s);
    label.appendChild(cb);
    label.appendChild(wrap);
    channelGrid.appendChild(label);
  });

  function addCustomRow() {
    customCount += 1;
    var row = document.createElement("div");
    row.className = "custom-row";
    row.innerHTML =
      '<div class="custom-head"><span>自定义话题 #' + customCount + '</span><button type="button" class="btn-del">删除</button></div>' +
      '<div class="form-grid">' +
      '<label>板块名称<input type="text" class="c-title" placeholder="例如：新能源汽车"></label>' +
      '<label>监控关键词（逗号分隔）<input type="text" class="c-keys" placeholder="例如：固态电池, 自动驾驶, EV"></label>' +
      '</div>' +
      '<label class="full">可选 RSS 订阅地址（必须是公开 https:// 链接）<input type="url" class="c-rss" placeholder="可留空，不填就只按关键词全网搜索"></label>';
    row.querySelector(".btn-del").addEventListener("click", function () {
      row.remove();
      render();
    });
    row.querySelectorAll("input").forEach(function (inp) {
      inp.addEventListener("input", render);
    });
    customList.appendChild(row);
    render();
  }

  function renderSource(src, indent) {
    var lines = [];
    lines.push(indent + "- type: " + src.type);
    Object.keys(src).forEach(function (k) {
      if (k === "type") return;
      var v = src[k];
      if (Array.isArray(v)) {
        lines.push(indent + "  " + k + ": [" + v.map(yq).join(", ") + "]");
      } else if (typeof v === "number" || typeof v === "boolean") {
        lines.push(indent + "  " + k + ": " + v);
      } else {
        lines.push(indent + "  " + k + ": " + yq(v));
      }
    });
    return lines;
  }

  function render() {
    var warnings = [];
    var title = document.getElementById("opt-title").value.trim() || "每日简报";
    var shortName = document.getElementById("opt-short").value.trim() || "简报";
    var tzParts = document.getElementById("opt-tz").value.split("|");
    var lang = document.getElementById("opt-lang").value;
    var profile = document.getElementById("opt-profile").value.trim();

    var sportsChecked = false;
    var selectedIds = [];
    document.querySelectorAll(".ch-chk").forEach(function (cb) {
      if (cb.checked) {
        selectedIds.push(cb.value);
        if (cb.value === "sports") sportsChecked = true;
      }
    });
    sportsOpts.classList.toggle("hidden", !sportsChecked);

    var lines = [
      "# 由 MuseBrief 离线定制页生成 —— 不要在此文件填写任何 API Key、密码或邮箱",
      "site_title: " + yq(title),
      "short_name: " + yq(shortName),
      "timezone: " + tzParts[0],
      "timezone_label: " + yq(tzParts[1]),
      "language: " + lang,
      "lookback_hours: 48",
      "dedup_days: 14",
      "max_candidates: 45",
      "expose_profile_in_muse: false",
      "",
      "reader_profile: " + yq(profile),
      "",
      "ai:",
      "  base_url: https://api.deepseek.com",
      "  model: deepseek-chat",
      "",
      "sections:"
    ];

    CHANNELS.forEach(function (ch) {
      if (selectedIds.indexOf(ch.id) === -1) return;
      lines.push("  - id: " + ch.id);
      lines.push("    title: " + yq(ch.title));
      lines.push("    emoji: " + yq(ch.emoji));
      lines.push("    max_items: " + ch.max_items);
      if (ch.lookback_hours) lines.push("    lookback_hours: " + ch.lookback_hours);
      lines.push("    ai_hint: " + yq(ch.ai_hint));
      lines.push("    sources:");

      if (ch.isSports) {
        var leagues = [];
        document.querySelectorAll(".league-chk").forEach(function (lc) {
          if (lc.checked) leagues.push(lc.value);
        });
        if (!leagues.length) leagues.push("nba");
        var nbaTeams = document.getElementById("opt-nba-teams").value
          .split(/[,，\s]+/)
          .map(function (t) { return t.trim().toUpperCase(); })
          .filter(Boolean);
        leagues.forEach(function (lg) {
          lines.push("      - type: espn_sports");
          lines.push("        league: " + lg);
          if (lg === "nba" && nbaTeams.length) {
            lines.push("        teams: [" + nbaTeams.map(yq).join(", ") + "]");
          }
        });
        if (leagues.indexOf("nba") !== -1) {
          lines = lines.concat(renderSource({ type: "rss", name: "CBS Sports NBA", url: "https://www.cbssports.com/rss/headlines/nba/" }, "      "));
        }
        lines = lines.concat(renderSource({ type: "keywords", when: "2d", per_query: 8, queries: ["NBA 英超 欧冠 体育热点"] }, "      "));
      } else {
        ch.sources.forEach(function (src) {
          lines = lines.concat(renderSource(src, "      "));
        });
      }
      lines.push("");
    });

    var customIdx = 0;
    document.querySelectorAll(".custom-row").forEach(function (row) {
      var cTitle = row.querySelector(".c-title").value.trim();
      var cKeys = row.querySelector(".c-keys").value.split(/[,，、;；]+/).map(function (s) { return s.trim(); }).filter(Boolean);
      var cRss = row.querySelector(".c-rss").value.trim();
      if (!cTitle && !cKeys.length && !cRss) return;
      if (cRss && !isSafeRssUrl(cRss)) {
        warnings.push("自定义话题「" + (cTitle || "未命名") + "」的 RSS 地址不是安全的公开 http/https 域名，已自动忽略。");
        cRss = "";
      }
      customIdx += 1;
      lines.push("  - id: custom_" + customIdx);
      lines.push("    title: " + yq(cTitle || ("自定义话题 " + customIdx)));
      lines.push('    emoji: "🔖"');
      lines.push("    max_items: 8");
      lines.push("    ai_hint: " + yq("精选与该主题最相关、时效性强的权威信息。"));
      lines.push("    sources:");
      if (cKeys.length) {
        lines.push("      - type: keywords");
        lines.push("        when: 3d");
        lines.push("        per_query: 10");
        lines.push("        queries: [" + cKeys.map(yq).join(", ") + "]");
      }
      if (cRss) {
        lines.push("      - type: rss");
        lines.push("        name: " + yq(cTitle || "自定义订阅"));
        lines.push("        url: " + yq(cRss));
      }
      lines.push("");
    });

    var yamlText = lines.join("\n");
    if (SECRET_RE.test(yamlText)) {
      warnings.push("检测到你输入的文字里包含疑似 API Key 或 Webhook 密钥，请立即删除！密钥应填在 GitHub Secrets。");
    }
    if (EMAIL_RE.test(yamlText)) {
      warnings.push("检测到邮箱地址，为保护你的隐私，请不要写进 config.yaml（邮箱请填在 GitHub Secrets）。");
    }
    if (!selectedIds.length && customIdx === 0) {
      warnings.push("请至少勾选一个领域或添加一个自定义话题。");
    }

    warnBox.classList.toggle("hidden", !warnings.length);
    warnBox.textContent = warnings.join(" ");
    output.value = yamlText;
  }

  document.querySelectorAll("#opt-title, #opt-short, #opt-tz, #opt-lang, #opt-profile, #opt-nba-teams, .ch-chk, .league-chk").forEach(function (el) {
    el.addEventListener("input", render);
    el.addEventListener("change", render);
  });
  document.getElementById("btn-add-custom").addEventListener("click", addCustomRow);

  document.getElementById("btn-copy").addEventListener("click", function () {
    var btn = this;
    navigator.clipboard.writeText(output.value).then(function () {
      var orig = btn.textContent;
      btn.textContent = "已复制到剪贴板 ✅";
      setTimeout(function () { btn.textContent = orig; }, 2000);
    }).catch(function () {
      output.select();
      document.execCommand("copy");
    });
  });

  document.getElementById("btn-download").addEventListener("click", function () {
    var blob = new Blob([output.value], { type: "text/yaml;charset=utf-8" });
    var url = URL.createObjectURL(blob);
    var a = document.createElement("a");
    a.href = url;
    a.download = "config.yaml";
    a.click();
    setTimeout(function () { URL.revokeObjectURL(url); }, 1000);
  });

  render();
})();
