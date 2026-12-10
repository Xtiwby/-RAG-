# 知源 RAG 知识库管理系统

知源 RAG 是一个面向课程实践和内部知识管理场景的多模态知识库系统。系统以 Vue 3 和 FastAPI 为应用框架，使用 PostgreSQL、pgvector、MinIO 和独立 worker 构成服务端工程骨架，通过本地 BGE 模型完成语义向量与重排，并调用 Kimi 完成受证据约束的问答、事实核验和报告生成。

当前版本：`v1.4.0`

> 本仓库不包含模型权重、运行数据库、对象存储数据、虚拟环境、前端依赖或 API 密钥。

## 核心能力

### 知识库与多模态接入

- 创建、编辑和归档知识库，支持按用户授予读取或维护权限。可维护成员可编辑本库信息、上传及移除库内文档；只读成员无上述修改权限。
- 接入 PDF、DOCX、DOC、TXT、Markdown、HTML、CSV、JSON、Excel、XLS、PPT、PPTX、图片、语音和视频。
- 旧版 DOC/XLS 先经 LibreOffice 转为现代格式再解析；转换失败给出可读原因。
- HTML 按结构解析：脚本与样式被丢弃，标题成为章节，表格按行拼接，图片保留说明文字，编码自动回退。
- 图片支持 PNG、JPEG、WebP、BMP、TIFF、GIF，视觉模型 OCR 与本地 RapidOCR 可切换。
- 语音支持 MP3、M4A、WAV、OGG、FLAC、AAC；视频支持 MP4、MOV、MKV、WEBM、AVI，先用 ffmpeg 抽音轨再转写，按时间段生成章节。
- 网页、API、对象存储、企业网盘和数据库快照可由部署方配置后导入，导入与上传共用处理链路。
- 文档按照“上传、解析、切分、索引”四个阶段处理，保存阶段进度、事件和失败原因。
- 保存原文件、结构化文本、页码或章节、片段、SHA-256 和文档版本。
- 引用可定位至相应文档版本、原文片段和上下文。

### 混合检索与 RAG

- 本地 `BAAI/bge-m3` 生成 1024 维语义向量。
- PostgreSQL `pgvector HNSW` 执行向量候选召回。
- PostgreSQL `GIN` 全文索引及 BM25 信号执行关键词召回。
- 使用 RRF 融合向量和关键词结果；CPU 部署默认采用轻量词项重排，也可按评测结果启用 `BAAI/bge-reranker-v2-m3`。
- 支持中英文查询改写、跨语言召回、知识库权限过滤和报告分章检索。
- 保存查询参数、候选排名、各阶段分数、模型版本和检索快照。

### 知识问答

- 用户可选择一个或多个已授权知识库进行自然语言提问。
- Kimi 仅接收通过权限和阈值检查的检索证据。
- 默认使用“引用先行”低延迟核验：模型在同一次调用中返回事实、引用和逐字引文，本地执行引文定位、OCR轻微容错及数字绑定；涉及本项目实际实现或运行数据的问题额外执行独立核验，完整严格模式可对全部回答启用。
- 回答最多保留4条核心事实；单次生成超过8秒时才启动一个可取消的备援请求，用受控调用开销降低模型长尾。
- 证据不足时明确拒答或提示补充资料，不发布未通过校验的候选句段。
- 通过 SSE 流式展示 `meta`、`token`、`citation`、`done` 和 `error` 事件。
- 支持多个独立会话及“继承历史新建”：一个会话生成时可切换或开启其他会话，离开问答页面不会主动中断；新会话保留原会话的可见历史，后续问答互不影响。模型只携带最近 3 轮且单条最多 1200 字，不额外调用模型总结历史。
- 支持会话重命名、继续、删除、反馈及 Word 导出。导出按轮保留提问、回答和引用索引，内嵌原版页面图片，并在可定位的原页文字上高亮。引用编号和图片均为静态内容。

### 问答对知识库

