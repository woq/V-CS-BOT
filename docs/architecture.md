# 现行架构（`main`）

以代码为准；本页是速查。细节命令见 `AGENTS.md` / `/hltv`。

```
Telegram 群/私聊
       ↕
hltv-bot（systemd，MemoryMax≈400M）
  ├─ keeper 线程 ──attach──► :9222 CDP
  ├─ keeper tab 内 fetch(HTML)
  └─ /watch 比分 ←── 赛程总页 HTML（reminders / fetch_matches）

hltv-chrome（systemd，Restart=no，headed + Xvfb）
  └─ keeper tab https://www.hltv.org/matches
        自续 __cf_bm；人 VNC(6080) 过 Turnstile
```

页面 HTML 只在 keeper 标签页里取。关 keeper：`HLTV_CDP_URL=off`。

改代码后在机上 `systemctl restart hltv-bot`。不要 start/restart `hltv-chrome`。
