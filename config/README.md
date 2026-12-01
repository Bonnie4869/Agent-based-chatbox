# FAQ 页面提取配置

本科申请入口另在 `admissions_sources.json` 登记：使用 link_only 保存招生政策目录网址，不提取政策详情。可运行 `python .\scripts\collect_campus_pages.py --config .\config\admissions_sources.json` 更新引用记录。通用本科申请问答先介绍内地高考路线，再提供国际生路线；已有内地常见问题和国际生常见问题继续作为补充出处。

奖助学金通知公告这种“列表 → 详情页”的采集使用独立配置 `scholarship_sources.json`，具体命令见 `SCHOLARSHIPS.md`。

校园建设及校园参考链接放在 `campus_sources.json`。运行 `python .\scripts\collect_campus_pages.py --fetch` 只下载 `mode: "article"` 页面的 HTML 并提取文字；`mode: "link_only"` 只登记网址，连页面 HTML 也不会请求。地图和照片目前都使用 link_only，图片、附件、地图坐标不下载或解析。不加 --fetch 则读取已有建设页快照。输出在 `knowledge_base/raw/campus/`，核对并整理英文后才加入正式 FAQ。建设页的预计竣工日期是历史规划，不能据此确认目前已开放。

住宿来源清单为 `accommodation_sources.json`，登记学生事务处的三个英文页面：一期设施、二期设施和苑舍概况。在线更新：`python .\scripts\collect_campus_pages.py --config .\config\accommodation_sources.json --fetch`；省略 --fetch 则离线提取。来源保存于 `knowledge_base/raw/accommodation/`，不会下载图片。核对资料后更新英文 FAQ，保留来源记录，并通过 `campus_phase` 标记 I、II 或 all；不要混用两期房型、床铺尺寸或苑舍社区与实体楼栋的数量。

专业清单来源为 `programme_sources.json`，包含国际招生专业页、四个学院主页和教务处手册索引。在线更新：`python .\scripts\collect_campus_pages.py --config .\config\programme_sources.json --fetch`。来源保存于 `knowledge_base/raw/programmes/`，只下载 HTML，不下载图片或手册附件。学院主页和手册索引原始快照包含导航，整理正式英文 FAQ 时只采用已核对的专业资料，不能把原始整页文字直接当作知识库。国际招生页的 32 个专业与学院主页额外列出的专业分别注明来源范围，不据差异推断停招或所有人可申请。

所有要提取的页面集中写在 `faq_sources.json` 的 `pages` 数组中。可手动在线抓取，也可从保存的 HTML 离线提取，不会在用户聊天时访问官网。

每页包含：

| 字段 | 用途 |
| --- | --- |
| id | 页面唯一标识，小写英文、数字和下划线；也是输出文件名及 FAQ ID 前缀 |
| enabled | true 表示本次处理，false 表示暂不处理 |
| url | 原始官网页面链接，用于记录来源，不是 download=true 链接 |
| local_file | 在线抓取时保存 HTML 的位置，离线模式时读取的位置；在线输出必须位于 knowledge_base/raw/ 内 |
| language | 原始资料语言，例如 zh 或 en，不会自动翻译 |
| extractor | accordion（默认）适合折叠问答，qa_paragraphs 适合以 Q/A 开头的连续段落 |
| selectors.item | 每组问答的容器，例如 li.item |
| selectors.question | 容器内的问题，例如 div.title |
| selectors.answer | 容器内的答案，例如 div.content |
| selectors.container | qa_paragraphs 模式使用的正文区域，例如 div.editor-content |

当前解析器支持 `标签` 或 `标签.类名` 两种选择器，不支持任意 CSS 表达式。不同页面需要检查 HTML 结构，不能保证通用规则适用于所有官网页面。规则不匹配会记录失败，不会退回到保存整页导航文字。

## 操作流程

1. 在配置中添加官方网页地址、HTML 保存位置、解析方式和规则。
2. 将需要抓取的页面设为 `enabled: true`。
3. 从内层项目目录运行在线抓取与提取：

```powershell
python .\scripts\extract_faq_pages.py --fetch
```

程序按配置的 URL 请求已启用的页面，校验解析成功后保存 HTML 快照和 JSON，无须先手动保存网页。每次执行 --fetch 都会重新请求已启用的网页。不会自动发现新链接、递归爬取或自动调用大模型。

程序默认读取 `config/faq_sources.json`。也可通过 `--config` 指定另一份配置。之后若只想处理已下载的快照，可以离线运行：

```powershell
python .\scripts\extract_faq_pages.py
```

不加 --fetch 时不会联网；文件缺失会提示使用 --fetch。

输出放在配置指定的 `output_dir`（必须位于 `knowledge_base/raw/` 内）：每页一个 JSON，另有 `extraction_report.json` 记录成功、失败、禁用状态。成功提取的页面会更新对应输出，失败页面已有的旧输出会保留，因此请以本次报告判断是否可用。

目前中文常见问题和国际生英文 FAQ 页面已启用并验证；国际生页面使用 qa_paragraphs 和 div.editor-content。其他问题页面尚未验证规则，先禁用。

输出保留原文、表格和来源，是待审核资料。还需要英文整理、分类及年份核对，再加入正式 `knowledge_base/faq.json`；不会自动合并进正式知识库。
