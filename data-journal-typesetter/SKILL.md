---
name: data-journal-typesetter
description: 将用户上传的数据论文终版 DOCX 按《中国科学数据》出版样式排版为出版级 Word，收集并校验专题、分类、论文 DOI、CSTR、数据集 DOI、收稿/录用/出版日期，自动提取数据通信作者并计算卷期。用于数据期刊排版、终稿套版、出版元数据补录、三审三校和出版前 DOCX 质检。
---

# 数据期刊出版排版

## 目标

把内容已经定稿的 Word 稿件转换为出版级 DOCX。保留正文内容、表格、图片、公式、参考文献和中英文信息，只改变出版结构、版式与出版元数据。

必须同时使用现有 Word 文档处理能力完成 DOCX 编辑，并在交付前执行“渲染全部页面 → 逐页检查 → 修复 → 重新渲染”。

## 输入

需要：

1. 待排版 DOCX；
2. `assets/published-reference.docx` 作为版式权威参照；
3. 用户确认的出版元数据。

先运行：

```bash
python scripts/inspect_manuscript.py input.docx --output manuscript.json
```

从稿件自动提取标题、数据通信作者、邮箱、数据服务网址和已有标识符。不要要求用户重复填写已经可靠提取的内容；将其展示给用户确认。

## 元数据收集

按 `references/metadata-schema.md` 收集字段。至少确认：

- 是否有专题；有则填写完整专题名；
- 分类；
- 论文 DOI；
- 论文 CSTR；
- 一个或多个数据集 DOI；
- 收稿日期；
- 录用日期；
- 网络出版日期；
- 数据通信作者姓名和邮箱；
- 页码或文章号（若编辑部已经分配）。

将结果保存为 JSON，再运行：

```bash
python scripts/validate_metadata.py metadata.json
```

校验失败时只追问缺失或冲突字段。

写入出版元数据：

```bash
python scripts/apply_publication_metadata.py \
  --template assets/published-reference.docx \
  --metadata metadata.json \
  --output publication.docx \
  --report publication-audit.json
```

该脚本只负责出版元数据层；不得把它误当成适用于任意稿件的正文迁移器。

## 固定业务规则

完整规则见 `references/publication-rules.md`。核心规则：

- 2026 年对应第 11 卷；每年增加 1 卷。
- 每年 4 期：1–3 月第 1 期，4–6 月第 2 期，7–9 月第 3 期，10–12 月第 4 期。
- 用户无法确定月、日时允许填写 `YYYY-**-**`；网络出版月份未知时不猜测期号。
- 首页专题条由左侧固定“专题”和右侧动态专题名组成。
- 有专题时替换右侧文字，保持原版式。
- 无专题时删除顶部整条专题标签及其外框，不删除分类或其他首页边栏。
- 首页边栏“论文通信作者”取“数据库（集）基本信息简介”中的“数据通信作者”，不是正文星号作者。
- 自动提取结果必须让用户确认；存在多个候选或缺少邮箱时必须询问。

## 排版策略

使用“出版参照稿为结构基底，待排版稿为内容来源”的 Base-Replace 策略。

1. 复制出版参照稿为输出文件，绝不修改参照原件。
2. 保留参照稿的主题、样式、页眉、页脚、分节、Logo、开放获取标识和页面设置。
3. 将源稿内容按语义区域映射到中文题名区、中文摘要区、数据库简介、正文、作者分工、参考文献、英文题名摘要和 Dataset Profile。
4. 合并源稿中的图片及关系文件，避免丢图。
5. 清除会覆盖模板样式的源稿直接格式，但保留斜体、上下标、加粗语义和公式。
6. 写入出版元数据并执行专题显隐规则。
7. 中英文正文不得丢段、重段或改变文字。

在首次处理新的稿件结构时，先读取 `references/publication-rules.md`，再分析源稿和参照稿的实际结构，不得仅按段落序号硬编码。

正文迁移前读取 `references/content-mapping.md`，并运行：

```bash
python scripts/segment_manuscript.py input.docx --output source-segments.json
```

缺少标准分区或存在重复锚点时不得自动迁移。迁移后再次分区，并使用
`scripts/compare_segments.py` 检查各分区覆盖情况。

完整构建使用：

```bash
python scripts/build_publication.py \
  --source input.docx \
  --template assets/published-reference.docx \
  --metadata metadata.json \
  --output publication.docx \
  --audit-dir audit
```

该入口依次执行分区、模板注入、图片关系重映射、元数据写入和内容覆盖检查。
模板注入层必须达到 100% 源文本覆盖；元数据层允许已声明的邮箱和出版引用
变化，但各分区源覆盖率不得低于 99%。任何一步失败都不得交付。

## 质量门禁

交付前必须：

1. 对比源稿和输出稿的正文文本、表格数量、图片数量和参考文献条数；
2. 检查 DOI/CSTR/日期/卷期是否与 metadata.json 一致；
3. 检查专题存在或删除是否符合用户选择；
4. 检查首页通信作者与数据通信作者一致；
5. 将最终 DOCX 渲染为逐页 PNG，并检查全部页面；
6. 检查无文本截断、重叠、乱码、空白占位、孤立标题、破表、丢图和错误页眉页脚；
7. 发现问题后修复并重新渲染，直到通过。

最终只交付出版级 DOCX；除非用户要求，不交付内部 JSON、渲染图和分析文件。