- 管理标准问题、相似问法、标准答案、关键词、分类、适用知识库和来源证据。
- 草稿经人工确认后发布；已发布版本不可原地修改，变更时创建新版本，历史回答仍可追溯。
- 支持关键词、向量和混合检索；混合模式使用排名融合与问题匹配重排，并记录分项分数。
- 高置信命中直接返回标准答案和原文引用，不调用 Kimi；中等置信度转入文档 RAG，低置信度按现有证据门禁拒答或提示补充资料。
- 服务端按知识库权限再次过滤，发布前强制关联至少一个原文片段；反馈与命中版本、检索模式、置信度和耗时绑定。

### 模板库与报告生成

- 支持“严格事实证据”和“基于证据综合生成”两种模式。前者逐句核验，后者将RAG资料交给Kimi归纳撰写，保留引用并交由人工审阅。详见[报告生成模式说明](docs/04_技术说明/report-generation-modes.md)。

- 上传 DOCX 模板并解析标题层级、固定文本、占位符和表格结构。
- 支持人工校正字段映射，保存不可变模板版本。
- 模板具备草稿、发布、停用、回收站和恢复状态。
- 报告按章节独立检索、生成和事实核验，每节保留引用及修订历史。
- 支持编辑保存、单节重新生成、候选对比、人工审阅和正式发布。
- 证据风险不会伪装成模型通过；报告所有者完成审阅后可作最终决策。
- 正式版本保存不可变发布快照，可导出 DOCX、PDF 和 Markdown。

### 系统管理与运行监控

- 用户、角色、权限点和知识库授权管理。
- 模型、Embedding、切分、TopK、阈值和任务参数配置。
- 登录、授权、文档、索引、问答、报告及配置变更审计。
- 登录连续失败达到阈值后临时锁定；默认 5 次失败锁定 15 分钟，成功登录或管理员重置密码后清零。
- 任务队列、阶段事件、失败原因、取消和重试入口。
- PostgreSQL、MinIO、本地模型、外部模型调用和 worker 心跳状态展示。

## 系统架构

```mermaid
flowchart LR
    U[浏览器] --> V[Vue 3 前端]
    V -->|REST / SSE| A[FastAPI API]
    A --> P[(PostgreSQL 16)]
    A --> M[(MinIO 私有桶)]
    A -->|提交任务| J[(持久任务队列)]
    W[独立 worker] -->|领取任务| J
    W --> P
    W --> M
    W --> B[本地 BGE-M3 / Reranker]
    W --> K[Kimi HTTPS API]
    P --> X[GIN 全文索引 / pgvector HNSW]
```

### 数据分工

| 组件 | 职责 |
| --- | --- |
| PostgreSQL 16 | 用户、权限、知识库、文档元数据、片段、会话、报告、任务和审计数据 |
| pgvector | BGE-M3 语义向量和 HNSW 近邻检索 |
| PostgreSQL GIN | 关键词全文检索候选 |
| MinIO | 文档原件和 DOCX 模板原件 |
| 独立 worker | 文档处理、索引、问答辅助任务和报告任务 |
| 本地 BGE | Embedding 与 Cross-Encoder 重排 |
| Kimi | 受证据约束的正文生成、查询改写和事实核验 |

当前课程部署使用单 API 和单 worker。扩展为多个 worker 前，需要补充任务租约、抢占恢复和并发压测。

## 技术栈

| 层次 | 技术 |
| --- | --- |
| 前端 | Vue 3、Vue Router、Ant Design Vue、Vite |
| API | FastAPI、Pydantic、SSE、HTTPX |
| 数据库 | PostgreSQL 16、psycopg、pgvector |
| 对象存储 | MinIO、Boto3、S3 API |
| 检索模型 | BGE-M3、BGE-reranker-v2-m3、PyTorch、Transformers |
| 生成模型 | Kimi OpenAI-compatible API |
| 测试 | Pytest、前端生产构建、接口集成测试 |

