# 稿件语义分区与迁移

## 标准分区

| 分区 | 起始锚点 | 内容 |
|---|---|---|
| `chinese_front` | 文档首个中文题名 | 中文题名、作者、单位、摘要、关键词 |
| `english_front` | `A ... dataset` 英文题名 | 英文题名、作者、单位、Abstract、Keywords |
| `chinese_profile` | `数据库（集）基本信息简介` | 标题及中文信息表 |
| `english_profile` | `Dataset Profile` | 标题及英文信息表 |
| `body` | `引言` | 引言、各级正文、正文表格和图片 |
| `author_contributions` | `数据作者分工职责` | 标题及作者职责 |
| `references` | `参考文献` | 标题及全部参考文献 |

先运行 `scripts/segment_manuscript.py`。缺少任一标准分区、锚点重复或
锚点落入表格正文时，停止自动迁移并人工确认。

## 输入稿常见顺序

```text
chinese_front
english_front
chinese_profile
english_profile
body
author_contributions
references
```

## 出版顺序

```text
chinese_front
chinese_profile
body
author_contributions
references
english_front
english_profile
```

英文区必须移到文末并从新页开始。

可先生成保留源稿格式的结构迁移中间件：

```bash
python scripts/reorder_segments.py input.docx --output reordered.docx
```

该输出只用于验证语义顺序和内容完整性，不是最终出版稿。最终稿仍需映射出版
模板样式、首页出版组件、分节、页眉和页脚。

## 内容迁移约束

- 迁移单位是 Word 顶层段落或表格，不以换行后的纯文本重建。
- 保留段落内加粗、斜体、上下标、超链接、公式、脚注和域。
- 表格作为整体迁移，禁止把表格单元格拆成普通段落。
- 图片迁移时同步复制关系和媒体文件，并重映射关系 ID。
- 标题与正文样式映射到出版模板；内容文字不因样式映射而重写。
- 出版固定文字、出版元数据和新增的数据引用不计入源稿文本覆盖率。

## 完整性门禁

套版前后分别生成分区清单，再运行：

```bash
python scripts/compare_segments.py source.json target.json \
  --output comparison.json
```

自动迁移稿应满足：

- 所有标准分区存在且只出现一次；
- 中文/英文信息表均存在；
- 正文表格和图片数量与源稿一致；
- 除编辑部明确新增内容外，各分区文本覆盖率为 100%；
- 参考文献不得少于源稿；
- 目标顺序必须符合出版顺序。

相似度比较只用于发现异常，不代替逐项文本覆盖检查。低于阈值必须人工复核。
