import { readFileSync } from 'fs';
import * as micromarkNs from "micromark"; const micromark = micromarkNs.micromark;
import { mdxjs } from 'micromark-extension-mdxjs';

function check(name, src) {
  try {
    micromark(src, { extensions: [mdxjs()] });
    console.log(name, ': OK');
  } catch (e) {
    const pos = e.position && e.position.start ? `${e.position.start.line}:${e.position.start.column}` : '?';
    console.log(name, ': ERROR @', pos, '->', e.message);
  }
}

const za1 = readFileSync('src/content/posts/za-1.mdx', 'utf8');
check('za-1.mdx 全体', za1);
check('単独export+JSX', 'export const Icon = () => <img src="x" alt="" class="y" />\n');
check('export2つ連続JSX', 'export const A = () => <img src="x" />\nexport const B = () => <img src="y" />\n');
check('export多行JSX', 'export const Rule = ({ len = 5 }) => (\n  <span class="rule"></span>\n);\n');
check('frontmatter無し冒頭export', 'export const A = 1\n\n# h\n');
check('txt2mdx生成(sample)', readFileSync('/tmp/kilo/sample-k2.mdx', 'utf8'));
check('txt2mdx生成(za-1+FM)', readFileSync('/tmp/kilo/za-1-ch2.mdx', 'utf8'));