## 页面预览

| 工作台 | 知识问答 |
| --- | --- |
| ![工作台](docs/06_测试资源/测试屏幕截图/screenshots-ui-v010/01-dashboard.jpg) | ![知识问答](docs/06_测试资源/测试屏幕截图/screenshots-ui-v010/04-chat-rag.jpg) |

| 报告编辑 | 运行状态 |
| --- | --- |
| ![报告编辑](docs/06_测试资源/测试屏幕截图/screenshots-ui-v010/06-report-editor.jpg) | ![运行状态](docs/06_测试资源/测试屏幕截图/screenshots-ui-v010/11-operations.jpg) |

## 目录结构

```text
.
├─ backend/
│  ├─ app/
│  │  ├─ main.py                 FastAPI 接口、鉴权与授权
│  │  ├─ store.py                数据模型、迁移和事务入口
│  │  ├─ db_postgres.py          SQLite 风格接口的 PostgreSQL 适配
│  │  ├─ object_storage.py       本地目录和 S3/MinIO 存储抽象
│  │  ├─ search_index.py         GIN 与 pgvector 索引读写
│  │  ├─ rag.py                  文档处理和混合检索
│  │  ├─ html_text.py            结构化 HTML 抽取
│  │  ├─ media.py                音视频探测、抽音轨与语音转写
│  │  ├─ asr.py                  本地/云端语音识别提供方抽象
│  │  ├─ ocr.py                  图片规范化与 OCR 提供方
│  │  ├─ data_sources.py         数据源配置、快照下载与导入
│  │  ├─ local_models.py         本地 BGE 推理
│  │  ├─ grounding.py            问答逐句证据校验
│  │  ├─ template_docx.py        DOCX 模板结构解析
│  │  ├─ report_workflow.py      报告编辑、审阅、发布与导出
│  │  ├─ jobs.py                 持久任务队列
│  │  └─ worker.py               独立工作进程入口
│  ├─ tests/                     隔离测试
│  ├─ migrate_postgres.py        SQLite 至 PostgreSQL 迁移
│  ├─ migrate_originals.py       本地原件至 MinIO 迁移
│  ├─ rebuild_search_index.py    历史片段索引回填
│  └─ verify_postgres_migration.py
├─ frontend/                     Vue 3 管理端
├─ docs/                         项目文档、测试材料和功能验收样例
│  ├─ 05_测试与验收/test-results/  历史测试结果与评测记录
│  ├─ 06_测试资源/                界面截图、测试数据和自动化测试样本
│  └─ 09_示例资料/                功能验收样例
├─ compose.yaml                  PostgreSQL 与 MinIO 本地开发环境
├─ start-backend.cmd
├─ start-worker.cmd
└─ start-frontend.cmd
```

## 快速开始

以下步骤面向 Windows 本地开发和课程展示环境。

### 1. 环境要求

- Python 3.12
- Node.js LTS
- pnpm
- Docker Desktop 或兼容的 Docker Compose 环境
- 可访问 Kimi API 的网络
- 可选：NVIDIA GPU。没有 GPU 时本地 BGE 可使用 CPU，但索引和重排速度较慢。

### 2. 安装后端依赖

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-server.txt
```

如需启用本地 BGE-M3 和模型重排，再安装模型依赖：

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-models.txt
.\.venv\Scripts\python.exe prepare_models.py
```

模型脚本下载固定版本并校验权重，不会把知识库内容上传至模型仓库。

PostgreSQL 已有文档需要启用索引加速时，先预检，再执行切换和回填：

```powershell
.\.venv\Scripts\python.exe activate_retrieval_acceleration.py
.\.venv\Scripts\python.exe activate_retrieval_acceleration.py --apply
.\.venv\Scripts\python.exe benchmark_retrieval.py --repeats 2
```

