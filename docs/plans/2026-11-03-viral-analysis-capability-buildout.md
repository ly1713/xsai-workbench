# 爆款分析能力补齐（对齐成熟项目）

日期：2026-11-03
状态：已实施（验收证据见 `docs/plans/evidence/2026-11-03-viral-analysis-capability-buildout/result.json`）

## 背景

调查了 4 个成熟项目的实际实现（Opus Clip、AI-Youtube-Shorts-Generator 5.7k★、
hotclip 421★、douyin-viral-analysis），把其中 5 条可复用的做法全部落地：

1. 长视频分块 + 时间偏移（顺带修掉 CFG-28）
2. 多路视听信号驱动选段
3. 品类路由 + 三套证据权重
4. 两级漏斗（本地小模型初筛，可选开关）
5. 爆点判据独立成表

用户已确认：分块理解 + 汇总；信号**直接驱动选段**（对齐 HotClip）；
品类路由做**完整三套权重体系**；漏斗**要做但可选开关**。

## 现状约束（已核实）

- 迁移 head = `0033`
- `process_settings` 是 KV + 默认值 + API 校验的成熟模式，新配置一律走这里
- `understand_service._ensure_inline` 目前按短边 + 固定 CRF + 固定 96k 音频 → 长视频必然失败
- `VideoUnderstanding.timeline` 用**绝对秒数**，转录分段也是绝对秒数 → 分块偏移可加
- `workflow.STEPS` 是声明式 DAG，新增步骤要注册
- ffmpeg 6.1 支持 `ebur128`（响度）、`scdet`（镜头切换）、`astats`
- 测试基线 1229 passed, 3 skipped

---

## 一、长视频分块（P1，修 CFG-28）

### 1.1 压缩改成按体积反算

`_ensure_inline` 重写：
- 用 `ffprobe` 拿时长与音频码率
- 目标总码率 = (上限字节 × 0.9) / 时长；音频预算 `min(96, 总码率×0.25)` kbps
- 视频用 `-b:v` + `-maxrate`/`-bufsize`（不再纯 CRF）
- 仍超限 → 抛 `VideoTooLarge`（新的不可重试异常），带明确修复建议
- 保留 `_short_side_filter` 按短边缩放

### 1.2 分块理解

新增 `app/modules/video_chunking.py`（纯函数）：
- `plan_chunks(duration, target_seconds, overlap_seconds) -> list[ChunkRange]`
- 默认目标 300s、重叠 15s（重叠给跨块内容留上下文）
- `shift_timeline(timeline, offset) -> list`：模型返回的相对 `t` 加偏移

`understand_service.run_understand` 改为：
- 时长 ≤ 阈值 → 现有单次路径（行为不变）
- 时长 > 阈值 → 逐块切出临时文件 → 各块压缩 + 理解 → timeline/dimensions 合并
  → 最后一次纯文本调用汇总（`text_analysis`, operation=`understand_rollup`）

新增设置：`understand_chunk_seconds`（默认 300）、`understand_chunk_overlap`（默认 15）、
`understand_chunk_threshold`（默认 600）

### 1.3 汇总

`app/modules/understand_rollup.py`：把各块 summary/dimensions/timeline 拼成一次
文本调用，产出整体 summary + dimensions；timeline 由各块按偏移拼接，不重生成。

---

## 二、多路信号层（驱动选段）

新增 `app/modules/video_signals.py`（纯函数 + 一处 ffmpeg 采集）：

采集（`collect_signals(video_path) -> MediaSignals`）：
- **响度峰值**：`ffmpeg -af ebur128=metadata=1` → 每秒响度，找显著高于中位的持续区间
- **镜头切换**：`ffmpeg -vf scdet` → 切换时刻 → 按窗口统计密度
- **运动量**：帧差（`-vf select + signalstats` 或缩小后帧差），每秒一个分数
- 每项带 `duration_seconds` 上限保护，超长视频降采样

融合（`fuse_moments(signals, weights, ...) -> list[Moment]`）：
- 按权重把各信号归一化后合成一条时间轴热度曲线
- 从曲线上取非极大值抑制后的窗口

产出 `highlight_candidates`：`[{start, end, score, drivers: {...}}]`

落库：`VideoUnderstanding.signals`（JSON）+ `VideoUnderstanding.moments`（JSON）

---

## 三、品类路由 + 三套权重

新增 `app/core/evidence_class.py`：
- `EVIDENCE_CLASSES`：`words` / `reaction` / `visual`
- `DEFAULT_TYPE_EVIDENCE`：把现有 16 个类型映射到证据类别
- `DEFAULT_MOMENT_WEIGHTS`：三类各自的信号权重（对齐 HotClip 的量级）
- 走 `process_settings` KV，可在线改

消费者：
- `understand_service`：按证据类别切换提示词侧重（visual 类要求更多画面维度）
- `video_signals.fuse_moments`：按类别取权重
- `breakdown`：在提示词里给出「本片主要证据在话里/反应里/画面里」

---

## 四、两级漏斗（可选开关）

新增 `app/modules/prefilter.py`：
- `chunk_by_chars(segments, target)`：按整句切块
- `select_windows(chunks, llm) -> list[Window]`：小模型圈入围区间
- `strip_think_blocks`：剥 ` thinking`
- **fail-open**：任何异常/超时一律返回 `None`，调用方回退全文

