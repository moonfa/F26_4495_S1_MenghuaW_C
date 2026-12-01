"""Reading an attached report (a .html, .md or .txt file) for the Journal. Pure functions: no database, no network, no model.

The report is kept exactly as it came and is shown in an isolated frame (see `frame_html`). Nothing here runs the file's scripts.
What this module does is suggest a title, a date and the tickers the text mentions, so the user confirms instead of typing."""
import re
from html import escape
from html.parser import HTMLParser

MAX_DOC = 2_000_000
_SKIP = {'script', 'style', 'svg', 'head', 'noscript'}
CSP = "default-src 'none'; style-src 'unsafe-inline'; img-src data:; font-src data:"


class _Text(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.out, self.skip, self.title, self._in_title = [], 0, '', False

    def handle_starttag(self, tag, attrs):
        if tag == 'title':
            self._in_title = True
        if tag in _SKIP and tag != 'head':
            self.skip += 1
        if tag in ('p', 'div', 'br', 'li', 'tr', 'h1', 'h2', 'h3', 'h4', 'section'):
            self.out.append('\n')

    def handle_endtag(self, tag):
        if tag == 'title':
            self._in_title = False
        if tag in _SKIP and tag != 'head' and self.skip:
            self.skip -= 1

    def handle_data(self, d):
        if self._in_title:
            self.title += d
        elif not self.skip:
            self.out.append(d)


def kind_of(name: str, text: str) -> str:
    head = text.lstrip()[:200].lower()
    if name.lower().endswith(('.html', '.htm')) or head.startswith(('<!doctype html', '<html')):
        return 'html'
    return 'md'


def plain(text: str, kind: str) -> tuple[str, str]:
    """(visible text, title the file gives itself)."""
    if kind == 'html':
        p = _Text()
        p.feed(text)
        return re.sub(r'[ \t]+', ' ', re.sub(r'\n\s*\n+', '\n', ''.join(p.out))).strip(), re.sub(r'\s+', ' ', p.title).strip()
    m = re.search(r'^\s*#{1,3}\s+(.+?)\s*$', text, re.M)
    return text, (m.group(1).strip() if m else '')


_DATES = [
    (re.compile(r'(20\d\d)[-/.](\d{1,2})[-/.](\d{1,2})'), lambda m: (m[1], m[2], m[3])),
    (re.compile(r'(20\d\d)\s*年\s*(\d{1,2})\s*月\s*(\d{1,2})\s*日'), lambda m: (m[1], m[2], m[3])),
]
_MONTHS = {m: i + 1 for i, m in enumerate(['january', 'february', 'march', 'april', 'may', 'june', 'july', 'august', 'september', 'october', 'november', 'december'])}
_EN = re.compile(r'\b(' + '|'.join(_MONTHS) + r')\s+(\d{1,2}),?\s+(20\d\d)\b', re.I)


def date_of(text: str, name: str = '') -> str | None:
    """The first full date near the top of the text (or in the file name), as YYYY-MM-DD. A suggestion only."""
    for src in (name, text[:4000]):
        found = []
        for rx, get in _DATES:
            for m in rx.finditer(src):
                found.append((m.start(), get(m)))
        for m in _EN.finditer(src):
            found.append((m.start(), (m[3], str(_MONTHS[m[1].lower()]), m[2])))
        for _, (y, mo, d) in sorted(found):
            if 1 <= int(mo) <= 12 and 1 <= int(d) <= 31:
                return f'{int(y):04d}-{int(mo):02d}-{int(d):02d}'
    return None


def tickers_of(text: str, known: set[str], limit: int = 8) -> list[str]:
    """Tickers from `known` (the user's own list) that the text mentions, most mentioned first. Unknown capitals (AI, CPI, FOMC) never match."""
    up = text.upper()
    counts = {}
    for t in known:
        if not t:
            continue
        n = len(re.findall(r'(?<![A-Z0-9.])' + re.escape(t.upper()) + r'(?![A-Z0-9])', up))
        if n:
            counts[t] = n
    return [t for t, _ in sorted(counts.items(), key=lambda x: (-x[1], x[0]))][:limit]


def preview(name: str, text: str, known: set[str]) -> dict:
    kind = kind_of(name, text)
    body, title = plain(text, kind)
    stem = re.sub(r'\.[A-Za-z0-9]+$', '', name or '').strip()
    return dict(doc_type=kind, title=(title or stem)[:200], event_on=date_of(body, name), tickers=tickers_of(body, known),
                size=len(text.encode('utf-8')), chars=len(body), too_big=len(text) > MAX_DOC)


def frame_html(text: str) -> str:
    """The page to put in a sandboxed frame: the report with a policy that blocks every request and every script, links opening in a new tab."""
    meta = f'<meta http-equiv="Content-Security-Policy" content="{CSP}"><base target="_blank">'
    m = re.search(r'<head[^>]*>', text, re.I)
    return text[:m.end()] + meta + text[m.end():] if m else '<!doctype html><html><head>' + meta + '</head><body>' + text + '</body></html>'


def md_html(text: str) -> str:
    """A small, safe Markdown view: headings, lists, bold, links (http/https only), paragraphs. Everything else is shown as text."""
    out, items = [], []

    def flush():
        if items:
            out.append('<ul>' + ''.join(f'<li>{i}</li>' for i in items) + '</ul>')
            items.clear()

    def inline(s):
        s = escape(s)
        s = re.sub(r'\*\*(.+?)\*\*', r'<b>\1</b>', s)
        return re.sub(r'\[([^\]]+)\]\((https?://[^)\s]+)\)', r'<a href="\2" target="_blank" rel="noopener noreferrer">\1</a>', s)

    for line in text.splitlines():
        h = re.match(r'^(#{1,4})\s+(.*)$', line)
        li = re.match(r'^\s*[-*]\s+(.*)$', line)
        if li:
            items.append(inline(li.group(1)))
            continue
        flush()
        if h:
            out.append(f'<h{len(h.group(1)) + 2}>{inline(h.group(2))}</h{len(h.group(1)) + 2}>')
        elif line.strip():
            out.append(f'<p>{inline(line)}</p>')
    flush()
    return ''.join(out)
