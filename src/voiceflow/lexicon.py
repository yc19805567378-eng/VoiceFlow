import csv
import io
import json
import re
import string
from collections import Counter
from dataclasses import asdict, dataclass

from .config import save as atomic_save


_LOWER = str.maketrans(string.ascii_uppercase, string.ascii_lowercase)
_WORD = frozenset(string.ascii_letters + string.digits + '_')


@dataclass(frozen=True)
class Rule:
    source: str
    target: str
    category: str = '个人'
    weight: int = 50
    enabled: bool = True

    def __post_init__(self):
        for value in (self.source, self.target, self.category):
            if not isinstance(value, str) or len(value) > 128 or value.strip() != value or (value and not value.isprintable()):
                raise ValueError('词条须为单行文字，最长 128 字')
        if not self.target or not self.category:
            raise ValueError('正词和分类不能为空')
        if type(self.weight) is not int or not 0 <= self.weight <= 100 or type(self.enabled) is not bool:
            raise ValueError('权重应为 0 到 100 的整数，启用状态应为布尔值')

    @property
    def key(self):
        return (bool(self.source), (self.source or self.target).translate(_LOWER))


class Lexicon:
    def __init__(self, rules=(), *, enabled=True, contextual=False):
        self.rules = tuple(rules)
        if len(self.rules) > 5000:
            raise ValueError('词库最多支持 5000 项')
        if type(enabled) is not bool or type(contextual) is not bool:
            raise ValueError('开关状态无效')
        self.enabled = enabled
        self.contextual = contextual
        self._root = {}
        seen = set()
        for index, rule in enumerate(self.rules, 1):
            explicit, key = rule.key
            if rule.key in seen:
                raise ValueError(f'第 {index} 条与已有词条重复')
            seen.add(rule.key)
            if not enabled or not rule.enabled:
                continue
            node = self._root
            for char in key:
                node = node.setdefault(char, {})
            if explicit or None not in node:
                node[None] = rule.target
        self.hints = ()
        if enabled and contextual:
            ranked = sorted(self.rules, key=lambda rule: -rule.weight)
            terms = (rule.target for rule in ranked if rule.enabled and rule.weight > 0
                     and len(rule.target) <= 32 and '<|' not in rule.target and '|>' not in rule.target)
            self.hints = tuple(dict.fromkeys(terms))[:16]

    def correct(self, text):
        if not self._root:
            return text
        folded = text.translate(_LOWER)
        result = []
        start = 0
        while start < len(text):
            node = self._root
            end, value = start + 1, text[start]
            if start and text[start - 1] in _WORD and text[start] in _WORD:
                result.append(value)
                start += 1
                continue
            for pos in range(start, len(text)):
                node = node.get(folded[pos])
                if node is None:
                    break
                if None in node:
                    if pos + 1 < len(text) and text[pos] in _WORD and text[pos + 1] in _WORD:
                        continue
                    end, value = pos + 1, node[None]
            result.append(value)
            start = end
        return ''.join(result)

    def to_dict(self):
        return dict(version=1, enabled=self.enabled, contextual=self.contextual,
                    rules=[asdict(rule) for rule in self.rules])

    def suggest(self, lines):
        known = {word.translate(_LOWER) for rule in self.rules for word in (rule.source, rule.target)}
        counts = Counter()
        labels = {}
        for line in lines:
            terms = set()
            for token in re.findall(r'[A-Za-z][A-Za-z0-9_+#.\-]{1,31}|[一-鿿]{2,}', line[:512]):
                if token.isascii():
                    label = token.rstrip('.-')
                    key = label.translate(_LOWER)
                    labels.setdefault(key, label)
                    terms.add(key)
                else:
                    for length in range(2, min(8, len(token)) + 1):
                        for start in range(len(token) - length + 1):
                            terms.add(token[start:start + length])
            counts.update(terms)
        common = {'这个','那个','然后','就是','什么','我们','你们','一个','可以','感觉','的话','时候','还是','但是','我想'}
        excluded = known | common
        ranked = sorted((key for key, count in counts.items() if count >= 3 and key not in excluded),
                        key=lambda key: (-counts[key], -len(key), key))
        selected = []
        for key in ranked:
            if any(key in word and counts[key] == counts[word] for word in selected):
                continue
            selected.append(key)
            if len(selected) == 30:
                break
        return [(labels.get(word, word), counts[word]) for word in selected]

    @classmethod
    def read(cls, path):
        if not path.exists():
            return cls()
        try:
            data = json.loads(_read_text(path))
            if not isinstance(data, dict) or data.get('version') != 1 or not isinstance(data.get('rules'), list):
                raise ValueError('词库格式或版本不受支持')
            return cls([Rule(**item) for item in data['rules']], enabled=data.get('enabled', True),
                       contextual=data.get('contextual', False))
        except (TypeError, json.JSONDecodeError, RecursionError) as exc:
            raise ValueError('词库 JSON 内容无效') from exc

    @staticmethod
    def backup(path):
        return path.with_suffix('.previous.json')

    @classmethod
    def previous(cls, path):
        previous = cls.backup(path)
        if not previous.is_file():
            raise ValueError('没有上一版词库')
        return cls.read(previous)

    def save(self, path):
        current = self.read(path)
        if path.exists() and current.to_dict() == self.to_dict():
            return
        atomic_save(self.backup(path), current)
        atomic_save(path, self)

    def merge(self, path):
        if not path.is_file():
            raise ValueError('找不到要导入的文件')
        rows = self.read(path).rules if path.suffix.lower() == '.json' else _parse_terms(path)
        merged = {rule.key: rule for rule in self.rules}
        for rule in rows:
            if rule.key in merged and merged[rule.key] != rule:
                raise ValueError(f'存在同名词条冲突，请先编辑或移除已有词条：{rule.source or rule.target}')
            merged[rule.key] = rule
            if len(merged) > 5000:
                raise ValueError('合并后超过 5000 项')
        return Lexicon(merged.values(), enabled=self.enabled, contextual=self.contextual)


