# Cloudflare

HLTV 列表页和详情页都在 Cloudflare 后面。页面在常驻 headed Chrome 的 keeper 标签页里取。

1. VPS 跑 `hltv-chrome`（headed + Xvfb）。keeper tab 挂在 `https://www.hltv.org/matches`。不要 `--headless`。
2. bot 只 attach `:9222`，在这个 tab 里 `fetch` 赛程、赛事和终分页。
3. 标签页被拦时先重载 keeper 页（90 秒内只做一次）。重载没用就 SSH noVNC 过 Turnstile。不要重启 `hltv-chrome`。
4. 关 keeper 线程：`HLTV_CDP_URL=off`。

部署只 `restart hltv-bot`。Chrome 挂了是维护事件：`systemctl start hltv-chrome`，再 VNC。
