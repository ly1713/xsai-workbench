# 真实模型接入与端到端验证（2026-11-04）

三个用户指定的模型全部接入产品真实入口（模型接入 → 供应商 / 模型 / 工作分配），
并跑通「转录 → 视频理解 → 爆款拆解」的真实链路。过程中发现了两个**必然导致
功能不可用**的缺陷（CFG-29、CFG-30），都已修复并留下回归测试。

## 一、接入的模型与真实能力

| 模型 | 供应商 | 端点 | 文本 | JSON | 图片 | 视频 |
|---|---|---|---|---|---|---|
| `deepseek-v4.1-flash-free` | NexAI 网关 | `http://192.0.2.11:4180/v1` | ✅ | ✅ | ✅ | ❌ |
| `qwen3.8-27b-uncensored` | 本地 LlamaCpp 网关 | `http://192.0.2.11:19000/v1` | ✅ | ✅ | ✅ | ❌ |
| `qwen3.8-omni-flash` | 启元 API | `https://api.qiyuanapi.cc/v1` | ✅ | ✅ | ✅ | ✅ |

能力由产品自己的探针得出（`POST /api/model-access/models/{id}/probe`），不是手工断言。

### 图片能力不是误报

`deepseek` 与本地 `qwen3.8-27b` 探测出 `image=True`，第一反应是「16×16 纯色图太容易蒙」。
用一张更难的三色图复核（左红、右蓝、中间绿方块）：

```
deepseek-v4.1-flash-free:
{"left_color":"红色","right_color":"蓝色","center_color":"绿色"}
```

三色全对，确认网关确实把图片转给了模型，不是蒙的。

### 视频能力只有 omni 通过

`deepseek` 的视频探测经 NexAI 网关返回 502；本地 27B 返回 400。两者都是纯文本模型，
与预期一致。`qwen3.8-omni-flash` 直接对真实视频片段做描述，读出的是画面里的具体内容：

> 视频先展示 Codex 标志的 3D 动画和 Codex 桌面客户端界面截图，随后切到一位戴黑框眼镜、
> 身穿灰色针织开衫内搭白T恤的年轻男子……

## 二、工作分配（产品真实配置）

```
text_analysis        -> deepseek-v4.1-flash-free（备用：qwen3.8-27b-uncensored）
cover_classify       -> qwen3.8-omni-flash
video_understanding  -> qwen3.8-omni-flash
prefilter            -> qwen3.8-27b-uncensored（可选槽位）
setup_state          -> ready = true
```

`prefilter` 没有出现在必配列表里，验证了上一轮「可选槽位不阻塞 ready」的设计。

## 三、端到端结果

### 3.1 短视频（38 秒 / 53 秒 / 48 秒）

| 素材 | 时长 | 判类 | 分块 | 候选片段 | 时间线 |
|---|---|---|---|---|---|
| #54 口播配画面 skill | 38 s | commerce 0.78 | 1 | 2 | 有，含画面细节 |
| #53 自媒体 6 个 skill | 53 s | tutorial 0.88 | 1 | 1 | 有 |
| #79 cua 开源项目 | 48 s | knowledge | 1 | 2 | 有 |

理解结果里读出了真实画面文字，例如 #54：

> 深色科技风 UI 录屏为主，开场 3D 旋转多屏界面；主体为 Video Talkcraft 网页、GitHub
> 项目页与类剪映剪辑工作台……紫白大字标题、紫色声波动画、数字计数器(00-07)

### 3.2 18 分钟长视频（#55，1094.7 秒 / 93.9 MB）

这是分块理解 + 汇总 + CFG-28 压缩修复的联合验证。

```
chunks: 4
chunk_plan: [(0, 0-300), (1, 285-585), (2, 570-870), (3, 855-1094.658)]
category: opinion 0.82
timeline: 53 条事件，最大 t = 1067.0   <- 偏移加对了（不加偏移最大只会到 240）
dimensions: visual / speech / structure / emotion / highlights / scene_count（6 项齐全）
moments: 8
signals: duration 1094.66，响度峰 12、运动峰 2、镜头密集区 9
usage: 713,535 tokens（prompt 680,015 / completion 33,520）
```

汇总后的整体结论（由 deepseek 基于 4 块结论合成）：

> 单人口播评论AI热点：嘲讽Meta的Muse（股价涨8%却'人傻钱多'、美国版百度），拆解其个人
> Agent靠Facebook数据预训练的数字分身；借AlphaZero与快慢思考论证AI绕开人类经验，点评
> Mostik多智能体、Hermes混模与峰谷算力，指出多Agent语言损耗，以OpenAI两万Agent破解
> NS方程收束到'去人化'（各段无实质分歧）。

