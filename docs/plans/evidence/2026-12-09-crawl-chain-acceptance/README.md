# 关键词采集链路真机验收（首次真实触发）

**结论：整条链路跑通，同时查出一个会静默吞内容的缺陷并当场修掉，v1.0.32 出厂镜像上复验通过。**

背景：`crawl_task` 表此前 **0 行**，`create_crawl_task` / `run_crawl_task` 这两个 MCP
工具从来只有「能 list 出来、能通过鉴权」的记录，**没有任何一次真实执行**。所以
「关键词采集能不能用」这件事一直没有证据。

本次在 NAS 上真机跑通了全链路，并修掉了一个真实数据缺陷。

## 环境

| 项 | 值 |
|---|---|
| NAS | fnOS，`192.168.2.4` |
| 版本 | v1.0.31（首次触发）→ **v1.0.32（含修复，出厂镜像复验）** |
| 入口 | MCP `http://192.168.2.4:9101/mcp` + REST `/api/skills/*`（9100） |
| 采集账号 | bilibili `众推帮`（id=2，`active`、`sync_enabled`） |
| worker 并发 | 2 槽 |

## 链路与逐环节证据

```
create_crawl_task → crawl job → run_crawl_task(worker) → crawler.search()
  → content_item 入库 + creator_profile + 指标快照
  → to_candidate 时建 media_asset + 入队 download
  → download handler 落盘
```

### 1. 建任务 + 触发

```
POST /api/skills/crawl-tasks {"platform":"bilibili","keyword":"AI编程","limit_per_run":20,...}
  → {"task_id": 4}
POST /api/skills/crawl-tasks/4/run
  → {"job_id": 3089, "status": "queued"}
```

MCP 工具同源（同一个 `skill_*` 函数体），v1.0.32 上 `tools/list` 仍是 49 个工具，
`create_crawl_task` / `run_crawl_task` 都在。

### 2. worker 执行（v1.0.31，修复前）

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

### 4. v1.0.32 出厂镜像复验

**这一节才是真正的验收**——上一节的前后对比跑的是 v1.0.31，修复只存在于本地代码。
v1.0.32 发布后，用**出厂镜像**（`ghcr.io/ly1713/platform-api:v1.0.32`）重跑同一条链路：

```
docker exec platform-api-platform-worker-1 python /tmp/probe.py crawl
2026-12-09 01:43:56 WARNING platform.crawl 采集到 3 条没有 external_id 的条目，已丢弃
                              （平台=bilibili 关键词='AI编程'）；这类条目无法入库也无法生成链接
```

```
crawl_run id=3  task_id=4  job_id=3089  status=success  fetched=17  added=17
content_item(source_kind='crawl') = 17 条，其中 external_id='' 的 0 条
url 不含 video/BV 的 0 条
content_metric_snapshot 17 条、creator_profile(bilibili) 23 条
```

✅ **`fetched == added`，零空 id、零死链**。修复在出厂镜像上确实生效。

`to_candidate=true` 再跑一次（keyword=露营, limit=2）：

```
crawl_run id=4  status=success  fetched=2  added=2
media_asset 9798/9799 (download_status=pending)
job_queue   3091/3092  (job_type=download)
```

### 5. 下载真的落盘（v1.0.32 出厂镜像）

```
handle_download(asset 9798) → job 3091 done
media_asset 9798: download_status=done
  relative_path=bilibili/众推帮/쏘베리Ssoberry/2026-12-09/BV18hhq6vES4
  video_file=连续四天暴雨露营_自然ASMR_BV18hhq6vES4.mp4
ffprobe: duration=8684.72s (2h24m)  size=1749360135 bytes (1.75 GB)
```

✅ **采集 → 入库 → 建候选 → 下载 → 落盘，端到端打通。**

### 6. 修复前后对比

| | fetched | added | 空 id 入库 |
|---|---|---|---|
| v1.0.31（修复前，AI编程/20） | 20 | 19 | 1 条 |
| v1.0.32（出厂镜像，AI编程/20） | 17 | 17 | 0 条 |
| v1.0.32（出厂镜像，露营/2） | 2 | 2 | 0 条 |

## 顺带确认的一个运维事实

`worker_concurrency=2`（`app/config.py:139`），两个 110 分钟转录就把槽全占满，
crawl / download / fetch_comments 全部在队列里等着。实测 crawl job 排队 6 分钟没被
领取（不是死锁，`claim()` 用 `FOR UPDATE SKIP LOCKED`，逻辑正常，就是没空槽）。
**长转录会阻塞采集，这是当前架构的实际行为**，不是 bug，但值得知道：想让采集及时，
要么提高并发，要么转录别一次堆两条长视频。

本次验收因此改用**只领 crawl / download 的临时探针**（`claim(job_types=['crawl'])`）
在 worker 容器里执行，避免抢走长转录——这是验收手法，不是产品能力。

## 测试与变异验证

新增 `tests/test_crawler_missing_external_id.py`（5 条），其中一条按真实响应复现
（20 条里 1 条无 bvid）。**变异验证**：把过滤函数改成直接返回原列表 → 3 条红
（`test_search_drops_items_without_external_id`、`test_search_logs_how_many_were_dropped`、
`test_bilibili_empty_bvid_never_reaches_upsert`），恢复后全绿。全量 `1765 passed, 2 skipped`。

## v1.0.32 升级与回归

| 项 | 结果 |
|---|---|
| 主栈升级 | `pull` + `up -d` → api / worker / updater 全部 `ghcr.io/ly1713/platform-api:v1.0.32` |
| `/api/system/version` | `v1.0.32`，`git_commit=b714b736`，`db_in_sync=true`（0039/0039） |
| `.env` pin | `PLATFORM_VERSION=v1.0.32`、`PLATFORM_UPDATER_VERSION=v1.0.32`，`docker compose config` 解析一致 |
| MCP 独立栈 | v1.0.31 → v1.0.32，49 工具、3 资源（1134/399/402 字符）全部可读，无效 Key 401 |
| 回滚备份 | `src/.env.bak-*`、`platform-api-mcp/.env.bak-*` |
| 冻结/恢复 | 升级前停 worker 把 2 个长转录放回队列（attempts 归 0），升级后自动恢复，预算没烧 |
| 近 24h 失败任务 | 0 |

## 清理

测试用的 `crawl_task` 4/5、`crawl_run` 3/4、`content_item(source_kind='crawl')` 19 条、
`job_queue` 3089-3092 全部删除；两个测试素材（9798/9799）走
`storage_lifecycle.complete_asset_deletion` 删除（含 1.75GB 磁盘文件），
空的 `bilibili/众推帮/...` 目录一并移除。

核对结果：

```
crawl_task=0  crawl_run=0  content_item(source_kind='crawl')=0
/mnt/douyin-archive/bilibili  已不存在
```

## 未验证到的部分（如实记录）

- **长视频转录（110 分钟级）仍未观察到跑完**。NAS 上 CPU 转录要 5–7 小时，
  4 个任务（2054/3083/3088 + 恢复的 1875/1876）目前只能确认「在跑」。
- **`handle_download` 的第二个任务（3092）没有跑完**：第一个已经证明落盘环节正常，
  为省时间把第二个标为取消并清理。多任务并发下载的行为未单独验证。
