# 「股神计划」新机器安装指南

## 1. 解压
- Mac / Linux：`cd ~ && tar -xzf stock-god-plan-*.tar.gz`
- Windows：用 7-Zip 解压到 `%USERPROFILE%`（或 WSL 用 tar）

## 2. 装 Python 依赖
```bash
cd ~/stock-research
python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

## 3. 同步 skills 到 OpenClaw（解决 symlink 安全限制）
```bash
bash ~/stock-research/scripts/sync_skills.sh
```
- 这会把 `~/.agents/skills/stock-*` 复制到 `~/.openclaw/skills/stock-*`
- 之后 OpenClaw 启动时会自动加载这些 skill

## 4. （可选）装 claw-summarize-pro（用于知识库摘要）
```bash
openclaw skills install claw-summarize-pro
```

## 5. 在 OpenClaw 里检查是否生效
- 启动 OpenClaw 客户端
- 在飞书里对机器人说："股神计划"
- 应该能识别到 7 个子 skill

## 6. 配置自选股 / 飞书推送
- 编辑 `~/stock-research/watchlist.yaml`
- 编辑 `~/stock-research/config.yaml`（如果用了 webhook 推送，需要填 webhook url）

## 7. 配置自动化（可选）
- Mac/Linux：参考 `scripts/scheduler/crontab.example`，`crontab -e` 加进去
- Windows：管理员 PowerShell 跑 `scripts/scheduler/install_windows_tasks.ps1`

## 8. 验证
```bash
cd ~/stock-research
.venv/bin/python scripts/build_brief.py post_market
cat reports/$(date +%Y-%m-%d)/brief-context-post_market.md
```
能看到自选股的真实价格、公告就 OK。
