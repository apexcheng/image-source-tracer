# 开发计划

目标是按最短路径先得到“给一张图，能返回最早相似来源”的可用版本。

## 当前状态

第一版 MVP 已一次性完成阶段 0～5 的实现，并已完成真实 Google Lens 图片搜索验收。

已实际验证：Python 3.11 .venv、FastAPI health、真实 SerpAPI / Google Lens、pHash / dHash、OpenCLIP + GTX 1660 SUPER CUDA、Playwright Chromium、Wayback CDX、Common Crawl 当前索引查询、SQLite / SQLAlchemy，以及单候选失败不取消其它候选。

历史档案服务存在外部可用性边界：Wayback 可能临时 503，部分旧 Common Crawl 索引可能 404/504。第一版只在能完整取得可核验证据时写入 earliest evidence；历史服务失败不会使整次图片搜索失败。

## 阶段 0：基础骨架 ✅

内容：

- Python 3.11 uv 环境
- FastAPI 项目骨架
- SQLite
- 配置加载
- 单图上传接口

完成标准：图片上传后能产生任务 ID，并保存原图基本信息和 hash。

## 阶段 1：Google Lens 候选发现 ✅

内容：

- SerpAPI Image API 上传临时压缩图
- Google Lens API
- 候选 URL / thumbnail / provider date 归一化
- URL 去重

完成标准：输入一张键帽图，可以稳定得到一批真实候选来源 URL。

这是第一条关键链路；阶段 1 没打通前，不做后续复杂功能。

## 阶段 2：候选网页深爬 ✅

内容：

- httpx + BeautifulSoup
- 提取页面图片
- 提取 JSON-LD / Open Graph / 时间字段
- 图片下载、类型和尺寸过滤
- 域名级限流
- 必要时 Playwright fallback

完成标准：对候选来源页能拿到真正页面图片，而不只依赖搜索引擎 thumbnail。

## 阶段 3：图片相似度 ✅

内容：

- pHash / dHash
- 可选中心裁剪 hash
- OpenCLIP embedding
- GPU 推理
- 相似度缓存

完成标准：结果能明确分出：

- 疑似同图
- 高度相似
- 无关

## 阶段 4：最早时间追溯 ✅

内容：

- Wayback CDX earliest capture
- Common Crawl `cdx_toolkit`
- 页面声明时间
- provider 时间
- 统一 Evidence 模型

完成标准：每条高分候选都能列出已有时间证据，并按最早证据排序；查不到时明确显示“无历史档案”，不能填猜测时间。

## 阶段 5：结果持久化与 API ✅

内容：

- SQLite 查询记录
- 结果表
- FastAPI JSON 结果
- 保存候选页面、图片和历史证据引用

完成标准：一次搜索结果可复查，不需要重新请求所有外部服务。

CSV 导出没有纳入本轮用户要求，因此未额外实现。

## 阶段 6：再决定使用界面

暂不设计最终 UI。等前 5 阶段跑通后，再决定：

- FastAPI 自带简单页面
- 单独 Web UI
- CLI

不在功能链路稳定前投入界面开发。

## 暂不做

- 全互联网自主爬虫
- 大规模分布式爬取
- 向量数据库
- 用户系统
- 云端部署
- Gemini / AI 报告
- 自动生成法律或取证结论

这些都不是第一版完成目标所必需。
