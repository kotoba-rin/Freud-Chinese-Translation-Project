---
name: maintain-freud-knowledge-base
description: 检索和维护弗洛伊德全集汉译项目的知识卡与全卷注释。用于按术语、书名、卷篇或段号查原译文，核实典故、经文、转引与阅读史，判断译注是否入库，建卡、补卡、校验互链，以及同步手编目录、标签索引、离线检索页和 mdBook 阅读版。单纯翻译不触发入库。
---

# 弗洛伊德知识库检索与维护

| 请求 | 处理范围 |
| --- | --- |
| 查词、查卡、查注、找出处、追踪概念或核实判断 | 只读。先回答问题，再给篇名、GW 印刷页、段号、必要原句和证据边界。 |
| “这条译注要入库吗” | 只读。说明留在原注、补旧卡、新建或暂缓的理由。 |
| 新建或更新知识卡 | 查重、核实后写指定卡及必要的互链，核对阅读顺序、索引和检索页。 |
| 只改别名、标签、链接或排版 | 限定字段。保留正文、来源、核实状态和日期，说明受影响的生成物。 |
| 盘点、校验、修复、合并或改名 | 盘点和校验只报告。按授权修复，合并、改名和删除只在相应请求内执行。 |
| 同步检索页、检查阅读版或发布 | 按[同步与阅读版](references/reader.md)区分本地文件、Git 快照、构建和线上结果。 |

## 找到证据

在仓库根目录运行。项目使用 Python 3.9 以上，解析知识卡 YAML 需要 PyYAML。先看 `知识库/README.md` 的导读和核对说明。没有卡片或译稿时仍可查现有原文，查询不创建文件。

```bash
kb=.agents/skills/maintain-freud-knowledge-base/scripts/freud_kb.py
tr_tool=.agents/skills/translate-freud-texts/scripts/freud_text.py
python3 -B "$kb" search --query Verneinung --query 否定 --scope all --limit 5
python3 -B "$kb" notes --title 释梦 --kind 编号原注 --volume II-III --limit 3
python3 -B "$kb" notes --segment freud-12-07-0098
python3 -B "$kb" search --segment freud-12-07-0098
python3 -B "$tr_tool" show freud-12-07-0098 --context 1
```

- `notes` 查 `知识库/检索.html` 的注释快照，能按题名、类型、卷次、引注处和续段检索。只需标准库及项目脚本。快照可能落后于正在编辑的原译稿。
- `search` 查磁盘上的卡片和语料。用别名、异体拼写、病例化名和完整段号查重。打开候选卡全文，用 `show` 复核原段、引注处和上下文。按[检索与证据](references/evidence.md)辨别作者、患者、转引者、原注、编译者说明和后补对读资料。
- 未命中、材料缺失、段号映射异常和证据不足分别说明。限定资料范围时遵守该范围，外部旁证注明题名、语种、版本、定位和支持范围。

## 写入与验收

先读[卡片规范](references/card-spec.md)，核对工作区和既有差异，保留改前内容。知识卡写在 `知识库/`。原译段下方的回链由 mdBook 生成，勿手写进原文、译稿、词表或校勘记录。

```bash
git -c core.quotePath=false status --short
python3 -B "$kb" check
python3 -B "$kb" index --check
python3 -B 知识库/生成检索页.py --check
```

1. 以正编、补遗或附录的可核原段为来源。每行一个原段，外部对读单列。译文只关联已核过的同段实译。只补互链的一端保留原核实日期。
2. 复查改动卡及回链两端，再复跑全库检查。按[同步与阅读版](references/reader.md)处理手编表、自动索引和检索页。改动所引原译段、图版或全书注释时，也检查检索页是否过期。
3. 报告实际写入、验证范围和待核项。补遗原文初稿与译文同收于仓库。核对影印时，按各篇底本说明和段内链接区分手稿、原刊与其他印本，注明节录范围和待校订处。提交、推送和发布依用户要求执行。
