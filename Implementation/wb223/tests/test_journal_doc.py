import unittest
from app.core import journal_doc as j

HTML = '''<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><title>股市大跌观点汇总</title>
<link href="https://fonts.googleapis.com/css2?family=X" rel="stylesheet"><style>.a{color:red}</style></head>
<body><h1>财经评论汇总</h1><p>调查日期：2026 年 11 月 21 日（周六）</p><p>NVDA 和 AMD 下跌，NVDA 反弹。CPI 与 FOMC 不是代码。</p>
<svg><text>图表文字</text></svg><script>alert(1)</script></body></html>'''


class Preview(unittest.TestCase):
    def test_html_suggestions(self):
        p = j.preview('report.html', HTML, {'NVDA', 'AMD', 'MSFT'})
        self.assertEqual(p['doc_type'], 'html')
        self.assertEqual(p['title'], '股市大跌观点汇总')
        self.assertEqual(p['event_on'], '2026-11-21')
        self.assertEqual(p['tickers'], ['NVDA', 'AMD'])          # most mentioned first; MSFT not mentioned; CPI/FOMC never match

    def test_text_drops_scripts_styles_and_svg(self):
        body, _ = j.plain(HTML, 'html')
        self.assertIn('财经评论汇总', body)
        self.assertNotIn('alert', body)
        self.assertNotIn('color:red', body)
        self.assertNotIn('图表文字', body)

    def test_markdown_title_and_kind(self):
        t = '# My view of the week\n\nNote from 2026-11-20.\n'
        p = j.preview('notes.md', t, set())
        self.assertEqual((p['doc_type'], p['title'], p['event_on']), ('md', 'My view of the week', '2026-11-20'))

    def test_title_falls_back_to_file_name(self):
        self.assertEqual(j.preview('week 47.txt', 'no heading here', set())['title'], 'week 47')

    def test_date_formats_and_nonsense(self):
        self.assertEqual(j.date_of('As of November 9, 2026 the market'), '2026-11-09')
        self.assertEqual(j.date_of('', 'report-2026-11-21.html'), '2026-11-21')
        self.assertIsNone(j.date_of('version 2026-13-45 is not a date'))
        self.assertIsNone(j.date_of('no date'))

    def test_hk_and_dotted_tickers(self):
        self.assertEqual(j.tickers_of('0001.HK rose; BRK.B too; 00011.HK no', {'0001.HK', 'BRK.B'}), ['0001.HK', 'BRK.B'])

    def test_html_detected_without_extension(self):
        self.assertEqual(j.kind_of('paste', '  <!DOCTYPE html><html>'), 'html')
        self.assertEqual(j.kind_of('paste', '# hello'), 'md')

    def test_too_big_flag(self):
        self.assertTrue(j.preview('x.md', 'a' * (j.MAX_DOC + 1), set())['too_big'])


class SafeShow(unittest.TestCase):
    def test_frame_blocks_requests_and_scripts_by_policy(self):
        f = j.frame_html(HTML)
        self.assertIn("default-src 'none'", f)
        self.assertLess(f.index('Content-Security-Policy'), f.index('fonts.googleapis'))
        self.assertIn('<base target="_blank">', f)

    def test_frame_without_head_is_wrapped(self):
        f = j.frame_html('<p>hello</p>')
        self.assertTrue(f.startswith('<!doctype html>'))
        self.assertIn('Content-Security-Policy', f)

    def test_markdown_view_escapes_html_and_limits_links(self):
        h = j.md_html('## Title\n\n- **bold** item\n- [ok](https://example.com/a)\n- [bad](javascript:alert(1))\n\n<script>alert(1)</script>\n')
        self.assertIn('<h4>Title</h4>', h)
        self.assertIn('<b>bold</b>', h)
        self.assertIn('href="https://example.com/a"', h)
        self.assertNotIn('<script>', h)
        self.assertNotIn('href="javascript', h)


if __name__ == '__main__':
    unittest.main()
