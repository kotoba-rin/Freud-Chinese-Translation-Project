"""Card format and links back to canonical GW paragraphs."""
from __future__ import annotations

import datetime
import re
import sys
import unicodedata
from dataclasses import dataclass
from pathlib import Path

# Both project skills must resolve the same segments, including old inline anchors.
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "translate-freud-texts/scripts"))
from freud_corpus import PENDING, SEGMENT, nfc, relative, resolve

STATES = ("已核实", "部分准确", "需更正", "解释性延伸")
WIKI = re.compile(r"\[\[([^\[\]|\n]+)\|([^\[\]|\n]+)\]\]")
# 知识库/生成检索页.py exports these as separate comparison links.
COMPARISON = re.compile(r"- 对读 · \[([^\]\n]+)\]\((https://[^\s/)][^\s)]*)\)")
TOPIC = re.compile(r"(?:概念|人物|作品|病例|方法|版本|语言|领域)/[\w-]+(?:/[\w-]+)*")


def fold(text):
    return unicodedata.normalize("NFKC", text).casefold().strip()


def citation(work, block):
    raw = block.meta["gw-pages"]
    pages = raw.split(",")
    if raw == "pending":
        label = "补遗初稿，页码待核"
    else:
        if len(pages) > 1 and all(p.isdigit() for p in pages) and all(
                int(b) == int(a) + 1 for a, b in zip(pages, pages[1:])):
            raw = f"{pages[0]}–{pages[-1]}"
        label = f"GW {work.volume}, {raw}"
    return f"[[{work.source}#{block.id}|{label} · {block.id}]]"


def translated(work, draft, block):
    if draft:
        item = draft[1][block.id]
        if (PENDING not in item.body and item.translated_text()
                and item.anchors == block.anchors and item.meta == block.mapping()):
            return f"[[{work.translation}#{block.id}|{block.id}]]"
    return None


def read_meta(raw):
    try:
        import yaml
    except ImportError as exc:
        raise ValueError("读取知识卡需要带 PyYAML 的 Python 环境") from exc

    class Metadata(yaml.BaseLoader):
        def construct_mapping(self, node, deep=False):
            values = super().construct_mapping(node, deep)
            if len(values) != len(node.value):
                raise ValueError("重复的 YAML 字段")
            return values

    try:
        values = yaml.load(raw, Loader=Metadata)
    except yaml.YAMLError as exc:
        raise ValueError(f"YAML 解析失败 {exc}") from exc
    required = {"title", "type", "verification", "tags", "verified_at"}
    if not isinstance(values, dict) or not required.issubset(values):
        raise ValueError("缺少 title、type、verification、tags 或 verified_at")
    for k in required - {"tags"}:
        if not isinstance(values[k], str) or not values[k].strip():
            raise ValueError(f"{k} 应为非空文本")
    for k in ("tags", "aliases"):
        items = values.get(k, [])
        if not isinstance(items, list) or any(not isinstance(x, str) or not x.strip() for x in items):
            raise ValueError(f"{k} 应为字符串列表")
        if len(set(map(fold, items))) != len(items):
            raise ValueError(f"{k} 重复")
    return values


