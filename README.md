# Journal Typesetting

面向《中国科学数据》稿件的自动化 Word 排版工具。系统接收终版 DOCX 稿件和出版元数据，按照固定模板生成出版终稿，并执行内容完整性与版式规则检查。

## 功能特性

- 支持有专题和无专题两套出版模板。
- 自动识别中英文题名、摘要、关键词、数据集基本信息、正文、作者贡献和参考文献。
- 填写并校验专题、文献分类、论文 DOI/CSTR、数据集 DOI、收稿日期、录用日期和网络出版日期。
- 根据出版年份自动计算卷号与期号；2026 年对应第 11 卷，每年 4 期。
- 自动生成论文引用格式和数据集引用格式。
- 自动设置首页边栏、标题层级、蓝条、字体颜色及中英文 Profile 样式。
- 基本信息表支持首页窄版心与次页全宽续表。
- 支持单篇排版和基于 Excel 元数据模板的批量排版。
- 输出 DOCX 出版终稿、JSON 质检报告或批量 ZIP。
- 对内容覆盖率、标题样式、重复编号、占位符和版块顺序执行自动门禁。

## 技术栈

- Python 3.10+
- Flask
- Gunicorn
- python-docx
- lxml
- openpyxl

系统通过确定性的 Office Open XML 流水线处理 DOCX，不依赖 Microsoft Word。

## 项目结构

```text
Journal-Typesetting/
├── data-journal-tool/          # Web 界面与任务管理
├── data-journal-typesetter/    # DOCX 排版核心、模板及规则
│   ├── assets/                 # 有专题与无专题出版模板
│   ├── references/             # 元数据及内容映射规范
│   └── scripts/                # 检测、分段、注入、校验脚本
├── deploy/                     # Gunicorn、systemd 与 Nginx 配置
├── requirements.txt            # Python 依赖
└── README.md
```

## 安装

```bash
git clone https://github.com/cchufuyunchris-max/Journal-Typesetting.git
cd Journal-Typesetting
python3 -m venv .venv
.venv/bin/pip install --upgrade pip
.venv/bin/pip install -r requirements.txt
```

## 启动

开发模式：

```bash
.venv/bin/python data-journal-tool/app.py
```

生产模式：

```bash
chmod +x deploy/start-server.sh
deploy/start-server.sh
```

默认监听 `127.0.0.1:8765`。生产环境应通过 Nginx 反向代理提供域名和 HTTPS。

## 生产部署

仓库提供以下示例文件：

- `deploy/start-server.sh`：Gunicorn 启动脚本。
- `deploy/data-journal.service.example`：systemd 服务单元。
- `deploy/nginx.conf.example`：Nginx 反向代理配置。

建议的部署步骤：

1. 将仓库克隆到 `/opt/data-journal-typesetter`。
2. 创建 Python 虚拟环境并安装依赖。
3. 根据服务器用户、目录和保留策略修改 systemd 示例。
4. 将 Nginx 示例中的域名替换为实际域名。
5. 配置 HTTPS；内部系统建议同时启用访问认证。
6. 启动服务并访问 `/healthz` 检查运行状态。

## 环境变量

| 变量 | 默认值 | 说明 |
| --- | --- | --- |
| `DATA_JOURNAL_BIND` | `127.0.0.1:8765` | Gunicorn 监听地址 |
| `DATA_JOURNAL_WORKERS` | `1` | Gunicorn 工作进程数 |
| `DATA_JOURNAL_TIMEOUT` | `300` | 单次请求超时时间，单位为秒 |
| `DATA_JOURNAL_JOBS_DIR` | `data-journal-tool/jobs` | 上传稿件与生成结果目录 |
| `DATA_JOURNAL_MAX_UPLOAD_MB` | `80` | 单次请求最大上传量，单位为 MB |
| `DATA_JOURNAL_JOB_RETENTION_HOURS` | 启动脚本为 `24` | 任务保留时间；设为 `0` 时不自动清理 |
| `DATA_JOURNAL_HOST` | `127.0.0.1` | Flask 开发服务监听地址 |
| `DATA_JOURNAL_PORT` | `8765` | Flask 开发服务监听端口 |

## 使用流程

1. 上传终版 DOCX 稿件。
2. 检查系统识别出的题名、作者、邮箱和 DOI。
3. 填写出版元数据并选择是否属于专题。
4. 生成出版终稿。
5. 查看自动质检结果并下载 DOCX。

批量排版时，先下载 Excel 元数据模板，按照稿件文件名逐行填写，再同时上传 Excel 和对应 DOCX 文件。

## 数据与安全

- 稿件和生成结果仅写入 `DATA_JOURNAL_JOBS_DIR`，不会由程序发送至第三方服务。
- `jobs/`、`analysis/` 和 `outputs/` 已加入 Git 忽略规则，避免真实稿件和生成文件进入版本库。
- 生产环境应启用 HTTPS，并根据使用范围配置访问认证、防火墙和备份策略。
- 建议配置合理的任务保留时间，避免长期保存未出版稿件及作者信息。
- 出版模板位于 `data-journal-typesetter/assets/`，属于程序运行资源，应随代码部署。

## 健康检查

```http
GET /healthz
```

正常响应：

```json
{"ok": true}
```

## 适用范围

当前规则针对《中国科学数据》既定 DOCX 出版模板设计。模板结构或期刊规范发生变化时，应同步更新模板、内容映射规则和版式门禁。
