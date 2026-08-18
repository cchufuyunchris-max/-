# 出版元数据

## JSON 结构

```json
{
  "topic": {
    "enabled": true,
    "name": "生态系统国家野外站历史数据整编专题"
  },
  "classification": "生态系统与环境科学",
  "running_title": "2017-2022",
  "article_doi": "10.11922/11-6035.nesdc.2025.0115.zh",
  "article_cstr": "用户填写的 CSTR",
  "dataset_dois": [
    "10.57760/sciencedb.j00001.01525"
  ],
  "dates": {
    "received": "2025-06-25",
    "accepted": "2026-**-**",
    "online": "2026-**-**"
  },
  "data_corresponding_author": {
    "name": "陈仕东",
    "email": "sdchen@fjnu.edu.cn",
    "email_aliases": []
  },
  "citations": {
    "article": "陈紫源, 陈仕东, 黄锦学, 等. 2017–2022年福建三明站森林生态系统日尺度气象数据集[J/OL]. 中国科学数据, 2026, 11. (2026-**-**). DOI:10.11922/11-6035.nesdc.2025.0115.zh.",
    "dataset": "陈紫源, 陈仕东, 黄锦学, 等. 2017–2022年福建三明站森林生态系统日尺度气象数据集[DS/OL].V1.Science Data Bank, 2025. (2026-**-**). DOI:10.57760/sciencedb.j00001.01525."
  },
  "pagination": {
    "start_page": null,
    "end_page": null,
    "article_number": null
  }
}
```

## 约束

- `topic.enabled=true` 时 `topic.name` 必填。
- `topic.enabled=false` 时 `topic.name` 必须为空或省略。
- `classification` 必填。
- `running_title` 必填，用于页眉短标题，通常为数据年份范围。
- DOI 以 `10.` 开头并包含 `/`；保存时移除 `https://doi.org/` 前缀。
- `dataset_dois` 至少一项，去重后保持原顺序。
- 确切日期使用 `YYYY-MM-DD`。
- 用户不能确定月、日时，允许使用 `YYYY-**-**`，并原样写入稿件。
- 只有相关日期均为确切日期时才检查日期先后顺序。
- 数据通信作者姓名和邮箱必填。
- 中英文信息表存在不同邮箱时，将错误或旧邮箱写入 `email_aliases`，构建时统一替换为确认邮箱。
- 论文引用格式和数据引用格式必填；不得沿用模板中的其他文章引用。
- 卷期由网络出版日期计算，不要求用户输入。

## 自动字段

假设出版年份为 `Y`、月份为 `M`：

```text
volume = 11 + (Y - 2026)
issue  = floor((M - 1) / 3) + 1
```

不得允许卷号小于 1。网络出版日期为 `YYYY-**-**` 时只计算卷号，
期号返回空值；不得根据未知月份猜测期号。
