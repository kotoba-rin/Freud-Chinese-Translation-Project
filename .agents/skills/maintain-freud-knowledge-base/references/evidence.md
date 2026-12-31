# 检索与证据

## 从线索查到原句

```bash
kb=.agents/skills/maintain-freud-knowledge-base/scripts/freud_kb.py
tr_tool=.agents/skills/translate-freud-texts/scripts/freud_text.py
python3 -B "$kb" search --query 'das Unheimliche' --query '诡异' --scope cards
python3 -B "$kb" search --query 'Unbewußte' --query 'Unbewusste' --scope all --limit 8
python3 -B "$kb" search --card '知识库/否定怎样让人知悉被压抑物.md' --depth 1
python3 -B "$kb" search --tag '领域/阅读史' --limit 5
python3 -B "$kb" search --segment freud-12-07-0098
python3 -B "$tr_tool" show freud-12-07-0098 --context 1
```

- `--query` 在卡片外默认搜索 `texts/` 的原段及已存在的同段译稿。多个词取并集，按 Unicode 规范化和大小写折叠做子串匹配。`--scope cards` 只查卡，`supplement` 或 `appendices` 另查对应材料，`all` 查全部。篇名与成文年另查 `texts/README.md`。词形变化、合成词、异体拼写及中译名需换词再查。
- `--tag` 匹配整项，`--card` 按完整标题、文件名主干或路径。`--depth 0` 不扩展卡片，1 或 2 沿任一方向的卡片链接找邻卡。邻卡和相关标签只提供线索，回链需看双方 `## 关联`。`cards`、`segments` 分别给出总命中、是否截断、已返回项，原译文命中分列。若 `unreadable_cards` 或 `unreadable_drafts` 非空，退出码为 1。仍可查看已找到的原段，未读到的文件单独核查。
- `--segment` 返回精确段及直接引用它的卡。旧锚点会同时给出 `requested` 与现段 `id`，新卡使用现段。`source_link` 为可复制的原段链接。`translation_link` 为空时查明是缺稿、未译还是映射不符。检索摘录可能含注释和图题，证据核验回到整段。`show` 中 `role` 区分所查段、引注和上下文，邻段按 `gw-order` 排列。
- 例如 `freud-12-07-0098` 是续注，回读 `0097` 和引注处 `0048`。只有论证确实依赖其中几段才分别引用。`freud-14-02-0001` 报告患者的原话和分析者的解释，`0003` 另有限定接受和压抑的论述。判断写的是谁的哪句话，不能用同篇中的一个段号支撑所有判断。

## 查全卷注释

```bash
python3 -B "$kb" notes --title '《释梦》' --volume II-III --kind 编号原注 --query Traumdeutung
python3 -B "$kb" notes --segment freud-12-07-0098
python3 -B "$kb" notes --segment freud-12-07-0048
python3 -B "$kb" notes --kind 项目编者注 --limit 2
python3 -B "$kb" notes --volume Nachtragsband --limit 2
```

- `notes` 只读已导出的注释。浏览器可打开 `知识库/检索.html#注释`。命令行各筛选条件取交集，重复 `--query` 任一词命中即可。用 `--title` 精确筛选注释中文文本书名号内的题名，可带《》。题名可能指书、篇章或刊物。只知道片段或要查载注的篇名时用 `--query`。
- `notes_read` 是快照注释数，`notes.total` 是命中数。若 `truncated` 为真，调大 `--limit` 或缩小范围再做清单。空结果只表示快照未命中。未收录的正文和最新改动另用 `search` 查。
- `ids` 保留注首及续段，`anchor` 指向引注处，可为篇题锚点。查段号时看 `matched_at`，补遗中正文和注释可能共用段号。篇首说明的 `ids` 可为空，按 `work` 和 `location` 回读相应篇首。原文篇首的项目编者注仍属项目说明。`cards` 列出直接引用注段的卡片。
- 注号按篇排列，跨段原注合并显示。取证时按实际段号逐段复核 `gw-pages`，不要把整条注的页码笼统套给其中一句。长注可分别对注首、续段和引注处用 `show 段号 --context 0` 核读，避免输出截断。补遗原注可检索原文与译文。共用正文段号的注释另有 `inline` 锚点，按该锚点直达注释。

## 典故、经文和阅读史

1. 先问谁在说话，按引注正文、注首和续段、篇末书目回查。记录直接引语、转述、再转引、病人联想和编辑补注各由谁提供，保留反讽、否定和推测。注明原文写明的出处与维护者另外定位的出处。
2. 区分亲自读过、持有或收到书、听人转述、建议参阅、书目收录和写作时受其影响。核实写作、收到、读到及后加注的先后。例如 `freud-02-01-1613` 明说手稿完成后才收到施通普夫的书。单凭该注不能断定写作时受其影响。
3. 例如《释梦》`freud-02-01-0230` 引出希尔德布兰特，`0232` 借他的论述引经文，`2179` 给出书目信息。可对读《约翰一书》3 章 15 节与《马太福音》15 章 19 节。项目用 1912 年版路德译本定位德文经文，弗洛伊德实际使用的版本须另有证据。诗行、戏剧场次、神话异本同样区分引者文本与后补定位。

## 辨别底本与旁证

| 材料 | 可支持的判断 | 复核要点 |
| --- | --- | --- |
| `texts/*/original/` | GW 该段的文字、上下文、页内引注及书中位置 | 看篇首 `gw-scan` 和 `source-language`、段内语种覆盖、原注及 `gw-pages`。用项目 `README.md` 的分卷表确定印次。Ⅱ–Ⅲ 合刊对应 `02`。 |
| `appendices/` | 编者说明、编排原则、出版和翻译线索 | `gw-ed-` 是编者序，`gw-bib-` 是书目。核对所列作品和语种，书目的文字不能归给弗洛伊德。 |
| `supplement/` | 据手稿、原刊或其他印本转录的待校订初稿 | 先读补遗目录和篇首底本说明，按 `↗` 查看公开影像。本地可按 `witness-pdf` 核对影印件。注明节选与疑读，`gw-pages: pending` 时不写 1987 年版具体页码。 |
| 同篇译稿、笔记、词表 | 本项目的翻译选择、待核说法和解读 | 看实文、译注、语境与核实日期。术语定译本身不能证明一个理论结论。 |

- 文字或注号有疑问时先看分卷印刷页。篇首 Imago 对照页可能是另一印次。OCR 层和同图的再次识别只算同一份底本。Staferla 合订本用于比对异读及追溯旧段号。引用 GW 保留实际印刷页，不能套用扫描序号或其他版本页码。
- 说明演变时分别查写作年、初刊、修订、后加注和 GW 所在卷的印次。不可仅凭卷号断定概念先后。跨语种材料区分原稿、GW 刊本、他译和转引，注明作者或译者身份存疑之处。
- 需要外部核实时按问题查原刊、权威校勘本、档案或专业研究，历史语义查德语历史词典。与拉康比较时各回到相应原文，并注明解释年代。按用户限定的资料范围执行，搜索摘要和链接可达性都不足以核实事实。
