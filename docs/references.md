# 参考资料

## 现成项目

### Alethia

https://github.com/ammarsapru/alethia-main

可参考：

- Multi-engine reverse image search
- SerpAPI provider 聚合
- 感知哈希验证
- 来源去重
- provider 日期归一化

不准备直接照搬：GeoCLIP、Gemini 报告、AI 生成检测、媒体偏见分析等。

当前仓库根目录未看到明确的 `LICENSE` 文件，因此本项目只把它作为公开架构/流程参考，不直接复制其实现代码；后续如果要复用具体代码，先确认授权条款。

### Common Crawl cdx_toolkit

https://github.com/commoncrawl/cdx_toolkit

官方工具，可统一访问 Common Crawl CDX，并支持 Internet Archive CDX。适合做多年份历史抓取查询，避免手工逐个 Common Crawl index 拼 URL。

## 官方 API 文档

### SerpAPI Image API

https://serpapi.com/image-api

用途：本地图片上传，返回短期 `image_id`。当前支持 JPG/JPEG、PNG、WebP，最大 500 KB。

### SerpAPI Google Lens API

https://serpapi.com/google-lens-api

用途：使用上传得到的 `image_id` 直接做 Google Lens 搜索。

## 设计参考结论

本项目不尝试“爬完整个互联网”。搜索引擎负责发现候选页面，本项目爬虫只深入候选来源及必要的历史档案。这样搜索空间、速度、反爬风险和资源消耗都可控。
