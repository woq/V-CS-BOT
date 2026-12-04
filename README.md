# hltv-bot

这是一个看 HLTV 的 Telegram 机器人。赛程、赛事和比分都发到群里，时间用北京时间。只有允许过的群收得到，发出去默认不响。

页面是一台一直开着的 Chrome 在看，bot 就读这个页面。这台 Chrome 怎么装，写在 [deploy/chrome-session/README.md](deploy/chrome-session/README.md)。不想连它的话，把 `HLTV_CDP_URL` 设成 `off`。

别的说明：[现在怎么串的](docs/architecture.md)，[页面上读哪些字段](docs/hltv-api.md)，[被 Cloudflare 拦住了怎么办](docs/cloudflare.md)，[某一届赛事的卡片](docs/event-skins.md)。

## 跑起来

自己电脑上：

```bash
uv sync
cp .env.example .env
uv run python -m hltv_bot bot
```

`.env` 里填机器人 token，还有管理员的 Telegram id。id 写在 `TELEGRAM_ADMIN_IDS`，好几个人就用逗号隔开。

放到服务器上，用 systemd 挂着：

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

代码改完以后拉下来，再装一次依赖，然后重启 bot：`git pull && uv sync && systemctl restart hltv-bot`。Chrome 让它接着开。Chrome 重启过的话，人机验证会掉，得重新去页面上过一次。

## 群里怎么用

群里发 `/hltv` 也能看到命令说明。

已经允许的群里，谁都可以看比赛 `/matches`、看赛事 `/events`。想要文字就在后面加 `text`。`/bump` 是把某场的比分卡再顶上来。

这个群的管理员管本群。`/watch` 打开多场比分，`/watch off` 关掉，`/stop` 只关比分推送。`/follow` 和 `/unfollow` 是本群单场推送的开关。`/allow` 是让这个群开始收消息，`/deny` 是不要再发了。

机器人管理员管所有群：赛事预览、提醒开不开、盯哪些比赛、每天几点发、最低几颗星、响不响，以及看现在跑得怎么样。要允许另一个群，就在 `/allow` 后面加上那个群的 id。

群拉进来以后，得先有人发一次 `/allow`，这个群才收得到开赛、比分和赛事提醒。默认不响，管理员发 `/silent off` 才会响。

一天从早上 10 点算到第二天早上 10 点。比分跟着赛程那一页走，开打了发一张卡，有变化再发。列表有缓存。查列表发出来的图过一会儿自己删，比分和提醒留在群里。