接入：`understand_service` 与 `breakdown_service` 在送大模型前可选先跑漏斗。

设置：`prefilter_enabled`（默认 **false**）、`prefilter_model`（空=用 text_analysis 的模型）、
`prefilter_min_chars`（默认 3000）、`prefilter_timeout_sec`（默认 120）

---

## 五、爆点判据独立成表

新增 `app/core/hook_criteria.py`：
- `DEFAULT_HOOK_CRITERIA`：8 条排序判据（钩子/情绪峰值/观点炸弹/反转/冲突/金句/故事高潮/实用价值）
- 走 KV，可在线改
- `breakdown.build_breakdown_prompt` 把判据表注入 system prompt
- 拆解输出新增 `hook_matches`：命中了哪几条判据 + 在哪一段

---

## 六、数据库迁移

`0034_analysis_capabilities.py`：
- `video_understanding` 加 `evidence_class`(str) / `signals`(JSON) / `moments`(JSON) /
  `chunk_count`(int) / `chunk_plan`(JSON)
- 用 `batch_alter_table`（SQLite 兼容）

---

## 七、前端

- 设置页「视频理解」区：分块参数、信号开关、漏斗开关与模型
- 设置页新增「爆点判据」可编辑列表
- 素材详情：展示证据类别、信号时间轴、候选片段

---

## 八、验证

1. 单测：分块计划/偏移、信号解析（用预置 ffmpeg 输出文本）、权重融合、
   漏斗 fail-open、判据注入、迁移升降级
2. 真实素材：18 分钟那条视频端到端跑通（当前 100% 失败）
3. 回归：全量 pytest + 前端 build
4. 台账：CFG-28 关闭，新增条目按需

## 实施顺序

1 → 2 → 3 → 5 → 4 → 6 → 7 → 8

先做 1（硬缺陷）、2（数据的源头）、3（权重依赖 2）、5（零成本）、4（可选）。

---

## 实施记录（2026-11-03）

### 与原计划的偏差

1. **切块改成一趟编码**。原计划是「切出临时文件 → 走 `_ensure_inline` 压缩」，实测这条路
   对一条 300 秒竖屏块要 211 秒（先 `-crf 23` 切出 27MB，再压成 13MB，同一段画面编码两遍）。
   改成切块时直接按目标码率编码（`_cut_chunk(..., max_mb=)`），单块降到 87 秒。
2. **`-ss` 放在 `-i` 之前**。转码场景下 ffmpeg 默认 `-accurate_seek` 会解码并丢弃多出的小段，
   切点仍然精确；放 `-i` 之后则要从文件开头逐帧解码，18 分钟视频的最后一块要白白多解 855 秒。
3. **新增第四个工作槽位 `prefilter`**，且标记为可选（`OPTIONAL_WORK_TYPES`）。原计划说「空=用
   text_analysis 的模型」，但初筛要的是**便宜的小模型**，指到云端大模型上等于为了省钱反而多花钱。
   不配这个槽位不影响 `model_access_setup_state` 判定为 ready，也不会被自动推荐填上。

### 实际落地

| 能力 | 模块 | 落库 / 接口 |
|---|---|---|
| 分块 + 偏移 + 汇总 | `app/modules/video_chunking.py`、`app/modules/understand_rollup.py` | `video_understanding.chunk_count` / `chunk_plan` |
| 视听信号 | `app/modules/video_signals.py` | `video_understanding.signals` / `moments` |
| 品类路由 | `app/core/evidence_class.py` | `video_understanding.evidence_class`，进理解与拆解提示词 |
| 两级漏斗 | `app/modules/prefilter.py`（async 版） | `process_*` KV，统计写 `routing.prefilter` |
| 爆点判据 | `app/core/hook_criteria.py` | `breakdown_hook_criteria` KV，命中写 `viral_breakdown.sections.hook_matches` |
| 迁移 | `alembic/versions/0034_analysis_capabilities.py` | head = 0034 |

### 压测与验收数字

- CFG-28 修复：18 分 15 秒 / 93.86MB → **14.41MB**（短边 720、视频 77kbps、音频 25kbps），首次达标。
- 分块编码：单块 211.2s → 87.4s；末块（从 855s 起）63.8s。
- 信号采集（9 分 06 秒真实竖屏）：125 秒，切点 41、响度峰 12、镜头密集区 8、运动峰 12，无错误。
- 三套权重在同一素材上排序不同：`words` 首选响度区间（0.60），`visual` 首选切镜区间（2.20）。

### 未验证到的部分（明确记录）

- **没有真实模型调用**：开发库 `ai_provider` / `ai_model` / `model_assignment` 三张表都是空的，
  所以分块理解的**端到端真实调用**（含汇总那一次 `text_analysis`）没有被验证到。已验证的是：
  真实 ffmpeg 采集、真实压缩与切块、被 mock 掉的调用编排（偏移、去重、用量累加、汇总降级）。
- **素材详情页的信号数据是手工写入的真实 ffmpeg 输出**，不是从一次完整理解跑出来的。
  原因同上：没有可用模型，理解无法真正跑完。`signals82.json` 是 `collect_signals` 的真实产物，
  `moments` 由真实 `fuse_moments` 算出后写入，仅「理解本身」这一段缺失。

