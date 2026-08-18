# 数据期刊出版排版工具

将终版 DOCX 稿件转换为《中国科学数据》出版终稿，支持有专题、无专题、单篇和批量排版。

## 本机运行

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python data-journal-tool/app.py
```

访问 <http://127.0.0.1:8765>。

## Linux 服务器部署（无 Docker）

```bash
git clone <你的私有仓库地址> /opt/data-journal-typesetter
cd /opt/data-journal-typesetter
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
chmod +x deploy/start-server.sh
deploy/start-server.sh
```

生产环境建议使用 `deploy/data-journal.service.example` 注册 systemd 服务，并将
`deploy/nginx.conf.example` 调整为实际域名后放入 Nginx 配置。HTTPS 可使用
Certbot 配置。若只供少量内部人员使用，建议在 Nginx 启用 Basic Auth。

## 环境变量

| 变量 | 默认值 | 用途 |
| --- | --- | --- |
| `DATA_JOURNAL_BIND` | `127.0.0.1:8765` | Gunicorn 监听地址 |
| `DATA_JOURNAL_WORKERS` | `1` | 工作进程数；单人使用保持 1 |
| `DATA_JOURNAL_TIMEOUT` | `300` | 单次排版超时秒数 |
| `DATA_JOURNAL_JOBS_DIR` | `data-journal-tool/jobs` | 上传稿件和生成文件目录 |
| `DATA_JOURNAL_MAX_UPLOAD_MB` | `80` | 单次请求最大上传量 |
| `DATA_JOURNAL_JOB_RETENTION_HOURS` | 本机 `0`；部署脚本 `24` | 任务文件保留小时数；`0` 表示不自动清理 |
| `DATA_JOURNAL_HOST` | `127.0.0.1` | 本地开发服务器地址 |
| `DATA_JOURNAL_PORT` | `8765` | 本地开发服务器端口 |

## 隐私与仓库边界

请使用私有 GitHub 仓库。根目录 `.gitignore` 已排除 `jobs/`、`analysis/` 和
`outputs/`，真实稿件、作者信息、质检文件与生成终稿不会进入 Git。提交前仍应执行
`git status --short` 人工确认。

模板文件 `data-journal-typesetter/assets/*.docx` 是程序运行所需资源，应随代码提交。
