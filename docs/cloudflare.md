# Cloudflare

HLTV 列表页和详情页都在 Cloudflare 后面。页面在常驻 headed Chrome 的 keeper 标签页里取。

1. VPS 跑 `hltv-chrome`（headed + Xvfb）。keeper tab 挂在 `https://www.hltv.org/matches`。不要 `--headless`。
2. bot 只 attach `:9222`，在这个 tab 里 `fetch` 赛程、赛事和终分页。
3. fetch 瞬时 403 / challenge 先短退避重试（大约 3 次，合计不到 20 秒），不重载页面。多次仍失败，且 keeper 快照确认是挑战页，才重载 keeper 页，并等到 load 完成再抓一次（90 秒内只重载一次）。noVNC 常开，bot 不看 vnc 开关决定是否重载或清多余标签；重载没用就直接在 noVNC 过 Turnstile。不要重启 `hltv-chrome`。标签页正常时不要发「去过 Turnstile」的告警。
4. 关 keeper 线程：`HLTV_CDP_URL=off`。

部署只 `restart hltv-bot`。Chrome 挂了是维护事件：`systemctl start hltv-chrome`，再 VNC。
