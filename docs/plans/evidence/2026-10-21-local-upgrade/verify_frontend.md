# 源码升级前端重建验证记录

日期：2026-10-21

## 目的

证明 `MODE=local ./scripts/upgrade.sh` 不只替换 Python 后端，也会在重启前重建
`app/static`，并且构建失败时不会先删除可用页面。

## 已执行的自动化验证

```bash
bash -n platform-api/scripts/upgrade.sh platform-api/scripts/install-local.sh
cd platform-api && uv run pytest tests/test_deployment_contract.py -q
cd platform-api && npm --prefix web run check
cd platform-api && npm --prefix web run build
```

结果：脚本语法通过；`tests/test_deployment_contract.py` 17 passed；前端生成类型、
TypeScript 编译和 Vite 构建均通过。

合同断言覆盖：

- `npx vite build` 在 `systemctl restart` / `launchctl kickstart` 之前执行；
- 构建产物先写入临时目录，`index.html` 存在后才原子替换 `app/static`；
- 成功退出时 EXIT trap 不会删除刚换入的新包；
- 安装器与升级器使用同一暂存替换策略。

## 说明

本轮未重新执行需要真实旧 tag 的完整 worktree 演练；OPS-13 的 v1.0.8→v1.0.9
数据/迁移证据仍有效，前端重建由 OPS-15 的专项合同测试约束。正式发版后的镜像与
NAS 证据仍归 OPS-14/OBS-05 条目管理。