扫描 PDF、图片的本地 OCR 和便携 ffmpeg 可选安装：

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-ocr.txt
```

需要离线语音、视频转写时，安装并准备 Whisper 模型，再在「系统配置」选择本地转写：

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-asr.txt
.\.venv\Scripts\python.exe prepare_asr.py
```

模型下载固定版本并校验哈希，转写时不会自动联网下载。可通过 `RAG_ASR_PROVIDER=local` 设置初始默认值；已经保存的系统配置优先。

### 3. 启动 PostgreSQL 和 MinIO

在项目根目录执行：

```powershell
docker compose up -d postgres minio
docker compose ps
```

`compose.yaml` 中的账号和密码只用于本机开发。公网或生产部署必须更换密码并限制网络访问。

### 4. 配置后端

```powershell
cd backend
Copy-Item .env.example .env
```

编辑 `backend/.env`：

```dotenv
KIMI_API_KEY=请填写重新生成的有效密钥
KIMI_BASE_URL=https://api.moonshot.cn/v1
KIMI_MODEL=kimi-k3.1-pro-highspeed
KIMI_REASONING_EFFORT=low
RAG_CHAT_CONNECT_TIMEOUT_SECONDS=8
RAG_CHAT_NETWORK_MODE=direct
RAG_CHAT_PROXY_URL=
RAG_QA_VERIFICATION_MODE=citation-first
RAG_QA_HEDGE_DELAY_SECONDS=0
RAG_LOGIN_FAILURE_LIMIT=5
RAG_LOGIN_LOCK_MINUTES=15

RAG_DATABASE_URL=postgresql://rag:rag-local-dev@127.0.0.1:5432/rag
RAG_WORKER_MODE=external

RAG_FILE_STORAGE=s3
RAG_S3_ENDPOINT=http://127.0.0.1:9000
RAG_S3_REGION=us-east-1
RAG_S3_BUCKET=rag-originals
RAG_S3_ACCESS_KEY=rag-local-dev
RAG_S3_SECRET_KEY=change-me-local

# 语音/视频转写：默认本地 faster-whisper，不消耗云端API额度
RAG_ASR_PROVIDER=local
RAG_ASR_MODEL=small
RAG_ASR_DEVICE=auto
RAG_ASR_COMPUTE_TYPE=auto
RAG_ASR_BEAM_SIZE=5
# 切换为 api 时再填写 OpenAI 兼容服务地址和密钥
RAG_ASR_BASE_URL=
RAG_ASR_API_KEY=

# 可选：数据源配置文件、OCR 引擎、ffmpeg 路径
RAG_DATA_SOURCES_FILE=
RAG_OCR_PROVIDER=vision
RAG_FFMPEG_PATH=
```

不要提交 `backend/.env`。前端不会读取或返回模型密钥。

Kimi 默认使用 `RAG_CHAT_NETWORK_MODE=direct` 直连，不读取进程继承的
`HTTP_PROXY`、`HTTPS_PROXY`，可避免校园网下误走 VPN 节点。确需使用系统代理时改为
`system`；需指定代理时改为 `proxy` 并填写 `RAG_CHAT_PROXY_URL`。模型连接或超时错误会
作为模型服务错误返回，不再显示为“知识库证据不足”。

首次使用 MinIO 时创建私有桶：

```powershell
.\.venv\Scripts\python.exe init_object_store.py
```

全新 PostgreSQL 数据库会在后端启动时创建表、pgvector 扩展及索引。若需要从旧 SQLite 数据迁移，请严格按照[存储与工作进程升级指南](docs/04_技术说明/storage-upgrade.md)操作，不要跳过预检查和迁移验证。

### 5. 启动系统

回到项目根目录，分别打开三个 PowerShell 或 CMD 窗口：

```powershell
.\start-backend.cmd
```

```powershell
.\start-worker.cmd
```

```powershell
.\start-frontend.cmd
```

访问地址：

- 前端：http://127.0.0.1:5173
- API 文档：http://127.0.0.1:8000/docs
- 健康检查：http://127.0.0.1:8000/api/health
- MinIO 控制台：http://127.0.0.1:9001

