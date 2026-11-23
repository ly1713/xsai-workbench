# GitHub 账号迁移 + 官网宣传片（2026-11-02）

## 背景

`lianying1716` 账号被风控，产品仓库与工作台全部迁到新账号 `ly1713`。
官网 `cai.xsai5.xyz` 首屏同时缺少此前渲染的宣传片 v9。

## 做了什么

1. **新建 `ly1713/platform-api`（公开）**，推送 `main`（含 `assets` 媒体分支）。
   - 未推送任何 tag：tag 会触发 `.github/workflows/release.yml` 构建镜像并建 Release，属于发布动作。
   - 旧 tag 曾在误推后全部删除，远程现有 tag 数为 0。
2. **代码与站点里的旧账号全量替换**（历史验收证据/plan 文档保留原文）：
   - `platform-api`：`.env.example`、`docker-compose.yml`、`app/config.py`、`app/core/version_upgrade.py`、
     `scripts/verify_release_provenance.py`、README、合规声明 stub
   - `site/index.html`、`site/mobile.html`、根 `README.md`、`.gitignore` 注释
3. **官网首屏换成宣传片播放器**：
   - v9 原片 1920×1080 / 59.9s / 73MB 转码为 1080p（20MB，crf 26）与 720p（8.5MB），另出封面帧。
   - hero 右侧原静态界面示意图替换为播放器；封面点击才挂载视频源（首屏不下载 20MB）。
   - 桌面取 1080p、≤900px 取 720p；封面是 `<a href>`，禁用 JS 时可直接打开视频。
   - H5 页在 hero 下方新增同一支宣传片。
4. **部署脚本加固**：`site/deploy-hk.sh` 默认主机改为 `nexai-hk`，新增宣传片产物校验
   （文件存在 + mp4 `ftyp` 头 + JPEG 头）与线上 smoke（封面、720p 返回 200）。

## 顺手修掉的线上问题

`cai.xsai5.xyz/` 根路径此前**没有** `Cache-Control: no-cache`（只有 `/index.html` 有）。
nginx `try_files` 的内部跳转不会重新命中 `location = /index.html`，所以发版后浏览器会继续用旧首页。
已在服务器 `location = /` 里补上该响应头，配置备份在 `/root/cai.xsai5.xyz.conf.bak-*`。

## 验收证据

本机 Chromium（Chrome for Testing 156）经 CDP 用真实鼠标事件驱动：

| 检查 | 结果 |
|---|---|
| 桌面 1440×900 点击封面 | `src=…/stargather-promo-v9-1080p.mp4`，`paused=false`，`currentTime≈2.8s`，`videoWidth=1920`，`coverHidden=true` |
| H5 390×844 点击封面 | `src=…/stargather-promo-v9-720p.mp4`，`paused=false`，`videoWidth=1280`，无横向溢出 |
| 控制台 / 页面错误 | 两台视口均无 console error、无 pageerror、无 5xx |
| 首屏未点击时 | 只请求封面帧，不请求 mp4 |
| 禁用 JS | 封面与封面帧正常渲染（封面为 `<a>`，可直达视频） |
| 线上 GitHub 链接 | 页面内仅 `github.com/ly1713/platform-api` |

截图：`hero-desktop-playing-1440.png`、`hero-mobile-playing-390.png`；响应头：`headers-root.txt`。

## 未完成 / 需用户决定

- `platform-api` 两个本地提交未推（`alembic/0032` 的 SQLite batch 迁移、`app/api/system.py` 的可选能力行），
  与本轮无关，保留原样。
- 仓库**未打 tag、未建 Release、未构建镜像**，`ghcr.io/ly1713/*` 目前不存在。
  发版（tag → CI → GHCR → Release）仍需用户指定版本号并授权，随后按规则在 NAS 上更新与验证。