def _read_text(path):
    if path.stat().st_size > 8 * 1024 * 1024:
        raise ValueError('文件超过 8 MiB')
    return path.read_text(encoding='utf-8-sig')


def _parse_terms(path):
    text = _read_text(path)
    category = path.stem[:128].strip() or '导入'
    if path.suffix.lower() == '.txt':
        for line in text.splitlines():
            line = line.strip()
            if not line or line.startswith('#'):
                continue
            match = re.fullmatch(r'(.+?)\s+(\d{1,3})', line)
            if match and int(match[2]) <= 100:
                yield Rule('', match[1], category, int(match[2]))
            else:
                yield Rule('', line, category)
        return
    separator = '\t' if path.suffix.lower() == '.tsv' else ','
    reader = csv.reader(io.StringIO(text), delimiter=separator, strict=True)
    fields = {'错词':'source', '正词':'target', '术语':'target', '热词':'target', '分类':'category',
              '权重':'weight', '启用':'enabled', 'term':'target','word':'target'}
    try:
        header = [fields.get(key.strip().lower(), key.strip().lower()) for key in next(reader, [])]
        if 'target' not in header or len(set(header)) != len(header):
            raise ValueError('CSV/TSV 需要正词或术语列，可另含错词、分类、权重、启用')
        for row in reader:
            if not row:
                continue
            if len(row) != len(header):
                raise ValueError(f'第 {reader.line_num} 行列数有误')
            item = dict(zip(header, (cell.strip() for cell in row)))
            enabled = item.get('enabled','').lower()
            weight = item.get('weight') or '50'
            if enabled not in ('', '是','否','1','0','true','false') or not weight.isdecimal():
                raise ValueError(f'第 {reader.line_num} 行权重或启用状态有误')
            yield Rule(item.get('source',''), item['target'], item.get('category') or category,
                       int(weight), enabled not in ('否','0','false'))
    except csv.Error as exc:
        raise ValueError(f'第 {reader.line_num} 行格式错误') from exc
