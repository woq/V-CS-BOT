# hltv-bot

HLTV 赛程/赛事提醒 + 赛程总页比分监控。时间 **CST**。通知发到已授权群，默认无声。

默认 **headed Chrome + Xvfb**（`hltv-chrome`），在 keeper tab 里拉 HTML。`HLTV_CDP_URL=off` 关掉 keeper 线程。

## 文档

| 文档 | |
|---|---|
| [docs/architecture.md](docs/architecture.md) | 现行 `main` 架构速查 |
| [docs/hltv-api.md](docs/hltv-api.md) | 非官方 HLTV 接口：赛程列表和单场终分 |
| [docs/cloudflare.md](docs/cloudflare.md) | keeper tab 与 Turnstile |
| [docs/event-skins.md](docs/event-skins.md) | 赛事卡面 |
| [deploy/chrome-session/README.md](deploy/chrome-session/README.md) | VPS 常驻 Chrome + Xvfb（bot 只 attach `:9222`） |

## 安装

```bash
uv sync
uv run python -m hltv_bot bot
```

依赖：`python-dotenv`、`pillow`、`weasyprint`、`pypdfium2`、`websocket-client`（CDP）。Telegram 仍用标准库 urllib。

## 服务器

用 **systemd**，别用 tmux。Chrome 的装法见 [deploy/chrome-session/README.md](deploy/chrome-session/README.md)。

```bash
git clone https://github.com/woq/V-CS-BOT.git /opt/hltv-bot
cd /opt/hltv-bot
uv sync
cp .env.example .env
install -m 644 deploy/hltv-bot.service /etc/systemd/system/hltv-bot.service
# uv 不在 /root/.local/bin/uv 时，改 unit 里 ExecStart
systemctl daemon-reload
systemctl enable --now hltv-bot
```

改代码后：`git pull && uv sync && systemctl restart hltv-bot`。不要 `start` / `restart` `hltv-chrome`。

## Telegram

```bash
cp .env.example .env
# TELEGRAM_BOT_TOKEN=...
# TELEGRAM_ADMIN_IDS=
uv run python -m hltv_bot bot
```

### 命令分类速查

权限：已授权群成员 / 本群群管 / owner（`TELEGRAM_ADMIN_IDS`）。详见 `/hltv`。

| 类别 | 命令 | 说明 |
|---|---|---|
| **公开（已授权群）** | `/matches` `/events` `/bump` `/hltv` | 列表默认图片；`text` 纯文本；`/bump` 置顶比分卡 |
| **本群群管** | `/watch` `/watch off` `/stop` | 本群多场比分开/关；`/stop` **只关本群比分** |
| | `/follow` `/unfollow` | 本群单场通道（不带比赛 id） |
| | `/allow` `/deny` | 本群加入/移出通知白名单（远程 `-100…` 仅 owner） |
| **仅 owner** | `/reminder` `/track` `/untrack` | 赛事预览；全局赛程/赛事提醒 |
| | `/follow id` `/ignore` `/cover` … | 全局名单 |
| | `/stars` `/digest` `/window` `/silent` | 全局配置 |
| | `/status` `/groups` `/debug` | 运维 |

owner Telegram user id 通过 `.env` 里 `TELEGRAM_ADMIN_IDS` 设置（逗号分隔）。

### 核心工作流与功耗机制

- **群组白名单与静音**：拉进群后由本群群管或 owner 发 `/allow`。开赛、比分、赛事提醒只发这些群，默认无声（owner `/silent off` 响铃）。
- **自然比赛日周期**：CST 10:00 → 次日 10:00。
- **比分监控**：跟赛程总页 HTML。进入 LIVE 发卡并提速；Map/Match winner 等按列表变化推；打完后拉长间隔。
- **自适应反爬**：LIVE 高频；遇 CF/频控阶梯退避后回落。
- **消息**：`/matches` `/events` 等交互约 30s 自删；比分/提醒卡保留。
- **权限**：群管管本群开关；全局配置 / 名单仅 owner。

## 建议跑在哪

启动时会调用 Telegram `setMyCommands`。若群里 bot 收不到命令，去 @BotFather → /setprivacy → Disable。

限流：`/matches`、`/events` 8 秒；列表缓存 45 秒；提醒大约每 90 秒看一次页面。

Bot 默认 `HLTV_LOG=DEBUG`。改成 INFO：`HLTV_LOG=INFO uv run python -m hltv_bot bot`。

提交或 push 前跑 `AGENTS.md` 里那条 pytest。
