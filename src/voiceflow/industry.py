"""Local, read-only Sogou term packs. Personal edits live in lexicon.json."""

import json
import logging
import os
import struct
import tempfile
import time
from http.client import HTTPException
from urllib.parse import quote
from urllib.request import HTTPRedirectHandler, build_opener

from .config import save


MAX_BYTES = 4 * 1024 * 1024
SOURCES = {'计算机名词': 151, '网络流行新词': 4}


class _DirectOnly(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def download(name):
    title = name + ('【官方推荐】' if name == '网络流行新词' else '')
    url = ('https://pinyin.sogou.com/d/dict/download_cell.php'
           f'?id={SOURCES[name]}&name={quote(title)}&f=detail')
    with build_opener(_DirectOnly()).open(url, timeout=12) as response:
        length = response.headers.get('Content-Length')
        data = response.read(MAX_BYTES + 1)
        if response.status != 200 or (length and int(length) != len(data)) or len(data) > MAX_BYTES:
            raise ValueError('词库下载长度异常')
        return data


def read_scel(data, name):
    if not 0x1544 <= len(data) <= MAX_BYTES or data[:8] not in (
            b'\x40\x15\0\0DCS\x01', b'\x40\x15\0\0ECS\x01'):
        raise ValueError('搜狗词库格式无效')
    if data[0x130:0x338].decode('utf-16-le').split('\0', 1)[0] != name:
        raise ValueError('词库名称不匹配')
    groups, total = struct.unpack_from('<II', data, 0x120)
    syllables, = struct.unpack_from('<I', data, 0x1540)
    if not (0 < groups <= total <= 100000 and 0 < syllables <= 1024):
        raise ValueError('词库记录数无效')
    offset = 0x1544

    def take(size):
        nonlocal offset
        offset += size
        if offset > len(data):
            raise ValueError('词库下载不完整')
        return data[offset - size:offset]

    def number():
        return int.from_bytes(take(2), 'little')

    # DCS 与 ECS 的拼音表长度不同，后者在主词表后还有附加记录。
    for _ in range(syllables):
        take(2)
        take(number())
    terms = {}
    count = 0
    for _ in range(groups):
        size, length = number(), number()
        count += size
        if not size or count > total or not length or length % 2:
            raise ValueError('无效的拼音分组')
        take(length)
        for _ in range(size):
            term = take(number()).decode('utf-16-le').strip()
            take(number())
            if 2 <= len(term) <= 32 and term.isprintable() and '<' not in term and '>' not in term:
                terms[term] = None
    if count != total or not terms:
        raise ValueError('词表缺失或不完整')
    return tuple(terms)


class IndustryPacks:
    def __init__(self, folder):
        self.folder = folder
        self.path = folder / 'settings.json'
        self.automatic = False
        self.enabled = frozenset(SOURCES)
        self.checked = 0
        self.packs = {}
        self.errors = {}
        try:
            prefs = json.loads(self.path.read_text(encoding='utf-8'))
            if not isinstance(prefs, dict) or not isinstance(prefs.get('enabled'), list):
                raise ValueError()
            enabled = frozenset(prefs['enabled'])
            checked = prefs.get('checked', 0)
            if not enabled.issubset(SOURCES) or type(checked) is not int or not 0 <= checked <= 32503680000:
                raise ValueError()
            self.enabled = enabled
            self.checked = checked
            self.automatic = prefs.get('automatic') is True
        except FileNotFoundError:
            pass
        except (ValueError, TypeError, OSError):
            logging.warning('行业词库设置异常，自动更新已关闭')
        for name in SOURCES:
            try:
                with self.file(name).open('rb') as file:
                    self.packs[name] = read_scel(file.read(MAX_BYTES + 1), name)
            except FileNotFoundError:
                pass
            except (ValueError, OSError):
                self.errors[name] = '本地词包损坏，请更新'

    def file(self, name):
        return self.folder / f'{SOURCES[name]}.scel'

    def to_dict(self):
        return dict(automatic=self.automatic, enabled=sorted(self.enabled), checked=self.checked)

    def configure(self, automatic, enabled):
        self.folder.mkdir(parents=True, exist_ok=True)
        old = self.automatic, self.enabled
        self.automatic, self.enabled = automatic, frozenset(enabled).intersection(SOURCES)
        try:
            save(self.path, self)
        except OSError:
            self.automatic, self.enabled = old
            raise

    def due(self, now=None):
        now = time.time() if now is None else now
        return bool(self.automatic and self.enabled and not 0 <= now - self.checked < 86400)

    def search(self, query):
        query = query.strip().casefold()
        packs = self.packs
        for name in SOURCES:
            if name in self.enabled:
                for word in packs.get(name, ()):
                    if query in word.casefold():
                        yield word, name

    def hints(self, book, recent):
        if not book.enabled or not book.contextual or not self.enabled or len(book.hints) >= 16:
            return book.hints
        # 同一会话里的近期主题只补足空位，个人条目（包括禁用项）始终优先。
        blocked = {s.casefold() for rule in book.rules for s in (rule.source, rule.target)}
        packs = self.packs
        extra = []
        for line in recent:
            if not line:
                continue
            matches = {word for name in self.enabled for word in packs.get(name, ())
                       if len(word) >= 3 and word in line and word.casefold() not in blocked}
            for word in sorted(matches, key=lambda w: (-len(w), line.find(w), w)):
                if any(word in longer for longer in extra):
                    continue
                extra.append(word)
                if len(extra) >= min(4, 16 - len(book.hints)):
                    return book.hints + tuple(extra)
        return book.hints + tuple(extra)

    def _install(self, name, data):
        words = read_scel(data, name)
        path = self.file(name)
        if self.packs.get(name) == words and path.is_file() and path.stat().st_size == len(data):
            if path.read_bytes() == data:
                return
        with tempfile.NamedTemporaryFile(dir=self.folder, delete=False) as tmp:
            temp_name = tmp.name
        try:
            with open(temp_name, 'wb') as file:
                file.write(data)
            os.replace(temp_name, path)
        finally:
            if os.path.exists(temp_name):
                os.unlink(temp_name)
        self.packs = {**self.packs, name: words}

    def update(self, fetch=download):
        self.folder.mkdir(parents=True, exist_ok=True)
        errors = {}
        for name in SOURCES:
            if name not in self.enabled:
                continue
            try:
                self._install(name, fetch(name))
            except (OSError, ValueError, HTTPException) as exc:
                logging.warning('行业词库更新失败 %s %s', name, type(exc).__name__)
                errors[name] = '已保留本地版' if name in self.packs else '下载失败'
        self.errors = errors
        self.checked = int(time.time())
        save(self.path, self)
        return errors
