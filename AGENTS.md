# Agent notes

## 主线

主线在 `main`：赛程/赛事提醒 + 赛程总页比分监控。常驻 **headed Chrome + Xvfb**（`hltv-chrome`）；bot `run()` 里起 keeper 线程（只 attach `:9222`）。**不要** `--headless`，**不要** deploy 时 `systemctl start/restart hltv-chrome`。

- 页面 HTML 只在 keeper tab 里 `fetch`。关 keeper：`HLTV_CDP_URL=off`。
- fetch 遇到瞬时 403 / challenge 时，先在 keeper 标签页里短退避重试（大约 3 次，合计 10–20 秒），不要立刻重载。多次仍失败，并且 keeper 最近一次快照确认是挑战页（没有可用的 `cf_clearance`，或标题是 Just a moment），才重载 keeper 页，并等到这次 load 完成再抓一次（`http.CHROME_RELOAD_GAP` 90 秒内只重载一次）。noVNC 现在常开，重载与清多余标签不看 vnc 开关；重载没用就直接在 noVNC 过 Turnstile，不要重启 `hltv-chrome`。标签页正常时不要发「去过 Turnstile」的告警。`/status` 顶行有版本、build 时间、commit、运行时长。
- 战队/赛事图标由 `img-cdn` 提供，它按 `Accept` 协商：**要 AVIF 就给 AVIF**，卡片（WeasyPrint）画不出来。请求一律用 `image/png,image/webp,image/svg+xml,…`；万一回来 WebP/AVIF 也要转 PNG（`team_logos._as_image`）。keeper tab 里抓图用 `credentials: "omit"`，带 cookie 的跨站 fetch 会被拦。
- 通知只发 `data/chats.json` 里的群，默认 `disable_notification`（`/silent off` 才响）。
- 权限：本群 Telegram 群管可 `/watch` `/stop` `/follow`（本群开关）`/allow`（本群）等；已授权群成员可 `/bump`；**仅** `TELEGRAM_ADMIN_IDS`（owner）可 `/silent` `/stars` `/track` `/ignore` 及全局名单、远程 `/allow -100…`。
- 时间一律 **CST**。
- 比赛与比分监控（`/watch`）：
  - 范围与星级：星级达到 `/stars`（默认 1）**并且** 赛事名是 Major/T1，或通过 owner `/follow id`、`/cover` 特别关注。
  - 自然比赛日：以每日 CST 10:00 至次日 10:00 为一个比赛日周期（`digest_morning` 默认 10），涵盖国外跨午夜全部赛事。
  - 开赛与更新流转：比分**只跟赛程总页** HTML（一份请求覆盖同时 LIVE 的 BO1/BO3/BO5）。进入 LIVE 发预告/记分卡并提速；之后 Map winner / Match winner / 半场等按列表变化推送。回合和地图分开校验，比分只允许不减；列表缺席或整页为空先留 12 秒再终局。终局时**不**用列表最后一读（它常停在这一图的决胜局之前，只有 12–6 且系列是 1–1），而是抓一次该场 `/matches/{id}` 页面，按 `results-team-score` + `results-left/right won` 取每图终分与胜者再出 Match winner（`matches.fetch_match_result`、`reminders.apply_final_result`）。开赛前约 45 分钟起加快轮询；**没有**单独的「开赛前 15 分钟」推送。
  - 低功耗与自适应反爬：无 LIVE 且无临近铃时拉长间隔（赛事提醒开着时轮询最长约 1 小时，否则可到约 6 小时）；LIVE 期间 1–1.5s；遇网络/CF/频控阶梯退避，恢复后回落。
  - 控制指令：`/watch` 打开本群多场并输出至次日 10:00 赛程摘要（进程首次成功轮询只记账不刷屏），`/watch off` 关本群多场，`/stop` **只关本群比分**（全局赛程/赛事提醒用 owner `/untrack`），`/ignore id`（owner）丢掉一场。
- 赛事：只要 Major / T1。窗口是开赛前 N 天到前 N 小时（`/window`，默认 7 天 → 6 小时）。窗口里每天 CST 09:00 推一次，只发 `data/chats.json` 里的群，不发给管理员。进程第一次记下钟点时不补发。之后错过只补最近这一档。`/reminder`（owner）把当前赛事卡发到本对话，不记账。
- `/matches`、`/events` 默认发图片卡片（带 `text`/`txt` 发纯文本），30 秒后删。`/watch` 本身是文字摘要，不是图片卡。

## 提交 / push 前

```bash
uv run pytest tests/test_rich_message.py tests/test_format.py tests/test_watch_flush.py tests/test_gaps.py tests/test_cdp_cookies.py tests/test_cdp_client.py tests/test_keeper.py tests/test_http_chrome.py tests/test_cmd_perms.py tests/test_reminders.py tests/test_chats.py -q
```

不要用「源码里禁止 sendMessage」这种检查。`test_gaps.py` 核对出站间隔有没有漏（HTML 1s、poll、Telegram edit / 429 / getUpdates、unit 不拉起 Chrome）。

## 服务器

地址在 [`private/deploy.md`](private/deploy.md)。该目录不入库。没有 GitHub Actions。上机自己 `uv sync`，再 `systemctl restart hltv-bot`，不要动 Chrome。

## 其它文档

- `docs/architecture.md` — 现行架构速查（`main`）
- `docs/hltv-api.md` — HLTV 非官方接口
- `docs/cloudflare.md` — keeper tab 与 Turnstile
- `deploy/chrome-session/README.md` — VPS headed Chrome + Xvfb + noVNC
- `docs/event-skins.md` — 赛事专属卡面。新一届改 `hltv_bot/skins.py`，步骤以该文档为准

