# 电离层与短波通信论文速递

[浏览论文](https://jedilafid.github.io/Arxiv-tracker/) · [历史日报](https://jedilafid.github.io/Arxiv-tracker/history.html) · [每日运行](https://github.com/jedilafid/Arxiv-tracker/actions/workflows/digest.yml)

每天北京时间 08:07 计划运行。GitHub Actions 可能延迟启动。工作流使用 Ubuntu 24.04、Python 3.11 和 Python 标准库，从 arXiv OAI-PMH 获取带版本信息的公开元数据。六个专题共用一次分页检索，各自独立匹配，同一篇论文可归入多个专题。

## 文献目录

- [覆盖日期及数量](data/index.json)中的 through 是已检索的 UTC 元数据日期。每日回看此前两天，按 arXiv 编号合并版本。首次提交和最新修订时间分别保存在 published 和 updated 中。
- [近七天](data/feeds/last_7_days.json)和[近三十天](data/feeds/last_30_days.json)按首次提交时间计算。[最近更新](data/feeds/latest.json)列出修订时间最新的 100 篇。[本周推荐](data/feeds/recommended.json)按每日推荐规则从近七天论文中精选。
- [月度记录](data/papers)按首次提交月份分组，每行一条 JSON 记录。[专题目录](data/topics)涵盖短波传播、天波 MIMO、极区电离层、电离层参数预测、科学机器学习、预测与数据融合。
- [筛选规则](tracker/pipeline.py)根据题名和摘要分级。S 级优先推荐，A 级按相关性补充，B 级供检索。每日最多 10 篇，通用预测和科学机器学习各最多 2 篇。无新增推荐时不发邮件。摘要与资源链接供初筛，论文结论以原文为准。

## 数据资源

[数据目录](https://jedilafid.github.io/Arxiv-tracker/datasets.html)提供关键词检索和开放状态筛选。[完整记录](data/datasets/index.json)按数据集版本系列归并，[近期动态](data/feeds/datasets.json)保留近 30 天的收录与访问变化。首次检索覆盖 DataCite 近 90 天更新的相关数据集，并补充了极区和测高仪参考数据。每天按更新日期回查三天。

每天最多轮查 16 项 Zenodo 记录，优先未检查和检查时间最早的记录。开放标记需要仓库声明开放且列有文件。每天另核查最多 8 项 ScienceDB 数据的公开或保护期状态，优先检查处于保护期的记录。其他平台的记录保留 DOI 和许可信息，实际访问条件以原站为准。目录不保存观测文件。每封论文邮件最多附四项近七天符合要求的开放数据动态。历史初始化不发信。没有待发论文时，可在数据目录和研究周报中查看更新。

## 运行与维护

邮件为可选功能。未配置完整时，每日检索和网站归档照常运行，已有待发邮件保留，暂停新增邮件。填写配置后，定时任务每次发送最早的一期。手动运行时，`archive` 仅归档并在启用邮件时更新队列，`send_pending` 补发一期，`daily` 执行检索和发送。代码推送仅预览发送状态。若 SMTP 已接收邮件而发送状态未保存，请先核对收件情况再补发。

连续两次定时失败时，工作流会在 Actions 运行摘要中提供日志链接并标注警告。若仓库已启用 Issues，还会在没有同名未关闭提醒时创建一条议题。

在 GitHub Actions 中配置 EMAIL_TO、SMTP_PASS 以及 SMTP_USER 或 EMAIL_SENDER。发件人和登录账号相同时只需填写其中一个，授权码仅放入 Secrets。使用 163 邮箱 SSL 465 端口。可选的 OPENAI_COMPAT_API_KEY 用于 SiliconFlow 中文摘要。未配置或调用失败时保留英文原文摘要。网站内容和文献文件为公开数据。

本地运行测试使用 `python -m unittest discover -s tracker -t . -v`。执行 `python -m tracker.digest daily` 更新本地归档。独立命令行工具 `arxiv_tracker` 使用 [config.yaml](config.yaml)，定时任务使用 [tracker](tracker/)。

原项目来自 [colorfulandcjy0806/Arxiv-tracker](https://github.com/colorfulandcjy0806/Arxiv-tracker)，采用 [MIT 许可](LICENSE)。
