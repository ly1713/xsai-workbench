# 关键词采集链路真机验收（首次真实触发）

**结论：整条链路跑通，同时查出一个会静默吞内容的缺陷并当场修掉。**

背景：`crawl_task` 表此前 **0 行**，`create_crawl_task` / `run_crawl_task` 这两个 MCP
工具从来只有「能 list 出来、能通过鉴权」的记录，**没有任何一次真实执行**。所以
「关键词采集能不能用」这件事一直没有证据。

本次在 NAS 上真机跑通了全链路，并修掉了一个真实数据缺陷。

## 环境

| 项 | 值 |
|---|---|
| NAS | fnOS，`192.168.2.4` |
| 版本 | v1.0.31（验收）→ v1.0.32（含本次修复） |
| 入口 | MCP `http://192.168.2.4:9101/mcp`（远程 Agent 的真实入口） |
| 采集账号 | bilibili `众推帮`（id=2，`active`、`sync_enabled`） |
| worker 并发 | 2 槽 |

## 链路与逐环节证据

```
create_crawl_task → crawl job → run_crawl_task(worker) → crawler.search()
  → content_item 入库 + creator_profile + raw_payload + 指标快照
  → to_candidate 时建 media_asset + 入队 download
  → download handler 落盘
```

### 1. MCP 工具建任务 + 触发

```
tools/call create_crawl_task {"platform":"bilibili","keyword":"AI编程","limit_per_run":20,...}
  → isError: False, {"task_id": 1}
tools/call run_crawl_task {"task_id": 1}
  → isError: False, {"job_id": 3080, "status": "queued"}
```

✅ 两个工具在真实入口上可用，不是摆设。

### 2. worker 执行

```
crawl_run id=1  task_id=1  job_id=3080  account_id=2
status=success  fetched=20  added=19  error=''
started_at=2026-12-09 01:05:06.347   finished_at=2026-12-09 01:05:12.308
```

✅ 6 秒跑完，账号自动选中 `众推帮`。**但 `fetched=20 / added=19` 差了一条**——
这一条偏差就是下面那个缺陷。

### 3. 查出的缺陷：空 `external_id` 会静默吞内容

差的那条查出来是：

```
content_item id=9941  external_id=''  url='https://www.bilibili.com/video/'  content_type=video
title='小白都能学的AI编程实战：从0带你做出产品'  author='程序员鱼皮'
```

B 站搜索响应里这条**没有 `bvid`**，而 `search_bilibili` 无条件写
`r.get("bvid", "")`。两条后果：

1. **死链**：`url` 指不回任何作品，这条素材永远下载不了。
2. **静默吞内容（真正严重）**：`content_item` 上有唯一约束
   `uq_content_item_platform_external_account (platform, external_id, account_id)`。
   空 id 会命中它 → 此后**任何**同样没有 id 的作品都被 `_upsert` 判成「已存在」
   直接丢弃。所有无 id 条目共用一个身份，越抓越少，界面上只表现为「少了几条」。

五个平台里**只有** `kuaishou._normalize_feed` 写了 `if not photo_id: return None`，
bilibili / douyin / xhs 都没做。douyin 有 `if not aw: continue` 但不查 `aweme_id`
本身，xhs 不查 `n.get("id")`。

**修法**：放在 `crawler.search()` 这个所有平台的唯一出口上统一过滤，不指望每个平台
各自记得加。同时记 WARNING 说明丢了几条——静默丢内容是这条 bug 最难受的地方。

### 4. 修复前后对比（同一台 NAS，同样的代码路径）

| | fetched | added | 空 id 入库 |
|---|---|---|---|
| 修复前（keyword=AI编程, limit=20） | 20 | 19 | 1 条 |
| 修复后（keyword=仓鼠, limit=3） | 3 | 3 | 0 条 |

### 5. 下游各环节都真实产出

```
content_item (source_kind='crawl')     18 条   # 19 减掉删掉的脏数据
content_metric_snapshot                18 条
creator_profile (bilibili)             19 条
```

`to_candidate=false` 时 **0 条 media_asset** —— 开关生效，不会凭空造下载任务。
`to_candidate=true` 时：

```
content 9958/9959/9960  →  media_asset 9795/9796/9797 (download_status=pending)
                        →  job_queue 3085/3086/3087 (job_type=download)
```

### 6. 下载真的落盘

```
handle_download(asset_id=9795) → JobOutcome(ok=True)
media_asset 9795: download_status=done
  relative_path=bilibili/众推帮/小海豚玩具屋/2026-12-09/BV1zu4y1X7ub
  video_file=🐹仓鼠逃离七彩水迷宫_ 最佳合辑_BV1zu4y1X7ub.mp4
ffprobe: duration=2416.27s  size=768248375 bytes
```

✅ 768MB / 40 分钟的真实视频落盘。**采集 → 入库 → 建候选 → 下载 → 落盘，端到端打通。**

## 顺带确认的一个运维事实

`worker_concurrency=2`，两个 110 分钟转录就把槽全占满，crawl / download /
fetch_comments 全部在队列里等着。实测 crawl job 排队 6 分钟没被领取（不是死锁，
`claim()` 逻辑正常，就是没空槽）。**长转录会阻塞采集，这是当前架构的实际行为**，
不是 bug，但值得知道：想让采集及时，要么提高并发，要么转录别一次堆两条长视频。

## 测试与变异验证

新增 `tests/test_crawler_missing_external_id.py`（5 条），其中一条按真实响应复现
（20 条里 1 条无 bvid）。**变异验证**：把过滤函数改成直接返回原列表 → 3 条红
（`test_search_drops_items_without_external_id`、`test_search_logs_how_many_were_dropped`、
`test_bilibili_empty_bvid_never_reaches_upsert`），恢复后全绿。全量 `1765 passed, 2 skipped`。

## 清理

测试用的 crawl_task 1/2、队列里的 3084-3087、脏数据 `content_item 9941` 全部删除；
三个测试素材走 `storage_lifecycle.complete_asset_deletion` 删除（含磁盘文件），
空目录一并移除。素材库根目录恢复原状（原本只有抖音 archive 的博主目录，
我建的 `bilibili/` 已不在了）。
