# 架构与技术选型

## 1. 基础框架

第一版采用 **Python 3.11 + FastAPI**。

原因：

- 反向搜图、网页抓取、图像哈希、CLIP、CDX 历史查询都以 Python 生态最直接。
- Alethia 本身也是 FastAPI 后端，已有设计可以参考。
- Windows 当前已经有 uv 管理的 Python 3.11，无需改系统 Python。
- 后续如需 UI，可再接轻量前端；当前不为 UI 提前增加 Next.js 复杂度。

## 2. 不直接整包 fork Alethia

Alethia 很接近本项目的前半段：

- Google Reverse Image / Google Lens / Bing / Yandex 并行搜索
- 感知哈希验证
- 来源去重
- provider 日期归一化

但它还包含 GeoCLIP、Gemini、AI-or-Not、媒体偏见分析、地图、报告生成等大量本项目不需要的功能。

第一版策略：**参考其 provider 聚合和结果结构，不直接继承全部产品代码**。这样更容易把后续重点放在“候选页面深爬 + 图片二次筛选 + 历史时间取证”。

## 3. 模块划分

建议正式开发时使用：

```text
src/image_source_tracer/
├─ api/                 FastAPI 路由
├─ providers/           Google Lens / Bing / Yandex 候选发现
├─ crawler/             网页抓取、图片提取、元数据提取
├─ similarity/          pHash / dHash / CLIP
├─ archives/            Wayback / Common Crawl
├─ evidence/            时间证据归一化、可信级别
├─ storage/             SQLite、缓存
└─ pipeline/            整体任务编排
```

## 4. 抓取层

默认：

- `httpx` 请求网页
- `BeautifulSoup + lxml` 解析 HTML
- 提取 `img[src]`、`srcset`、`picture/source`、`og:image`、Twitter Card、JSON-LD 图片字段

仅当普通 HTTP 抓不到真实内容时，才进入 Playwright fallback。

这样比所有页面都开浏览器快得多，也减少验证码和资源消耗。

## 5. 图片相似度层

必须明确分成两类：

### A. 同图 / 近似同图

使用 pHash / dHash：

- 缩放
- JPEG 压缩
- 轻微亮度变化
- 轻度裁剪可配合中心裁剪再算 hash

结果标签例如：`exact_like`。

### B. 视觉高度相似

使用 OpenCLIP embedding + cosine similarity：

- 不同背景
- 不同裁剪
- 同设计、同款式
- 类似颜色 / 外观

结果标签例如：`visual_similar`。

CLIP 结果不能作为“同一张图片”的证明，只作为扩大历史候选范围的线索。

## 6. Windows / GPU

GTX 1660 SUPER 6 GB 足够跑 ViT-B/32 级别的 CLIP 模型。第一版不使用大模型。

PyTorch/CUDA 已按当前官方 Windows CUDA wheel 安装。当前项目通过 uv 的 PyTorch 官方 cu130 index 使用 torch 2.14.0+cu130，并已在 NVIDIA GeForce GTX 1660 SUPER 上验证 CUDA 可用；不修改系统 Python。

## 7. 第一版实际模块

当前已落地 api、providers、crawler、similarity、archives、evidence、storage、pipeline 八个模块；没有引入 Celery、Redis 或独立任务服务。FastAPI 第一版直接使用后台任务执行单图搜索，结果持续写入 SQLite。

SQLite 当前保存 SearchTask、InputImage、CandidatePage、CandidateImage、MatchResult、Evidence。文件缓存保存 SerpAPI 原始 JSON、网页 HTML、按内容 SHA256 去重的候选图片、OpenCLIP embedding、Wayback 查询和 Common Crawl 查询。

原始上传文件、EXIF 修正后的规范化图片和不超过 SerpAPI 500 KB 的搜索副本分开保存。
