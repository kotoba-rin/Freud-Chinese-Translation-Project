# 贡献指南

[项目首页](README.md) · [作品目录](texts/README.md) · [文本出处](README.md#gw-sources) · [德语文本校对参考](README.md#gw-collation) · [卷首与附录](appendices/README.md)

目前欢迎核对原文、分段、页码、脚注和书目。请保留原书的语言、历史拼写、标点和引文。暂不提交中文译文。

## 找到要改的文本

| 位置 | 内容 |
| --- | --- |
| `texts/两位卷号_GW-罗马卷号_年代/original/` | 每篇一份原文，按 `两位卷内序号-篇名-年份.md` 命名 |
| `texts/README.md` | 按 GW 分卷目录排列的序号、篇名、年份和印刷页码 |
| `supplement/19_GW-Nachtragsband_1885-1938/original/` | [补遗卷](supplement/README.md)的原文转录初稿，与同卷 `translation/` 下的译稿同名 |
| `appendices/` | 编者序、索引题注与阅读说明 |
| `appendices/bibliography/` | 各卷的 Bibliographische Anmerkung |

先从目录进入作品，打开 Markdown 源码，用段号定位。篇首的“项目编者注”交代部分作品的版本和语种，原书的编者说明及脚注另有标记。新的校勘意见请写在 Issue 或 Pull Request 中，避免夹入原文。

## 原文与分段

以 [*Das Unheimliche*，GW XII, 229–230](texts/12_GW-XII_1917-1920/original/07-Das-Unheimliche-1919.md#freud-12-07-0003) 为例，该段的标记如下。

```md
<!-- id: freud-12-07-0003 -->

<!-- gw-pages: 229,230 -->
<!-- gw-status: read -->
<!-- gw-order: 3 -->
<!-- gw-type: body -->
```

- 每个自然段只写一条 `<!-- id: … -->` 隐藏注释，原文、译文的段号相同。仅改错字时保留原有段号。不要再写同名空 HTML 锚点或 Obsidian 块标识。
- LCTPlugin 在本地按隐藏段号定位。mdBook 构建时在段落外层生成网页锚点，原注续段的锚点生成在续段开头。合段后如需保留一个历史段号，在原位置写 `<!-- gw-alias: freud-01-05-0958 -->` 形式的别名。篇名、图版和注号等另有用途的锚点继续保留。
- `gw-pages` 只按阅读顺序列出 GW 原书的印刷页码。正文、图题、校记和目录均不标注分卷扫描或合订本的页序。翻页处的续段不另起 ID。
- `gw-order` 表示篇内顺序。段号末尾的数字可能不连续。拆分或合并段落时，说明原段号与新段的对应关系，保留仍在使用的锚点，避免给后文整体重编号。
- `gw-type` 的 `body`、`heading`、`note` 分别标记正文、标题和原注。每条原注独立成一个引用块，按引标顺序排在所属段落或标题下方。保留各段的 ID、原页注号记录、关联标记、公式分隔符及图题位置。

## 注释和笔记

原注按每篇首次引用的先后从 1 连编。篇名上的原注也计入。换段、换节、换页都不重置。多次引向同一注时沿用同号，注释只在第一次引用的段落下方列一次。引文中提到的其他书籍的注号照录。

- 原文用可点击的上标和注首数字，中文用 `[注1]`、`[注2]` 等。两边的编号与段落位置一致。正文引标指向原注，注首的编号链接回正文。底本中的转页提示沿用原注号。
- 一条注释只在开头标一次号。跨页时接排，注内换段用单独一行 `>`，不加换页箭头或“续”字。续段的段号和 `gw-note-head` 等标记也写在同一引用块内，元数据后直接接续段文字。
- `gw-note-number` 记录篇内编号，`gw-note-print` 按“正文引标 / 注首”保留底本写法。缺印的一端用 `–` 表示。校勘时结合 `gw-pages` 查印本。
- 译者补充在正文写 `[注]`，段后用 `> [注]` 按次序配对。原注与译注按引标首次出现的顺序混排。原注本身带有译注时，先排完这条原注及其译注，再接正文下一条注释。个人笔记另起引用组，首行写 `> <!-- 笔记 -->`，与注释之间留一空行。译者补充和个人笔记都不占用原注编号。

下面只示意译文的可见文字，实际文件保留段号、注释归属和往返链接。

```markdown
正文[注1]，中间有译者补充[注]，末尾又有一条原注[注2]。

> 注1 原书注释的译文。
>
> 这条注释的第二段。

> [注] 译者的补充说明。

> 注2 第二条原书注释的译文。

> <!-- 笔记 -->
> 个人阅读笔记。
```

## 如何核对德文原文

核对补遗卷时，先读篇首的「底本与校订」，再点击段后的 ↗ 查相应手稿或印本。目录起页仅供检索。未与 1987 年版正文核对的段落保留 `gw-pages: pending`，原稿保留 `text-status: original-unverified`。提出勘误时，请注明所据版本、页码或图号和 `freud-nb-` 段号。

正卷按以下步骤核对。

1. **查明底本。** 根据篇首的 `gw-volume` 和段落的 `gw-pages`，在[分卷表](README.md#gw-sources)查出版社、印次和下载链接。篇首 `gw-scan` 记录所据文件。例如 `GW-07-Imago.pdf` 表示据 Imago 1941 年本补录的两篇前言。
2. **核对印刷页。** 先看上下文、缩进、行末断词和翻页处的接续。遇到缺墨、变音点或 `ß` 等字形疑问，先和同页同一字体的字母比较，再对读篇首 Imago 链接所指的印本。OCR 和 Staferla 合订本可用来查找同一句话，改字前请查看页图。
3. **区分异文与误录。** 底本读法清楚时保留原印。其他印次、德文原刊、单行本或《文集》*Gesammelte Schriften*（GS）有不同读法时，分别给出版本和印刷页。若仍难辨认，保留现读，注明待核的字形或标点。参见[异文和补字实例](README.md#gw-collation)及[校勘记录](README.md#gw-review)。
4. **检查原注。** 核对正文上标紧挨的词、标点、篇内连续编号及原页注号记录。遇到跨页脚注，核实续段与注首在同一引用块内。改动后在预览中从正文跳到原注，再从原注返回。

## 提交勘误

小问题可直接提交 Issue。若能确定改法，请从 `main` 新建分支，每个 Pull Request 集中处理一篇或一组相关问题。说明中可使用以下格式。

```text
篇名与 GW 卷页
段号或原注锚点
原读与拟改读法
分卷底本的出版社、版次或年份及印刷页
参校本的题名、年份、页码、页图链接和判断理由
涉及的分段、引注或页码变化
```

提交前检查差异，确认目录能打开、段号不重复、页码和注释可对应。篇内图版和卷首肖像用 Markdown 相对路径引用仓库内的图片，保留图题和 GW 卷页。新增或替换图片时，检查 Git 是否列出对应附件，并把图片与引用它的文本一同提交。

扫描本、旧裁图、校勘用图、识别结果、校验表、本地校勘脚本和个人配置留在本地。

请确认你有权提交所写的内容，并阅读[许可与版权说明](NOTICE.md)。

## 构建在线阅读版

准备好 Python 3.9 或更高版本、Node.js 20 或更高版本和 [mdBook 0.5.2](https://github.com/rust-lang/mdBook/releases/tag/v0.5.2)，从 Git 仓库根目录运行以下命令。

```sh
git submodule sync -- frontend/kotoba-rin-front
git submodule update --init --checkout -- frontend/kotoba-rin-front
python3 frontend/build.py
python3 -m unittest discover -s .github/tests
python3 .github/scripts/build_book.py
mdbook build
python3 .github/scripts/prepare_print.py
node .github/tests/test_navigation.js
python3 .github/scripts/check_book.py
python3 -m http.server 8000 --bind 127.0.0.1 --directory book
```

首次构建需要锁定版本的子模块源码，初始化后可离线重建。完整打包还需要父仓库索引来选择公开文稿。详见下方「维护共享阅读前端」。

打开 `http://127.0.0.1:8000/` 预览。按 `/` 搜索篇名、卷次或完整段号，例如“诡异”、`GW XII 第 7 篇`、`freud-12-07-0003` 或 `freud-nb-01-0002`。正卷和补遗卷从译稿进入时默认逐段显示双语，从原文进入时默认显示原文。可逐段折叠原文，也可在「设置」中切换整篇的原文、译文、注释和笔记。在「工具」中点击「分享」可选择段落生成分享图。

构建只读取 Git 已跟踪的文稿和图版，新文件需先加入 Git 索引。请直接编辑源文件，`build/` 和 `book/` 会在构建时重建。`prepare_print.py` 在每次 `mdbook build` 后合并打印版中同一篇目的原文和译文入口，让每篇只出现一次。

### 拉康研讨班引用

每个弗洛伊德段号下，同一卷同一课只列首次关联的拉康译段。不同课次可以引用相同段号，同一课也可以分别引用同篇作品的不同段号。

Obsidian 桌面版的两个项目库都启用 LCTPlugin 后，点击研讨班的参读书名可直达本库双语阅读中的对应段落。在原文或译文的阅读视图、双语视图中，点击“拉康研讨班引用”里的卷次返回研讨班。也可点击“段号定位”输入完整段号。两个库保留项目目录名 `Freud-Chinese-Translation-Project` 和 `Lacan-Chinese-Translation-Project`。

拉康中文开放翻译计划根据研讨班译稿里的参读链接生成 `references/lacan.json`，随本项目保存。调整对应关系时，在拉康项目修改参读链接并运行 `python3 scripts/check_freud_links.py --sources-only --write-backlinks`。构建时若有该文件，译文与原文页面会在相应段落下列出引用的卷次、课次、段号和主题。原注续段的引用列在整条原注下方，另标出对应的弗洛伊德段号。超过三条时点开列表查看。打印版和检索索引不收录这些列表。

链接沿用当前站点域名，从站点根路径 `/seminars/` 进入研讨班课文。单独预览本书时可以核对链接地址，实际跳转需要同一站点同时提供研讨班阅读版。`check_book.py` 对照索引检查每条链接的地址和所在段落。

向 `main` 提交 Pull Request 时，GitHub Actions 构建全书并检查双语对齐、目录检索、站内链接、段落锚点、图片和打印版。推送到 `main` 或在该分支手动运行 `mdBook` 工作流，检查通过后会将 `book/` 发布到 GitHub Pages。

### 维护共享阅读前端

本书通过 Git 子模块 `frontend/kotoba-rin-front` 锁定共享主题的版本。相对地址 `../kotoba-rin-front.git` 让 GitLab 检出使用同组的 GitLab 仓库，GitHub 检出使用同一组织的 GitHub 仓库。Git 根据当前分支的上游远端解析地址，没有上游或处于分离头指针状态时通常使用 `origin`。同时配置两个远端时，推送目标不影响本地解析。

首次检出、切换父仓库版本或变更上游后，先同步已有子模块的地址，再检出锁定版本。只有本地缺少对应提交时才需要下载。

```sh
git submodule sync -- frontend/kotoba-rin-front
git submodule update --init --checkout -- frontend/kotoba-rin-front
python3 frontend/build.py
python3 frontend/build.py --check
```

常规 Python 构建和 mdBook 预处理器都会核对父仓索引中的 gitlink 与子模块的实际版本，使用锁定的源码和本书的 `frontend/` 适配生成 `theme/` 中标有 Generated 的文件。Git 忽略这些文件。修改适配后可单独运行 `python3 frontend/build.py`，再用 `--check` 只读检查。单独运行读取主题文件的预览工具前，也请先生成主题。

更新公共代码时先将同一提交推送到共享仓库的 GitLab 和 GitHub，再把子模块检出到该提交。用 `git add -- frontend/kotoba-rin-front` 记录新版本，重新生成并测试。只提交版本指针和必要的适配修改，不提交生成的主题。不要运行子模块内的旧版 `sync.py`。

GitHub Actions 从 GitHub 检出前端，Jenkins 从 GitLab 检出。两者都按父仓库锁定的提交构建。已初始化的子模块支持离线重建。缺少源码、版本不符或子模块内有未提交的受跟踪修改时，构建会停止。Git 源码归档缺少子模块和索引，请使用 Git 检出构建。打包完成的 `book/` 可独立部署。

本书的卷次、段号范围、索引排序与二维码短链接在 `frontend/nav/`，首页、GW 印刷页码、语种和原注回链在 `frontend/reader/`，双语开关与分享内容在 `frontend/toggle/`。本地公式库、高亮和复制脚本仍由 `reader_assets.py` 校验。旧命令 `python3 .github/scripts/sync_ebook.py` 现转交完整主题装配器，`--check` 检查主题成品与校验清单，不再读取拉康项目。

`frontend/ebook/` 处理 MathJax 4 和知识卡、研讨班引用列表。离开正文时，`freudCardReturn` 记录当前历史条目的段内位置及链接。后退时恢复原链接，必要时重新展开相应引用列表。共用阅读器负责分页、跨标签页续读及清除进度后延迟排版的保护。屏幕页码和 GW 印刷页码分别显示。

重新构建并启动上述预览服务后，若本机已安装 Playwright 和 Chromium，可另开终端运行 `node .github/tests/test_ebook.js http://127.0.0.1:8000/`，检查跨模式续读、知识卡往返与来源链接、更新页面、清除进度、翻页、注释定位、原文入口和补遗卷。

安装了 Playwright 的 WebKit 后，可运行 `node .github/tests/test_ebook.js http://127.0.0.1:8000/ --webkit-cards` 单独检查知识卡导航。触屏用例在《诡异》第 16、17 段打开同一张卡片，缩小视口后返回正文，并模拟浏览器从往返缓存恢复页面。

## 文库项目元数据

根目录的 `lctp-project.json` 维护本库的显示名、语言、卷名、可选篇名与分组、术语表路径和公开同步地址。保留稳定的项目编号、目录名和文件名。调整卷目时一并核对原译文配对。知识卡标题、标签、别名和摘录仍由文库快照从原文件提取。

提交到 `main` 后，流水线在同步正文时核对当前 `main` 快照，更新[共享目录](https://kotoba-rin.com/wp-json/lctp/v1/catalog)中的本项目，并回读验证。其他项目和跨库关联由共享目录保留。

### 弗洛伊德术语表

先在相应卷的 `glossary.md` 编辑词条，例证指向原译文同一段号。篇首题名没有段号，用“篇首”链接直接指向译稿。区分篇名、正文通称和同名人物。译法有分歧时，说明例句中的区别，再对读拉康项目及其他译法。详见[术语维护规则](https://github.com/kotoba-rin/Freud-Chinese-Translation-Project/blob/main/.agents/skills/translate-freud-texts/references/reading.md#维护分卷表和总表)。

```sh
python3 -B .agents/skills/translate-freud-texts/scripts/freud_glossary.py --write --require-original
```

将分卷表与生成的 Markdown、CSV 和离线 HTML 总表一起提交。发布前会核验原词、译名、例证位置及三份总表的一致性。
