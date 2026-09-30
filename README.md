# Image Source Tracer

图片来源与最早出现时间追溯工具。目标不是依赖某个已知图片 URL 或 URL ID，而是从**图片本身**出发：先做反向搜图找到候选网页，再抓取候选页面中的图片，进行同图 / 高度相似图判断，最后结合网页元数据、Wayback Machine 与 Common Crawl 给出可追溯的最早证据时间。

## 当前阶段

第一版完整 MVP 主链路已实现：图片上传 → Google Lens / SerpAPI 候选发现 → 候选网页抓取 → pHash / dHash STRICT 判断 → OpenCLIP SIMILAR 判断 → Wayback / Common Crawl 历史查询 → Evidence 归一化 → SQLite 持久化 → FastAPI 结果查询。

当前本机已配置 SERPAPI_API_KEY，并已用真实键帽图片完成 Google Lens 全链路实跑。GTX 1660 SUPER CUDA/OpenCLIP、Playwright Chromium、Wayback 和 Common Crawl 也都已做真实请求验证。

需要注意：Wayback / Common Crawl 属于外部档案服务，可能临时 503/504，且部分旧 Common Crawl 索引可能不可用。第一版遇到这类情况会记录失败并继续返回图片匹配结果，不会伪造 earliest evidence。

## 技术路线

- Python 3.11 + FastAPI：主服务与任务编排。
- SerpAPI：第一版反向搜图入口，优先 Google Lens，并预留 Bing / Yandex provider。
- httpx + BeautifulSoup：候选网页常规抓取。
- Playwright：仅作为 JavaScript / 反爬页面的按需兜底，不作为默认抓取器。
- Pillow + imagehash：pHash / dHash，同图、压缩图、轻度缩放图筛选。
- OpenCLIP：语义/视觉相似度，找不同背景、不同裁剪、同设计或高度相似图片。
- SQLite：第一版本地结果、证据和缓存存储。
- Internet Archive CDX + Common Crawl `cdx_toolkit`：历史抓取时间追溯。

不直接 fork Alethia 全项目。Alethia 的反向搜图流水线设计值得复用，但其 GeoCLIP、媒体偏见、AI 生成检测、Gemini 报告等能力与本项目目标无关，整包引入会增加不必要复杂度。

## 文档

- `docs/architecture.md`：架构与框架选择
- `docs/search-pipeline.md`：完整搜索和时间追溯流程
- `docs/api-and-config.md`：需要准备的 API、配置和密钥
- `docs/development-plan.md`：分阶段开发计划与验收标准
- `docs/references.md`：参考项目与官方资料

## 当前 Windows 环境

- 项目虚拟环境：Python 3.11.15，.venv
- PyTorch：2.14.0 + CUDA 13.0 wheel
- GPU：NVIDIA GeForce GTX 1660 SUPER，6 GB 显存
- OpenCLIP：ViT-B/32，CUDA 可用时自动使用 GPU
- Playwright Chromium：已安装，只有普通 HTTP 抓取不足时才使用

正式开发固定使用 Python 3.11 虚拟环境，避免直接使用系统默认 Python 3.14。

## 启动与接口

使用 uv sync --extra dev --extra browser 安装依赖，然后运行 .venv\\Scripts\\uvicorn image_source_tracer.main:app --host 127.0.0.1 --port 8000。

- POST /api/search：上传 JPG/JPEG、PNG、WebP，返回 task_id
- GET /api/search/{task_id}：查看任务状态
- POST /api/search/{task_id}/retry-archives：只重试已有匹配结果的 Wayback / Common Crawl，不重新调用 Lens、深爬或 CLIP
- GET /api/search/{task_id}/results：查看排序后的结果与 Evidence
- GET /health：健康检查

真实 Google Lens 搜索依赖 .env 中的 SERPAPI_API_KEY。
