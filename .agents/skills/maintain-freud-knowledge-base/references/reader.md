# 同步知识库与阅读版

## 从知识卡到检索页

在仓库根目录操作。查看 `git -c core.quotePath=false status --short` 和相关文件差异。生成器会读取整个工作区的知识卡、引文和注释，注意区分本轮内容与并行编辑。

1. **阅读顺序**　`知识库/README.md` 的索引标记前有“按问题连读”“典故、引文与阅读”等手编主题表。按内容选组，用 `[短题](完整文件名.md)`，空格写成 `%20`。同一卡出现多次时，检索页和 mdBook 采用第一处主题，未编排的卡归“其他”。改名或移除卡片时一并检查这些链接。
2. **标签索引**　先按[卡片规范](card-spec.md)检查来源及双向链接。查看 `index --check` 的差异。确需同步且属于请求范围时才用 `index --write` 更新标记区，再运行 `index --check`。手编表须单独维护。
3. **离线检索页**　修改知识卡、知识库首页、所引原译段或图版、全卷注释、相关篇首说明或生成脚本后，运行下列只读检查。确认需要更新时再生成。请勿直接改写 HTML 内嵌数据。

```bash
python3 -B 知识库/生成检索页.py --check
```

```bash
python3 -B 知识库/生成检索页.py
python3 -B 知识库/生成检索页.py --check
```

全库核验及重新生成需要 Git 跟踪的原译稿和图版、知识卡与 PyYAML。补遗原文初稿已随仓库提供，生成时无需另备影印件。可用 `freud_kb.py notes` 查已导出注释。mdBook 核对知识卡和首页的指纹，原译文与注释内容是否同步仍靠生成器的 `--check` 判断。

## 检查公开阅读版

在需要验证阅读版时，按项目 `CONTRIBUTING.md` 的版本要求准备 Python、Node.js 和 mdBook。构建脚本按 `git ls-files` 选取文件并重建 `build/`，mdBook 重建 `book/`。先确认待验证版本。下面用独立临时目录复现当前 Git 索引，保留原工作区的生成物。

```bash
(
  set -e
  preview=$(mktemp -d)
  echo "$preview"
  git checkout-index --all --prefix="$preview/"
  module=frontend/kotoba-rin-front
  git submodule sync -- "$module"
  git submodule update --init --checkout -- "$module"
  source_module="$(git rev-parse --show-toplevel)/$module"
  pin=$(git rev-parse ":$module")
  gitlink=$(git ls-files --stage -- "$module")
  cd "$preview"
  git init -q
  git add -- .
  printf '%s\n' "$gitlink" | git update-index --index-info
  # checkout-index 不展开子模块。仅从已初始化的本地子模块检出锁定的 Git 对象。
  git clone -q --no-checkout --no-hardlinks "$source_module" "$module"
  git -C "$module" checkout -q --detach "$pin"
  python3 -B frontend/build.py
  python3 -B -m unittest discover -s .github/tests
  python3 -B .github/scripts/build_book.py
  python3 -B frontend/build.py --check
  for script in theme/*.js; do node --check "$script"; done
  MDBOOK_OUTPUT__HTML__SITE_URL=/freud-gw/ mdbook build
  python3 -B .github/scripts/prepare_print.py
  node .github/tests/test_navigation.js
  python3 -B .github/scripts/check_book.py
)
```

未暂存的修改不在这个预览里。要预览它们，在临时副本建 Git 索引前仅复制本轮变更并反映删除项。不要复制本地补遗原件、扫描件、缓存或其他私有材料。GitHub Pages 使用 `book.toml` 默认站点路径，检查该路径时直接运行 `mdbook build`。

- 从首页和侧栏进入知识库，按主题打开一张目标卡。用别名与完整段号查导航，分别跳到原文、译稿及“相关知识卡”。同一续注的多个段号可以共用一组回链。
- “展开引文对读”进入检索页，核实引文、图版、对读资料和关联阅读。补遗知识卡与原注均可跳转到原文初稿和译稿。核对原注时，另查引注处与注释共用段号时的具体落点，例如 `freud-nb-13-0001` 的栏目注。
- 涉及注释时再从 `知识库/检索.html#注释` 按题名、类型和卷次筛选，核对续段、引注处和篇首说明的实际跳转。静态链接检查不能覆盖所有动态注释按钮。
- 用户要求提交或发布时，逐项核对知识卡、首页、检索页及其他本轮文件。检查暂存差异与 Markdown 链接，核对指定远端的提交号。涉及上线时再查对应构建的版本和结果，实测公开入口 [阅读版知识库](https://kotoba-rin.com/freud-gw/知识库/index.html) 与 [全部注释](https://kotoba-rin.com/freud-gw/知识库/检索.html#注释)。
