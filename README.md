# Image Source Tracer | 图片来源追溯

> 从一张图片出发，寻找相同或高度相似的网页图片，并追溯可核验的最早出现证据。

[![GitHub stars](https://img.shields.io/github/stars/apexcheng/image-source-tracer?style=social)](https://github.com/apexcheng/image-source-tracer/stargazers)
[![GitHub forks](https://img.shields.io/github/forks/apexcheng/image-source-tracer?style=social)](https://github.com/apexcheng/image-source-tracer/network/members)
![Python](https://img.shields.io/badge/Python-3.11-blue)
![FastAPI](https://img.shields.io/badge/API-FastAPI-green)
![OpenCLIP](https://img.shields.io/badge/Vision-OpenCLIP-orange)

Reverse-image source discovery and earliest-evidence tracing using Google Lens, perceptual hashing, OpenCLIP, and public web archives.

## 为什么做这个项目？

普通反向搜图可以找到相似图片，但找到一张图，并不等于找到了它的来源，更不等于找到了它最早出现的时间。

Image Source Tracer 将反向搜图、图像匹配与网络历史证据整合成一条可追溯的分析流水线，重点回答：

- 网络上有哪些网页使用了相同或高度相似的图片？
- 候选结果到底是同一张图，还是仅仅外观相似？
- 有没有可核验的网页时间或历史存档作为证据？

适合图片来源核查、商品素材溯源、重复图片研究以及视觉检索技术实践。最早**已发现的证据**不代表真实的首次发表时间，也不直接证明作者身份或版权归属。

## 核心能力

| 能力 | 实现方式 |
| --- | --- |
| 反向搜图 | Google Lens / SerpAPI，从本地输入图片发现候选网页 |
| 网页采集 | httpx + BeautifulSoup，必要时使用 Playwright 渲染 |
| 同图识别（STRICT） | pHash / dHash，处理轻度缩放、压缩等变化 |
| 视觉相似（SIMILAR） | OpenCLIP，寻找不同裁剪、背景或设计的相似对象 |
| 时间追溯 | 网页元数据、Wayback Machine 和 Common Crawl |
| 证据管理 | 区分不同时间来源，统一结果格式，SQLite 本地持久化 |
| 任务 API | FastAPI，支持状态查询、结果查询及独立历史证据重试 |

## 工作原理

```mermaid
flowchart TD
    A["输入图片"] --> B["反向搜图：Google Lens / SerpAPI"]
    B --> C["候选网页与图片采集"]
    C --> D["pHash / dHash 严格匹配"]
    C --> E["OpenCLIP 视觉相似度"]
    D --> F["候选结果与匹配类型"]
    E --> F
    F --> G["网页时间与历史档案查询"]
    G --> H["证据归一化与 SQLite"]
    H --> I["FastAPI 结果查询"]
```

项目不把视觉相似度直接当成同一图片证据；网页声明日期、历史档案首次抓取等也分别保留其来源。

## 快速开始

当前版本为本地运行的 API 型 MVP。开发及实际 GPU 验证环境是 Windows、Python 3.11、NVIDIA GTX 1660 SUPER（6 GB）、CUDA 版 PyTorch。仓库锁定 CUDA 依赖，其他平台或 CPU 环境可能需要适配依赖，尚未确认可直接使用同一锁文件安装。

准备 Git、uv、Python 3.11，以及有效的 SerpAPI Key。

```powershell
git clone https://github.com/apexcheng/image-source-tracer.git
cd image-source-tracer
uv sync --extra dev --extra browser
Copy-Item .env.example .env
uv run playwright install chromium
```

编辑本地 `.env`，填写 `SERPAPI_API_KEY`。然后启动：

```powershell
uv run uvicorn image_source_tracer.main:app --host 127.0.0.1 --port 8000
```

打开 [API 交互文档](http://127.0.0.1:8000/docs)，上传 JPG/JPEG、PNG 或 WebP 图片，取得任务 ID 后查询状态及结果。

| API | 用途 |
| --- | --- |
| `POST /api/search` | 上传图片并创建任务 |
| `GET /api/search/{task_id}` | 查询任务进度 |
| `GET /api/search/{task_id}/results` | 获取候选结果、匹配类型与证据 |
| `POST /api/search/{task_id}/retry-archives` | 独立重试已有匹配结果的历史档案查询 |
| `GET /health` | 服务健康状态 |

详细参数、运行边界见 [API 与配置](docs/api-and-config.md)。

## 当前进展与边界

第一版主链路已实现。此前在开发环境中完成过真实 Google Lens 图片搜索、OpenCLIP GPU 匹配以及 Playwright 和历史档案服务请求验证。

- 反向搜索实际依赖第三方 API，可能产生成本；上传图片前确认有权向第三方提供该图片。
- Wayback Machine 和 Common Crawl 可能限流、超时、缺少存档；不虚构日期，失败时仍可返回已有匹配结果。
- 当前只有 Google Lens provider，其他搜索引擎为扩展方向。
- 本地 API 尚非面向公网的生产服务；不要直接暴露无鉴权的服务。
- 不将 API Key、原图、缓存和本地数据库提交到 GitHub。

## 项目结构与开发

| 路径 | 说明 |
| --- | --- |
| [src/image_source_tracer/](src/image_source_tracer/) | API、采集、匹配、档案查询、证据与数据存储 |
| [tests/](tests/) | 核心、图像匹配、流程及 provider 测试 |
| [docs/architecture.md](docs/architecture.md) | 架构及技术选择 |
| [docs/search-pipeline.md](docs/search-pipeline.md) | 搜索与时间追溯流程 |
| [docs/development-plan.md](docs/development-plan.md) | 开发计划及验收标准 |
| [docs/references.md](docs/references.md) | 技术参考 |

```powershell
uv run pytest
uv run ruff check .
```

如果你也在研究图像检索、AI 视觉或网页溯源，欢迎 Star，并通过 [Issues](https://github.com/apexcheng/image-source-tracer/issues) 分享意见。

## English keywords

Reverse Image Search · Image Source Tracing · Image Similarity · Computer Vision · OpenCLIP · Perceptual Hashing · Google Lens · Wayback Machine · Common Crawl · OSINT · FastAPI
