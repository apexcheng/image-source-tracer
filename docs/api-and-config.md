# API 与配置准备

## 第一版必须准备

### 1. SerpAPI Key

配置：

```env
SERPAPI_API_KEY=...
```

用途：

- Google Lens 反向搜图
- 后续可继续接 Bing / Yandex 相关搜索 provider

选择 SerpAPI 的主要原因：它已经支持直接上传本地 JPG / PNG / WebP，再把返回的 `image_id` 用于 Google Lens 查询，因此第一版**不需要 Cloudinary，也不需要先把图片公开到互联网**。

注意：SerpAPI Image API 当前上传限制为 500 KB，因此搜索前需要自动生成一份不超过限制的临时副本；原图本地保留用于相似度计算。

## 不需要 API Key

### 2. Wayback Machine / Internet Archive CDX

不需要 Key。

用途：查询候选网页 URL / 图片 URL 的历史 capture，寻找最早被存档的时间。

需要处理：429、超时、偶发不可用，并做缓存。

### 3. Common Crawl

不需要 Key。

第一版使用官方 `cdx_toolkit`，而不是自己手工遍历 `CC-MAIN-YYYY-NN-index` URL。

`cdx_toolkit` 可以统一查询 Common Crawl 的多个 crawl，也能查询 Internet Archive CDX；但两边都可能限流，必须低并发并指数退避。

## 第一版不需要

- Google AI / Gemini API：与“寻找图片来源”无关。
- Cloudinary：SerpAPI 已支持本地图片上传。
- AI-or-Not：与本项目目标无关。
- GeoCLIP：与本项目目标无关。

## 可选配置

### HTTP / HTTPS Proxy

Windows 网络如果访问 Google、Common Crawl 或部分海外站点不稳定，可以只给本项目进程配置代理：

```env
HTTP_PROXY=
HTTPS_PROXY=
```

不要为了该项目直接修改系统级代理。

### Playwright

仅当候选页面需要 JavaScript 才安装浏览器运行时：

```text
uv sync --extra browser
playwright install chromium
```

正常 HTML 页面不走 Playwright。

## 建议运行参数

`.env.example` 已准备以下参数：

- `MAX_CANDIDATE_PAGES`：单图最多处理多少候选页面
- `MAX_IMAGES_PER_PAGE`：每页最多下载多少张候选图片
- `CRAWL_CONCURRENCY`：普通网页抓取并发
- `PHASH_MAX_DISTANCE`：严格同图阈值
- `CLIP_SIMILARITY_THRESHOLD`：视觉相似阈值
- `ARCHIVE_REQUEST_INTERVAL_SECONDS`：历史服务查询节流

第一版另外使用：

- MAX_PAGES_PER_DOMAIN：限制单个域名占用候选页数量
- MIN_IMAGE_WIDTH / MIN_IMAGE_HEIGHT：候选小图过滤
- DHASH_MAX_DISTANCE：dHash STRICT 阈值
- CLIP_BATCH_SIZE：OpenCLIP GPU 批大小，GTX 1660 SUPER 默认 16
- SIMILAR_ARCHIVE_TOP_N：SIMILAR 中进入历史查询的数量
- ENABLE_PLAYWRIGHT_FALLBACK：是否允许按需浏览器渲染

这些阈值不要现在拍死，正式开发后用键帽样本做一轮小规模标定。

## 第一版 API

- POST /api/search：multipart 上传 image，支持 JPG/JPEG、PNG、WebP，返回 task_id。
- GET /api/search/{task_id}：返回任务状态、错误摘要、失败候选页数量。
- POST /api/search/{task_id}/retry-archives：只对已有 STRICT / SIMILAR 结果重试 Wayback 与 Common Crawl，并补写缺失 Evidence；不会重新执行 Lens、网页深爬或 CLIP。
- GET /api/search/{task_id}/results：返回 rank、page_url、image_url、title、domain、STRICT/SIMILAR、hash distance、CLIP similarity、earliest evidence 与完整 Evidence 列表。

## 当前密钥状态

本机当前未创建 .env，因此没有 SERPAPI_API_KEY。代码不会把 Key 写入 Git；补 Key 后即可做真实 Lens 链路验收。