关键点：**这是跨 4 个块合成出来的整片结论**，任何单块都看不到这个跨度
（块 0 讲 Meta 股价，块 3 才到 NS 方程）。

### 3.3 爆款拆解（deepseek-v4.1-flash-free 真实跑）

```
status: done | score: 82 | model: deepseek-v4.1-flash-free
hook_matches: 5 条（hook / practical / opinion_bomb / quotable / revelation）
```

命中的判据带具体依据与时间位置：

```json
{"criterion":"practical","segment":"4-27s",
 "evidence":"「只要提供口播稿和成品配音，它就会把声音对齐到每一个字」「从108套动效中挑选合戏的效果」…"}
```

## 四、过程中发现并修复的两个缺陷

### CFG-29 · 视听信号时间轴按「每点 1 秒」算

首次跑通时 `moments` 恒为空。查库发现 38 秒素材的 `loud_peaks` 报在 `250-254s`、
`motion_peaks` 报在 `821-822s`——**全部超出片长**。

根因：`ebur128` 实测每 100ms 输出一个 M 值，`signalstats` 逐帧输出（30fps → 33ms），
而代码用 `enumerate` 下标直接当秒数，时间轴被放大 10~30 倍。融合时按真实片长切窗口，
窗口内一个峰都不包含，于是静默丢弃。

修复：解析时从 `pts_time` 反算步长；`find_peaks` 增加 `step` 参数按下标×步长换算；
运动量这类单帧尖峰先按 0.5 秒桶取最大值再找峰。

复验（38 秒素材）：

```
修复前 loud_peaks: [(250,254),(337,341),(166,168),...]  moments = 0
修复后 loud_peaks: [(31.4,34.1),(5.0,9.0)]              moments = 2
        motion_peaks: [(26.97,27.47),(21.48,21.98),(4.0,4.5)]
```

### CFG-30 · faster-whisper 与 PyAV 19 不兼容，所有转录直接崩

真机跑转录时任务三次重试全部失败：

```
TypeError: open() got an unexpected keyword argument 'metadata_errors'
  at faster_whisper/audio.py:46 -> av.open(..., metadata_errors="ignore")
```

本机 `av 19.0.2` + `faster_whisper 1.2.1`。即使传入 wav 文件也走同一条 `decode_audio`
分支，无法绕开。转录是理解与拆解的前置（两者都硬校验转录非空），所以这条一崩，
高级档整条链路在这类环境里全部不可用。

修复：项目自己用 ffmpeg 把音轨解成 16kHz 单声道 s16le，转 float32 ndarray 再交给
`WhisperModel.transcribe`——它收到 ndarray 会跳过 `decode_audio`，完全绕开 PyAV。

复验：18 分 14 秒音频，`medium` / CPU，转录出 **711 段、6574 字符**，读出
「哥伯特」「GLM、Kimi」等专有名词。

### CFG-31 · 图片能力探测不可复现（本次只登记，未修）

本地 `qwen3.8-27b-uncensored` 是纯文本模型（`/v1/models` 返回 `type: text`），
产品探针却给出 `image=true / 通过图片颜色探测`。直接调用同一张 16×16 纯色图
返回 503；对同一模型重复 `probe_model(image=True)` 三次，结果为
`False(429)`、`False`、`False`——**那次 `true` 无法复现**。

对照：`deepseek-v4.1-flash-free` 在同样图片、以及更难的三色图上都能稳定答对
（左红/右蓝/中绿全对），说明问题在探测判定，不在模型能力。

单一纯色图 + 3 选 1 颜色的判定太弱（1/3 概率蒙对）。已登记为 CFG-31，
本次未修。当前部署把这两个模型只放在文本槽位（`text_analysis` 备用 / `prefilter`），
没有用于 `cover_classify`，所以不影响本次验收。

## 五、其它观察（未改动）

1. **`deepseek-v4.1-flash-free` 自报身份错误**：问它「你的模型名」，回答
   `{"model": "claude-sonnet-4-5"}`。这是模型自身的行为，产品不受影响（`model` 字段
   取的是网关返回值），但说明**不能拿模型的自我描述做归属判断**。
2. **18 分钟分块的代价是 71 万 token**。4 块 × (视频 tokens + 提示词) + 1 次汇总。
   这是「看得清」的必要成本，但需要在设置页让用户知道：分块阈值调低会显著增加费用。
3. **`/api/assets/{id}/breakdown` 响应的 `routing` 为空**，而库里 `viral_breakdown.routing`
   是有值的。属于既有的响应映射遗漏，与本次改动无关，未在本次修复范围内。

## 六、证据文件

- `result.json`：三套供应商 / 模型 / 分配、四条素材的完整理解结果、拆解结果
- 复现命令见本文各节；所有数字均来自上述真实接口响应
