# 检索与证据

## 从线索查到原句

```bash
kb=.agents/skills/maintain-freud-knowledge-base/scripts/freud_kb.py
tr_tool=.agents/skills/translate-freud-texts/scripts/freud_text.py
python3 -B "$kb" search --query 'das Unheimliche' --query '诡异' --scope cards
python3 -B "$kb" search --query 'Unbewußte' --query 'Unbewusste' --scope all --limit 8
python3 -B "$kb" search --card '知识库/否定与压抑.md' --depth 1
python3 -B "$kb" search --segment freud-12-07-0098
python3 -B "$tr_tool" show freud-12-07-0098 --context 1
```

- `--query` 在卡片外默认搜索 `texts/` 的原段及已存在的同段译稿。多个词取并集，按 Unicode 规范化和大小写折叠做子串匹配。`--scope cards` 只查卡，`supplement` 或 `appendices` 另查对应材料，`all` 查全部。篇名与成文年另查 `texts/README.md`。词形变化、合成词、异体拼写及中译名需换词再查。
- `--tag` 匹配整项，`--card` 按完整标题、文件名主干或路径。`--depth 0` 不扩展卡片，1 或 2 沿任一方向的卡片链接找邻卡。邻卡和相关标签只提供线索，回链需看双方 `## 关联`。`cards`、`segments` 分别给出总命中、是否截断、已返回项，原译文命中分列。若 `unreadable_cards` 或 `unreadable_drafts` 非空，退出码为 1。仍可查看已找到的原段，未读到的文件单独核查。
- `--segment` 返回精确段及直接引用它的卡。旧锚点会同时给出 `requested` 与现段 `id`，新卡使用现段。`source_link` 为可复制的原段链接。`translation_link` 为空时查明是缺稿、未译还是映射不符。检索摘录可能含注释和图题，证据核验回到整段。`show` 中 `role` 区分所查段、引注和上下文，邻段按 `gw-order` 排列。
- 例如 `freud-12-07-0098` 是续注，回读 `0097` 和引注处 `0048`。只有论证确实依赖其中几段才分别引用。`freud-14-02-0001` 报告患者的原话和分析者的解释，`0003` 另有限定接受和压抑的论述。判断写的是谁的哪句话，不能用同篇中的一个段号支撑所有判断。

## 辨别底本与旁证

| 材料 | 可支持的判断 | 复核要点 |
| --- | --- | --- |
| `texts/*/original/` | GW 该段的文字、上下文、页内引注及书中位置 | 看篇首 `gw-scan` 和 `source-language`、段内语种覆盖、原注及 `gw-pages`。用项目 `README.md` 的分卷表确定印次。Ⅱ–Ⅲ 合刊对应 `02`。 |
| `appendices/` | 编者说明、编排原则、出版和翻译线索 | `gw-ed-` 是编者序，`gw-bib-` 是书目。核对所列作品和语种，书目的文字不能归给弗洛伊德。 |
| `supplement/` | 本地手稿、原刊或印本初稿所录的文字 | 先读补遗目录和篇首 `witness-pdf`，按 `↗` 定位见证，注明节选与疑读。`gw-pages: pending` 时不写 1987 年版具体页码。 |
| 同篇译稿、笔记、词表 | 本项目的翻译选择、待核说法和解读 | 看实文、译注、语境与核实日期。术语定译本身不能证明一个理论结论。 |

- 文字或注号有疑问时先看分卷印刷页。篇首 Imago 对照页可能是另一印次。OCR 层和同图的再次识别只算同一份底本。Staferla 合订本用于比对异读及追溯旧段号。引用 GW 保留实际印刷页，不能套用扫描序号或其他版本页码。
- 说明演变时分别查写作年、初刊、修订、后加注和 GW 所在卷的印次。不可仅凭卷号断定概念先后。跨语种材料区分原稿、GW 刊本、他译和转引，注明作者或译者身份存疑之处。
- 需要外部核实时按问题查原刊、权威校勘本、档案或专业研究，历史语义查德语历史词典。与拉康比较时各回到相应原文，并注明解释年代。按用户限定的资料范围执行，搜索摘要和链接可达性都不足以核实事实。
