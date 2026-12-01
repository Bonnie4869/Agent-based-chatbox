# BNBU Information Chatbot

面向本科申请者和家长的英文校园信息问答系统。沿用 React + TypeScript + Vite 前端与 FastAPI 后端，改为静态分层 FAQ 知识库，不进行实时爬取。

## 启动

Python 3.10+，Node.js 18+。从本 README 所在目录操作：

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe -m uvicorn api.main:app --host 127.0.0.1 --port 8000 --reload
```

另开一个终端：

```powershell
cd frontend
npm ci
npm run dev
```

访问 http://localhost:3000 ，接口文档在 http://localhost:8000/docs 。本地 FAQ 回答无需 API key；模型生成使用下述配置。无匹配内容时返回英文兜底。

Windows 也可以从项目根目录运行 `start_frontend.bat` 启动前端。若 PowerShell 提示 npm 无法识别，需要先安装 Node.js LTS（包含 npm），然后重开终端。在 Node.js 默认安装路径下，该启动脚本也能处理旧终端尚未更新 PATH 的情况。PowerShell 若阻止 npm.ps1，可使用 `npm.cmd run dev`。

## 补充知识库

编辑 `knowledge_base/faq.json`，参考 `knowledge_base/faq.template.json` 和 `knowledge_base/README.md`。目前包含 53 条英文问答：原有 33 条招生等问答，另有 5 条校园设施、历史建设规划、位置、地图及照片入口，以及 9 条英文住宿问答（苑舍名单、管理支持、两期房型及设施）、5 条专业目录及学院归属问答，保留原文出处及申请人和年份范围。照片和地图只保存官方页面链接，不下载图片。奖学金另由下述政策文档覆盖；具体专业介绍与课程要求、设施开放时间及预约规则等内容仍需继续补充。

层级由 `category → subcategory → FAQ` 表达。每次请求读取最新文件，无须建索引或重启。原始爬取正文可留在 `knowledge_base/raw/`，仅放入 raw 不会自动参与问答。

长篇政策已接入独立文档索引：当前有 5 份奖助学金政策、79 个英文小节/段落块。正式 FAQ 和政策知识都只存英文，中文原文只保留在 `knowledge_base/raw/` 供追溯。英文政策在 `knowledge_base/documents/`（2 份官方英文、3 份整理译文），文档清单在 `config/document_sources.json`。确认英文内容、来源和范围元数据后，执行 `python .\scripts\build_document_index.py` 建立或更新索引。详见 [文档知识库说明](knowledge_base/DOCUMENTS.md)。该检索使用本地英文关键词，不使用 embedding 或向量数据库。

## 智谱 GLM-4.7-Flash

已选择智谱 GLM-4.7-Flash，并在 `.env` 中启用模型生成。你需要从 BigModel 平台获取密钥，填写同一文件中的 `ZHIPU_API_KEY`：

```dotenv
BNBU_GENERATE_ANSWERS=true
ZHIPU_API_KEY=your-bigmodel-key
OPENAI_BASE_URL=https://open.bigmodel.cn/api/paas/v4
BNBU_MODEL=glm-4.7-flash
```

智谱使用独立的 `ZHIPU_API_KEY`，不会读取旧服务的 `OPENAI_API_KEY`。原密钥已保留。保存配置后重启后端。接口格式参考 [官方文档](https://docs.bigmodel.cn/cn/guide/models/free/glm-4.7-flash)，免费政策和限流以平台为准。

密钥配置完成后，可以运行不依赖正式知识库的连接测试：

```powershell
.venv\Scripts\python.exe scripts/check_model.py
```

这个测试只发送合成测试消息，不上传正式知识库，也不打印密钥。`GET /api/health` 的 `generation.configured` 只表示配置齐全，不代表已验证连接。

只有检索成功时才发送问题和相关 FAQ 给提供商；缺密钥、超时、限流、空回复或输出截断时返回 FAQ 原文。后端模型请求超时为 60 秒，前端等待为 75 秒。密钥只配置在后端。知识库为空时仍直接兜底，不调用模型。

要切回纯 FAQ 模式，设置 `BNBU_GENERATE_ANSWERS=false`。其他兼容服务仍可使用 `OPENAI_API_KEY`、`OPENAI_BASE_URL`、`BNBU_MODEL` 三项配置。

## 架构

可独立提交的英文系统架构图和 Level 1 数据流图已放在 [docs/diagrams](docs/diagrams/README.md)，包含 PNG、SVG 和可编辑 Mermaid 源码。

```text
React 英文聊天页面
  → POST /api/chat
  → FAQ 检索 + 政策小节检索（保留人群、学年、参评资格上下文）
  → 无匹配：固定英文兜底
  → 有匹配：合并证据 → GLM 根据原文生成英文回答
  → 模型不可用：返回已有英文 FAQ 和相关英文政策片段（含学年、资格与限制）
  → 回答 + 来源链接及政策小节

官方资料 → 人工或离线爬虫整理 → knowledge_base/faq.json
政策详情页 → raw 原始存档 → documents 英文正文 → 按小节/段落切分 → document_index.json
```

这是一套无会话状态的问答服务；聊天记录保留在当前页面内，不向模型发送历史对话。请提出完整问题。当前检索采用英文词项及同义概念匹配而非向量检索；仍需验证改写问题、跨类问题及兜底效果。API 的 retrieval 字段区分 FAQ 数量和文档块数量，answer_mode 区分 generated、faq、document 和 fallback。

## 接口

- `GET /api/health`：服务及知识库状态。
- `GET /api/knowledge-base`：五类及子类别的记录数量。
- `POST /api/chat`：请求 `{"message":"How can I apply?"}`，响应包含 `response`、`sources`、`matched`、`answer_mode`。
- 空问题、纯空格及超长问题返回 422；知识库格式错误返回 503。
- 新页面不使用旧的控制台 WebSocket。

## 验证

```powershell
.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.venv\Scripts\python.exe -m unittest discover -s tests -v
cd frontend
npm run build
```

测试使用临时目录和合成数据，不向正式知识库写入内容，不访问外部模型。

## 旧项目

旧股票、公告、PDF、财表代码和数据已归档到 `old/`，并保留各自的相对目录结构。旧财务入口是 `old/legacy_financial_main.py`，旧 Python 依赖是 `old/requirements-legacy.txt`。旧聊天页面、控制台页面及 WebSocket 辅助代码也在 `old/` 中，不接入当前应用。详情见 `old/README.md`。

当前使用根目录 `requirements.txt` 安装 BNBU 依赖，`main.py` 是新的 BNBU 命令行入口。`.venv/`、前端依赖和构建目录属于当前开发环境，继续保留。

