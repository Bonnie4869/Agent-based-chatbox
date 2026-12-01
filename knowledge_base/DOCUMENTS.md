# FAQ 与长篇政策混合检索

正式知识库只存英文。FAQ 保留在 `faq.json`；长篇政策的英文正文保存在 `documents/*.en.json`，按小节切分后的检索索引为 `document_index.json`。中文原文或中英双语原页只保留在 `raw/`，用于来源追溯和核对，不直接参与检索，也不作为证据发送给 GLM。

## 更新流程

1. 抓取政策：`python .\scripts\collect_scholarship_pages.py --fetch`。
2. 在 `documents/<id>.en.json` 整理英文正文：有完整官方英文版时使用英文版，`content_origin` 填 `official_english`；只有中文时先翻译并核对金额、资格、限制和年份，填 `english_translation`。没有官方英文名称的奖项使用描述性译名，并在正文注明。文件还需包含 `id`、`language: "en"`、`source_file`、`source_url`、`source_sha256` 和 `text`。哈希是原始 JSON 文件完整字节的 SHA-256，可用 PowerShell `Get-FileHash` 获取。哈希只绑定来源版本，不自动证明翻译正确。
3. 在 `config/document_sources.json` 登记 `source_file`（原始文件）、`content_file`（英文文件）、`language: "en"`，并核对英文标题、申请人范围、在校生/新生范围和适用学年。未明确的适用年份填 null，不能从正文随便找一个年份代替。
4. 建立索引：`python .\scripts\build_document_index.py`。
5. 刷新页面后提问。无需重新训练模型。

原文更新后，必须先重新核对英文内容并更新其来源哈希，再重建索引。服务分别校验原文和英文内容的哈希；来源过期的翻译不能直接重建为新索引。索引构建和读取都拒绝包含中文正文的政策证据。

## 当前结构

`category → English document → section → paragraph chunk`，每个块保留英文政策名称、正文小节、原文来源、学年、适用人群以及同文件里的资格和限制上下文。英文正文支持 `## 小节标题`（标题实际填写英文）或 `II. Eligibility` 等罗马数字标题。较长小节在段落边界切分，不截断单独的数值表格行。每份政策只索引一个英文版本。

当前是 53 条英文 FAQ，以及 5 份政策、79 个英文正文块。其中 2 份使用官方英文版，3 份为根据中文来源整理的英文译文。所有原文保留。图像和附件链接保留在原始抓取文件中，此索引只处理已提取的文本，不执行 OCR 或读取附件 PDF。新增校园地图和照片 FAQ 只提供官方页面链接，不下载媒体。

## 检索与回答

FAQ 使用已有英文词项匹配。文档使用英文关键词和同义概念映射（奖项名、资格、金额、申请、兼得等），对英文正文小节排序；没有 embedding 或向量数据库，不能保证任意英文改写都命中。概念词表只辅助找资料，不包含政策答案。

两种检索共用从英文内容提取的词汇，对未知单词做有阈值和歧义检查的编辑距离模糊匹配，支持漏字、错字及相邻字母颠倒。无固定错词纠正表。范围过滤仍在匹配后执行，避免错拼容错绕过学年、申请人群或住宿期别限制。

每次最多合并 2 条英文 FAQ 和 3 个英文文档块（仅有 FAQ 时最多 3 条）。问题明确提到某项奖学金时优先对应的政策文件；保留同份政策的参评对象及限制上下文，再将英文证据统一交给 GLM。英文 prompt 要求遵守人群、年级和学年限制，并区分官方英文和整理译文。来源链接仍指向原始官方页面，即使该页面只有中文。

接口增加 retrieval.faq_count、retrieval.document_chunk_count。source 中 evidence_type=document、document_id、section 标记具体政策片段。前端展示回答和官方来源；回答类型与检索数量保留在 API 中供调试。

- generated：GLM 根据检索资料生成回答。
- faq：直接返回英文 FAQ，模型未生成或不可用；混合查询时同时展示相关英文政策片段及来源。
- document：找到英文政策，但模型不可用或未开启，直接展示检索到的英文政策片段、学年、适用范围、评选标准和限制条件，以及官方链接。共享条件按每份文档展示一次，不由模型编写摘要。
- fallback：没有足够相关证据，不调用模型。

测试问题：

- Can first-year students apply for the President's Honor Scholarship?
- How much is the President's Honor Award?
- Do I need to apply for the First Class Award?
- What tuition fees and scholarships are available?

2025–2026 评选办法不能无条件当成其他学年的确定政策。系统不会根据名单或金额自行推断每位学生的获奖资格。索引和 prompt 约束仍需用真实问题验证，不能替代政策原文审核。