@dataclass
class Card:
    path: str
    text: str

    def __post_init__(self):
        doc = re.fullmatch(r"---\n(.*?)\n---\n(.*)", self.text, re.S)
        if not doc:
            raise ValueError("缺少 YAML 属性区")
        self.meta = read_meta(doc[1])
        self.title = self.meta["title"]
        self.tags = self.meta["tags"]
        self.aliases = self.meta.get("aliases", [])
        self.errors = []
        if self.meta["type"] != "knowledge-card" or self.meta["verification"] not in STATES:
            self.errors.append("type 或 verification 无效")
        try:
            date = datetime.date.fromisoformat(self.meta["verified_at"])
            if date > datetime.date.today():
                self.errors.append("核实日期晚于今天")
        except ValueError:
            self.errors.append("verified_at 须为有效的 YYYY-MM-DD")
        if fold(self.title) in map(fold, self.aliases):
            self.errors.append("别名与标题相同")
        if not any(TOPIC.fullmatch(tag) for tag in self.tags):
            self.errors.append("缺少主题标签")
        for tag in self.tags:
            if not TOPIC.fullmatch(tag) and not tag.startswith("GW/"):
                self.errors.append(f"无效标签 {tag}")
        if re.findall(r"^#+ .+$", doc[2], re.M) != ["## 来源", "## 关联"]:
            raise ValueError("应仅有「## 来源」和「## 关联」两节且顺序固定")
        self.body, sources, relations = re.split(r"^## (?:来源|关联)$", doc[2], flags=re.M)
        if not self.body.strip():
            self.errors.append("正文为空")
        self.sources, self.peers, self.translations = {}, {}, {}
        for line in sources.splitlines():
            if not line.strip():
                continue
            if COMPARISON.fullmatch(line.rstrip()):
                continue
            # The export assigns all text after the first ]] to one segment.
            links = WIKI.findall(line)
            if not line.startswith("- [[") or len(links) != 1 or line.count("[[") != 1:
                self.errors.append(f"每行应有一条原段来源或一条对读链接（- 对读 · [说明](https://…)） {line[:70]}")
                continue
            self.add_segment(self.sources, *links[0])
        if not self.sources:
            self.errors.append("来源缺少项目原文的精确段号")
        for line in relations.strip().splitlines():
            if not line.strip():
                continue
            link = WIKI.fullmatch(line)
            if not link:
                self.errors.append(f"关联须独占一行 {line[:70]}")
            elif link[1].startswith("知识库/"):
                path = nfc(link[1])
                if path in self.peers or path == self.path:
                    self.errors.append(f"重复或自链 {path}")
                self.peers[path] = link[2]
            else:
                self.add_segment(self.translations, link[1], link[2])

    def add_segment(self, group, target, label):
        key = target.partition("#")[2]
        if not SEGMENT.fullmatch(key) or key in group:
            self.errors.append(f"段号无效或重复 {target}")
            return
        group[key] = nfc(f"[[{target}|{label}]]")

    def validate(self, cards, works, drafts, root):
        errors = self.errors.copy()
        for path, label in self.peers.items():
            peer = cards.get(path)
            if not peer:
                errors.append(f"关联卡不存在 {path}")
            elif label != peer.title or peer.peers.get(self.path) != self.title:
                errors.append(f"标题或双向链接不符 {path}")
        volumes = set()
        for key, link in self.sources.items():
            prefix = key.rsplit("-", 1)[0]
            try:
                if prefix not in works:
                    work, _ = resolve(root, prefix)
                    works[prefix] = work
                work = works[prefix]
                block = work.block(key)
                volumes.add("GW/" + work.volume)
                expected = citation(work, block)
                if link != expected:
                    errors.append(f"原文路径、锚点或卷页不符，应为 {expected}")
                if key in self.translations:
                    if prefix not in drafts:
                        drafts[prefix] = work.draft()
                    if self.translations[key] != translated(work, drafts[prefix], block):
                        errors.append(f"译文缺失、未译或路径与锚点不符 {key}")
            except (ValueError, KeyError, OSError) as exc:
                errors.append(f"{key} {exc}")
        for key in self.translations.keys() - self.sources.keys():
            errors.append(f"译文缺少同段原文来源 {key}")
        if volumes != {tag for tag in self.tags if tag.startswith("GW/")}:
            errors.append(f"卷标签应与来源一致 {sorted(volumes)}")
        return errors


def read_cards(root):
    cards, problems = {}, {}
    for file in sorted((root / "知识库").glob("*.md")):
        if file.name == "README.md":
            continue
        path = relative(root, file)
        try:
            cards[path] = Card(path, file.read_text(encoding="utf-8"))
        except (ValueError, OSError) as exc:
            problems[path] = [str(exc)]
    return cards, problems


def audit(root, cards, problems):
    # Reuse each parsed translation only for the duration of this audit.
    works, drafts, titles = {}, {}, {}
    for path, card in cards.items():
        errors = card.validate(cards, works, drafts, root)
        other = titles.get(fold(card.title))
        if other:
            errors.append(f"标题与 {other} 重复")
            problems.setdefault(other, []).append(f"标题与 {path} 重复")
        titles[fold(card.title)] = path
        if errors:
            problems.setdefault(path, []).extend(errors)
    return problems