如果没有启动 worker，上传、索引和报告任务会保持排队。

文档管理的 PPT/PPTX 原文预览由后端使用 LibreOffice 生成静态幻灯片。请在运行后端的机器上安装 [LibreOffice](https://www.libreoffice.org/download/)。如果安装在自定义位置，可在 `backend/.env` 中用 `RAG_SOFFICE_PATH` 指定 `soffice`（Windows 上为 `soffice.com`）的完整路径。页面上的「下载原文件」仍可获取 PowerPoint 原件。旧版 `.doc`、`.xls` 的解析也复用同一个 LibreOffice，缺少时会返回可读的 422 而不是解析错误。

视频转写需要 [ffmpeg](https://ffmpeg.org/download.html)，可使用可选安装包携带的版本，或设置 `RAG_FFMPEG_PATH`。本地语音转写需预先安装依赖和准备模型，运行时不会临时联网下载：

```powershell
cd backend
.\.venv\Scripts\python.exe -m pip install -r requirements-asr.txt
.\.venv\Scripts\python.exe prepare_asr_model.py --model small
```

`RAG_ASR_PROVIDER=local` 使用本地 faster-whisper；`api` 保留 OpenAI 兼容 `/audio/transcriptions` 服务；`disabled` 关闭转写。上传任务会保存提交时的提供方和模型配置，Kimi 问答密钥与ASR配置相互独立。

本地 OCR 模式默认逐页识别 PDF 中没有文本层的页面，保留已有文字和真实页码。纯空白页不会导致识别失败；默认最多处理 100 页，可在系统配置中调整。视觉模型模式需要手动开始 PDF 视觉解析。识别内容标记为 OCR 转录，仍需核对原件。

重复上传同一知识库中的相同文件会先提示，可取消、复用已有文档或另建新版本；原件和历史引用保留。接入 API 可通过 `duplicate_policy=ask|reuse|new_version` 指定行为，默认 `ask` 返回结构化 409 提示。

PostgreSQL 使用进程内连接池，事务结束后归还连接。S3 原件在返回任何字节前校验完整 SHA-256，再提供区间读取；校验缓存位于数据目录的 `verified-originals`，回收至 512 MiB，正在读取的文件会保留。历史原件缺少哈希时要求重新上传。

问答导出将 PDF 和幻灯片的原版页面渲染为图片，保留整页版式。引用文字有可靠坐标时会在原页标黄。没有可用原版页面的引用仅显示索引和缺页提示。

### 6. 初始账户

| 账号 | 初始密码 | 角色 |
| --- | --- | --- |
| `admin` | `admin123` | 系统管理员 |
| `member` | `admin123` | 项目成员 |
| `teacher` | `admin123` | 指导教师 |

首次登录后应立即修改密码。部署前可通过 `INITIAL_ADMIN_PASSWORD` 设置管理员初始密码。
登录锁定阈值和时长可通过 `RAG_LOGIN_FAILURE_LIMIT`、`RAG_LOGIN_LOCK_MINUTES` 调整。登录失败始终返回统一提示，不向客户端暴露账号是否存在或是否已锁定。

## SQLite 本地回退模式

代码仍保留 SQLite、本地文件目录和嵌入式任务循环，便于最小化开发验证。清空 `RAG_DATABASE_URL`、设置 `RAG_FILE_STORAGE=local` 和 `RAG_WORKER_MODE=embedded` 即可使用该模式。

该模式不是当前推荐的完整工程部署，不应与 PostgreSQL 模式同时接收业务写入。

## 旧数据迁移

从 SQLite 和本地原件目录升级时，必须先停止 API 与 worker，并完整备份 `backend/data`。迁移顺序为：

1. 初始化 MinIO 私有桶。
2. 预览并迁移文档、模板原件。
3. 执行对象一致性检查。
4. 预览并迁移 SQLite 数据至 PostgreSQL。
5. 重建 GIN 和 pgvector 检索索引。
6. 执行逐表、索引和向量完整性验证。
7. 切换 `.env` 后启动 API 与独立 worker。

完整命令见[存储与工作进程升级指南](docs/04_技术说明/storage-upgrade.md)。迁移脚本不会自动删除旧数据库和旧原件。

## 测试

后端测试使用隔离数据、模拟网络和模拟模型，不修改正式数据库：

```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest tests/test_quality_v010.py tests/test_retrieval_v08.py tests/test_api.py -q -p no:cacheprovider
.\.venv\Scripts\python.exe -m pytest tests/test_storage_upgrade.py tests/test_db_postgres_adapter.py -q -p no:cacheprovider
```

执行完整后端测试：

```powershell
.\.venv\Scripts\python.exe -m pytest tests -q -p no:cacheprovider
```

前端构建：

```powershell
cd frontend
pnpm install
pnpm build
```

真实模型、MinIO 和 PostgreSQL 联调可能产生模型费用或写入测试记录，应在隔离知识库或测试环境中执行。

扫描 PDF OCR、离线转写、真实 PostgreSQL/MinIO、本地 BGE 检索及当前生成模型的最新修复、实机结果和复现方法，见[遗留问题修复与实机验收](docs/05_测试与验收/test-results/测试报告与结果/remaining-2026-11-19.md)。该记录分别报告来源召回、生成答案复核与不同规模的性能，包含适用范围。

五数据集端到端知识问答评测见[`test-results/qa-five-datasets-2026-11-16`](docs/05_测试与验收/test-results/qa-five-datasets-2026-11-16)：功能人工通过率95.45%，完整响应P50为6.76秒，P95为16.64秒。P50达到8秒目标，P95仍高于15秒目标；报告保留了失败题、人工改判原因和模型调用开销，未将检索召回率冒充问答准确率。

## 安全说明

- 不要把 Kimi 密钥、对象存储密钥或生产数据库口令提交到 Git。
- 曾通过聊天、截图或日志公开的密钥应立即撤销并重新生成。
- 服务端对知识库选择、原文下载、引用查看、问答和报告操作执行二次授权检查。
- 审计日志不保存密码、密钥、完整提示词或模型响应正文。
- MinIO 桶保持私有，原文件访问必须经过服务端权限校验。
- 本地 compose 口令仅用于回环地址开发环境。

## 已知边界

- 模型核验可能误判，不能等同于绝对无幻觉保证，正式内容仍需人工审阅。
- 当前只支持单个独立 worker，多 worker 需要进一步完善任务租约和故障恢复。
- 扫描 PDF 支持逐页 OCR，本地模式可自动执行。独立图片默认手动开始视觉解析，可在「系统配置 → 多模态与语音转写」中开启上传后自动解析。解析结果入库后可用于检索和问答。
- 语音和视频支持离线 Whisper 或外部转写服务；识别质量取决于语种和录音条件，按时间段定位，不提供原版页面级高亮。
- 数据源只支持配置文件维护的单对象导入：对象存储不做前缀批量，网盘只支持 HTTP/WebDAV 直链，未接入 OAuth 授权流。
- PDF 可定位到页和结构化片段，当前不提供版面坐标级像素高亮。
- 复杂 DOCX 图形、动态目录、特殊域和完全一致的分页无法保证无损保留。

## 项目文档

完整分类与常用入口见[文档导航](docs/README.md)。

- [软件项目计划](docs/01_项目管理/基于RAG的知识库管理系统_软件项目计划_V1.0.docx)
- [软件需求规格说明书 V1.3](docs/02_需求与追踪/需求规格说明书/基于RAG的知识库管理系统_软件需求规格说明书_V1.3.docx)
- [软件需求规格说明书 V1.4（11 月 27 日基线补录）](docs/02_需求与追踪/需求规格说明书/基于RAG的知识库管理系统_软件需求规格说明书_V1.4.docx)
- [软件系统设计文档 V1.4](docs/03_系统设计/系统设计文档/基于RAG的知识库管理系统_软件系统设计文档_V1.4.docx)
- [软件详细设计文档 V1.4](docs/03_系统设计/详细设计文档/基于RAG的知识库管理系统_软件详细设计文档_V1.4.docx)
- [需求 功能 问答对确认矩阵](docs/02_需求与追踪/需求功能问答对确认矩阵_V1.0.md)
- [需求与设计文档迭代差距分析](docs/02_需求与追踪/需求与设计文档迭代差距分析_V1.0.md)
- [小组文档迭代与模块分工 V2.0](docs/01_项目管理/小组文档迭代与模块分工_V2.0.md)
- [本周更新说明](docs/07_周报与汇报/周报/本周更新说明_20261127.md)
- 下一阶段功能优化计划（当前工作区缺少该文件）
- 四日迭代发布计划与验收记录（当前工作区缺少该文件）
- 版本变更记录（当前工作区缺少该文件）
- [本周需求追溯矩阵汇报 PPT](docs/07_周报与汇报/汇报PPT/知源RAG_本周项目汇报_20261127_需求追溯矩阵.pptx)
- [182 条固定清单重测结果](docs/05_测试与验收/test-results/测试报告与结果/legacy-182-rerun-20261125.xml)
- [存储与工作进程升级指南](docs/04_技术说明/storage-upgrade.md)
- [多模态与数据源接入记录](docs/04_技术说明/multimodal-datasource-v012.md)
- [0.12.0 单元测试与回归报告](docs/05_测试与验收/test-results/测试报告与结果/v0.12-test-report.md)
- [五数据集知识问答功能与性能测试报告](docs/05_测试与验收/test-results/qa-five-datasets-2026-11-16/知识问答模块五数据集功能与性能测试报告_V2.0.md)
- [本地语义检索升级说明](docs/04_技术说明/semantic-retrieval-v09.md)
- [中英召回与报告分章检索记录](docs/04_技术说明/retrieval-v08.md)
- [第一轮质量改进记录](docs/04_技术说明/quality-v010.md)
- [界面与交互改版记录](docs/04_技术说明/ui-redesign.md)

## 版本摘要

| 版本 | 主要变化 |
| --- | --- |
| 1.4.0 | 收敛问答对、知识检索和登录页面；测试性信息默认折叠或移除 |
| 1.3.0 | 启用 BGE-M3 + PostgreSQL FTS/pgvector/HNSW，加速混合检索并加入启动预热和基准脚本 |
| 1.2.0 | 问答对字段即时校验、同库重复问题拦截、并发编辑冲突提示 |
| 1.1.0 | 问答对 CSV/XLSX 批量导入、导入前预检和整批原子写入 |
| 1.0.0 | 中期稳定基线：工程骨架、核心业务模块、权限、存储、审计及自动化测试达到可演示状态 |
| 0.13.0 | 版本化问答对知识库、三路检索、置信度路由、文档 RAG 回退、来源引用和反馈统计 |
| 0.12.0 | 语音与视频转写、HTML 结构化解析、图片 OCR 扩展、网页/API/对象存储/网盘/数据库数据源导入 |
| 0.11.0 | PostgreSQL、pgvector、MinIO、独立 worker 和服务端检索索引 |
| 0.10.0 | 原文定位、数字门禁、问题关键点检查和质量改进 |
| 0.9.0 | 本地 BGE-M3 Embedding 与 BGE Reranker |
| 0.8.0 | 中英查询改写、跨语言召回和报告分章检索 |
| 0.7.x | 报告编辑、审阅、发布快照、模板版本和回收站 |

## 使用范围

本项目用于软件工程课程训练、RAG 技术验证和内部知识管理原型。正式生产部署还需要补充多实例并发、备份恢复、密钥管理、TLS、可观测性、容量评估及安全审计。
