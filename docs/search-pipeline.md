# 搜索与历史追溯流程

## 目标

输入一张图片，最终得到一组按“最早可核验证据时间”排序的来源记录。

核心原则：**先靠图找到页面，再靠 URL 查历史。** URL 不是发现入口，只是历史取证入口。

## 完整流程

```text
输入图片
  ↓
图片规范化
  - 修正 EXIF 旋转
  - 限制搜索上传尺寸
  - 计算 SHA256 / pHash / dHash
  ↓
反向搜图 Provider Fan-out
  - Google Lens（第一优先）
  - Bing / Yandex（第二阶段补充）
  ↓
得到候选页面 URL + provider 缩略图 + provider 日期
  ↓
URL 规范化 / 去重 / 域名限流
  ↓
候选网页深爬
  - HTML
  - img/src/srcset
  - og:image
  - JSON-LD
  - 商品图 / 文章主图
  ↓
下载候选图片
  ↓
第一层：pHash / dHash
  - 找同图 / 压缩图 / 缩放图
  ↓
第二层：CLIP
  - 找高度相似图 / 同款设计 / 不同背景图
  ↓
提取页面时间证据
  - JSON-LD datePublished / dateCreated / uploadDate
  - article:published_time
  - HTML time 标签
  - provider 返回日期
  - 商品页可解析发布日期
  ↓
对命中的页面 URL / 图片 URL 做历史档案查询
  - Wayback CDX：最早 capture
  - Common Crawl：最早 capture
  ↓
证据归一化
  ↓
按最早时间 + 证据级别排序
```

## 为什么要“候选网页深爬”

反向搜图引擎返回的 thumbnail 不一定是页面真正使用的原图，也可能缺失旧图或只给一个代表性图片。进入来源页面后，需要重新抓取该页面所有合理候选图片，再自行计算相似度。

这是本项目相较普通 TinEye / Lens 手工搜索最关键的增强之一。

## 时间证据模型

结果中不能只有一个 `date`，至少要保存：

| 类型 | 含义 | 用途 |
| --- | --- | --- |
| `page_claimed_date` | 页面自己声明的发布日期 | 线索，可能被修改 |
| `provider_date` | 搜索引擎返回的日期 | 辅助线索 |
| `wayback_first_seen` | Wayback 最早抓到该 URL | 强存在性证据 |
| `commoncrawl_first_seen` | Common Crawl 最早抓到该 URL | 强存在性证据 |
| `http_last_modified` | HTTP Last-Modified | 弱辅助证据 |

最终展示的“最早证据时间”是这些时间中最早的**可解释证据**，同时保留来源类型，不能伪装成“图片真实创作时间”。

## 同图与相似图必须分开

建议结果至少分两档：

```text
STRICT / 同图证据
  pHash / dHash 达到严格阈值

SIMILAR / 高度相似线索
  CLIP 达到阈值，但 hash 不足以判断为同图
```

用户要找“类似键帽在 2018 年前是否出现”时，SIMILAR 很有价值；用户要证明“这张图最早什么时候出现”时，只应优先看 STRICT。

## 历史查询策略

不要为每一张低相似图片查 Wayback / Common Crawl。先做图片筛选，再对高分候选查询历史，避免速度慢和 API 限流。

建议：

1. pHash 命中全部查历史。
2. CLIP Top N（如 30）查历史。
3. 同一 canonical URL 查询结果缓存。
4. Wayback 和 Common Crawl 串行或低并发，尊重 429 / rate limit。
5. 历史服务出现 502/503/504、旧索引不可用或超时，不允许跳过缺失区间后仍宣称“最早”；记录失败并继续返回其它匹配结果。
6. 手工重试历史证据时复用已有匹配结果，并绕过此前的空结果缓存；已成功取得的 Evidence 保留且去重，不重新执行 Lens / 深爬 / CLIP。

## 第一版实现状态

- 图片上传：保留原始字节，同时生成 EXIF Orientation 修正后的 PNG 和不超过 500 KB 的 JPEG 搜索副本。
- URL：去 fragment、清常见 tracking query、去重，并限制同域候选数量。
- 网页：默认 httpx + BeautifulSoup/lxml；HTML 过薄或页面无可用图片时才尝试 Playwright。
- 页面失败：403、CAPTCHA、登录墙等标记 blocked；如果 Lens 本身给了图片 URL，仍可继续对 provider 图片做相似度判断。
- 候选图片：过滤小图以及明显 favicon/logo/sprite/avatar/tracking/pixel/spacer；内容按 SHA256 去重保存。
- STRICT：pHash 和 dHash 均达到配置阈值。
- SIMILAR：不满足 STRICT，但 OpenCLIP cosine similarity 达到阈值。
- 历史查询：所有 STRICT；SIMILAR 只取相似度 Top N。
- Common Crawl：由 cdx_toolkit 动态取得历史 index 列表，再按时间顺序分批查询；如果较早索引不可用，则本次不生成 commoncrawl_first_seen。
- Wayback：页面 URL 与匹配图片 URL 都查询，页面 URL 优先；单个 URL 失败只影响该 URL，不阻断其它候选。
- 结果：STRICT 优先，其次 SIMILAR；同类型按 earliest_evidence_at 升序，无时间排后。

CLIP 只用于视觉高度相似线索，绝不会把 SIMILAR 显示成同图证据。
