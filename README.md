# hltv-bot

HLTV 赛程、赛事提醒与比分监控。通知发往 Telegram，时间均为 CST。仅发送到已授权群，默认关闭提示音。

赛程页由常驻 headed Chrome（Xvfb，服务名 `hltv-chrome`）打开。bot 在该标签页内读取 HTML。`HLTV_CDP_URL=off` 时不连接 Chrome。

## 文档

| 文档 | 内容 |
|---|---|
| [docs/architecture.md](docs/architecture.md) | 架构 |
| [docs/hltv-api.md](docs/hltv-api.md) | 赛程列表与单场终分的 HTML 字段 |
| [docs/cloudflare.md](docs/cloudflare.md) | Cloudflare 拦截后的处理 |
| [docs/event-skins.md](docs/event-skins.md) | 赛事卡片样式 |
| [deploy/chrome-session/README.md](deploy/chrome-session/README.md) | 服务器上的 Chrome |

## 安装

依赖由 uv 按 `pyproject.toml` 安装。

```bash
uv sync
cp .env.example .env
uv run python -m hltv_bot bot
```

`.env`：

- `TELEGRAM_BOT_TOKEN`：Telegram 机器人 token
- `TELEGRAM_ADMIN_IDS`：管理员的 Telegram 用户 id，多个以逗号分隔

## 部署

进程由 systemd 管理。Chrome 的安装步骤见 [deploy/chrome-session/README.md](deploy/chrome-session/README.md)。

```bash
git clone https://github.com/woq/V-CS-BOT.git /opt/hltv-bot
cd /opt/hltv-bot
uv sync
cp .env.example .env
install -m 644 deploy/hltv-bot.service /etc/systemd/system/hltv-bot.service
# uv 不在 /root/.local/bin/uv 时，修改 unit 的 ExecStart
systemctl daemon-reload
systemctl enable --now hltv-bot
```

更新代码：

```bash
git pull && uv sync && systemctl restart hltv-bot
```

`hltv-chrome` 保持运行。该进程重启后需要重新通过 Turnstile。

## 命令

权限分为已授权群成员、本群群管理员、机器人管理员（`TELEGRAM_ADMIN_IDS`）。群内 `/hltv` 返回同一份说明。

| 权限 | 命令 | 作用 |
|---|---|---|
| 已授权群成员 | `/matches` `/events` | 比赛列表、Major 与一线赛事。默认图片，参数 `text` 为纯文本 |
| 已授权群成员 | `/bump` | 将比分卡置顶 |
| 本群群管理员 | `/watch` `/watch off` | 开启或关闭本群多场比分 |
| 本群群管理员 | `/stop` | 关闭本群比分推送 |
| 本群群管理员 | `/follow` `/unfollow` | 开启或关闭本群单场推送，不带比赛 id |
| 本群群管理员 | `/allow` `/deny` | 将本群加入或移出通知名单 |
| 机器人管理员 | `/reminder` | 向当前对话发送赛事卡预览 |
| 机器人管理员 | `/track` `/untrack` | 开启或关闭全局赛程与赛事提醒 |
| 机器人管理员 | `/follow <id>` `/ignore` `/cover` | 修改全局比赛名单 |
| 机器人管理员 | `/stars` `/digest` `/window` `/silent` | 星级、赛程发送钟点、提醒窗口、提示音 |
| 机器人管理员 | `/status` `/groups` `/debug` | 运行状态、已授权群、调试信息 |
| 机器人管理员 | `/allow -100…` | 授权其他群 |

## 运行

新群由本群群管理员或机器人管理员执行 `/allow` 后收到开赛、比分和赛事提醒。默认无提示音。机器人管理员执行 `/silent off` 后开启提示音。

比赛日为每天 CST 10:00 至次日 10:00。

比分读取赛程总页。比赛进入 LIVE 后发送记分卡，并按列表变化推送地图结果与比赛结果。

赛程列表有缓存。`/matches` 与 `/events` 发出的图片在约 30 秒后删除，比分与提醒保留。
