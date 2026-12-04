# HLTV 接口（非官方）

HLTV 没有公开的 REST API。本项目读赛程总页和单场页的 HTML。Cookie / keeper 见 [cloudflare.md](cloudflare.md)。

## 比赛列表

```
GET https://www.hltv.org/matches
Accept: text/html
```

返回 HTML。解析 `href="/matches/{id}/{slug}"`，再从链接附近抽取队名、赛事、星级、开赛时间。

| 字段 | 含义 |
|---|---|
| `id` | 比赛数字 id |
| `url` | 绝对地址 |
| `team1` / `team2` | 队名 |
| `team1_logo` / `team2_logo` | 赛程页该行队标 |
| `event` | 赛事名 |
| `event_id` / `event_logo` | 赛程行上的赛事 id 和赛事 logo |
| `title` | `{team1} vs {team2}` |
| `live` | `"1"` / `"0"` |
| `stars` | 0–5 |
| `unix` | `data-unix`（毫秒或秒） |
| `time` | 转 CST |

列表页缓存 45 秒。CLI：`python3 -m hltv_bot matches`。

## 单场页终分

系列从赛程总页消失时，再抓一次 `https://www.hltv.org/matches/{id}`。每张图用 `results-team-score` 和 `results-left` / `results-right` 上的 `won` 取终分和胜者。
