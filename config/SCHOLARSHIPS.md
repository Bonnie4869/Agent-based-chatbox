# 奖助学金详情页采集

配置文件为 `config/scholarship_sources.json`。入口是学生事务处奖助学金通知公告页；该页面是文章列表，不适用 FAQ 问题/答案选择器。

从内层项目目录运行：

```powershell
python .\scripts\collect_scholarship_pages.py --fetch
```

程序在线读取入口的 `a.pro-title` 链接，限制同一网站和指定详情路径，按标题关键词选择政策简介、评选/实施办法及奖助学金一览表，排除名单公示。默认最多抓取 6 个详情页，不自动翻页或继续递归。

`index_url` 可更换入口；`include_title_keywords`、`exclude_title_keywords` 控制文章筛选；`max_detail_pages` 控制数量；`detail_content_selector` 指定详情正文区域。目前此站点使用 `div.v_news_content`。新页面结构需要重新验证。

HTML 快照及每页 JSON 保存在 `knowledge_base/raw/scholarships/`；`collection_report.json` 记录抓取状态。去掉 --fetch 可以从本地快照重新提取。

JSON 包含详情页来源、列表入口、正文、附件链接、图片及正文中的年份。`year_mentions` 仅表示文本里出现了这些年份，不代表政策适用年份。图片和 PDF 附件不会自动 OCR 或解析，需要继续检查。所有文档标为 needs_review，尚未翻译、拆成 FAQ 或写入正式知识库。

后续整理英文 FAQ 时，应使用具体政策详情页作为 source_url，并核对适用学年、在校生年级、新生/在校生身份和申请人条件。不要把在校生奖学金直接当作新生入学奖学金，也不要从获奖名单推导通用申请资格。
