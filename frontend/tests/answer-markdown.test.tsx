import assert from 'node:assert/strict';
import { renderToStaticMarkup } from 'react-dom/server';
import AnswerMarkdown from '../src/components/AnswerMarkdown';

const render = (content: string) => renderToStaticMarkup(<AnswerMarkdown content={content} />);
const portal = 'https://p.bnbu.edu.cn/itraining/ido/login/index';

const formatted = render(`The application route depends on your applicant category:\n\n* **International applicants:** Apply through the [official application portal](${portal}).\n* **Mainland applicants:** Follow the relevant provincial rules.`);
assert.match(formatted, /<ul>/);
assert.equal((formatted.match(/<li>/g) || []).length, 2);
assert.match(formatted, /<strong>International applicants:<\/strong>/);
assert.ok(formatted.includes(`href="${portal}"`));
assert.match(formatted, /target="_blank" rel="noopener noreferrer"/);
assert.ok(!formatted.includes('**'));

const plainUrl = render(`Apply at ${portal}.`);
assert.ok(plainUrl.includes(`href="${portal}"`));
assert.ok(!plainUrl.includes(`href="${portal}."`));
const queryUrl = 'https://example.edu/apply?year=2026&route=international';
assert.ok(render(`[Apply](${queryUrl})`).includes('href="https://example.edu/apply?year=2026&amp;route=international"'));

const unsafe = render('[unsafe](javascript:alert%281%29)\n\n<script>alert(1)</script>\n\n<img src="https://example.edu/x" onerror="alert(1)">');
assert.ok(!unsafe.includes('href='));
assert.ok(!unsafe.includes('<script'));
assert.ok(!unsafe.includes('<img'));
assert.ok(!render('![photo](https://example.edu/photo.jpg)').includes('<img'));
assert.ok(!render('[relative](/apply)').includes('href='));
assert.match(render('First paragraph.\n\nSecond paragraph.'), /<p>First paragraph\.<\/p>\n<p>Second paragraph\.<\/p>/);
console.log('Answer rendering passed: Markdown links, bare URLs, URL parameters, lists, bold, paragraphs and safe link handling.');
