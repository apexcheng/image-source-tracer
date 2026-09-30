# Image Source Tracer

图片来源与最早出现时间追溯工具。目标不是依赖某个已知图片 URL 或 URL ID，而是从**图片本身**出发：先做反向搜图找到候选网页，再抓取候选页面中的图片，进行同图 / 高度相似图判断，最后结合网页元数据、Wayback Machine 与 Common Crawl 给出可追溯的最早证据时间。

## 当前阶段

当前只完成开发前准备：技术选型、搜索流程、API / 配置清单、数据模型与分阶段开发计划。尚未开始正式功能开发。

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

- Python 默认版本：3.14.6
- 可用 Python：3.12、3.11（uv 已安装）
- uv：0.11.17
- Git：2.55.0
- GPU：NVIDIA GeForce GTX 1660 SUPER，6 GB 显存

正式开发固定使用 Python 3.11 虚拟环境，避免直接使用系统默认 Python 3.14。
