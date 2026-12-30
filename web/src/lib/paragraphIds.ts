import type { ExtraProps } from 'react-markdown';

type Element = NonNullable<ExtraProps['node']>;
type Parent = Pick<Element, 'children'>;

const BLOCKS = ['p', 'ul', 'ol'];
/** Python counts U+0085 (next line) as white space and JavaScript does not. */
const SPACE = /[\s\u0085]+/g;

/**
 * 32-bit FNV-1a of the UTF-8 text as 8 hex digits. Not `crypto.subtle`: browsers only have that
 * over HTTPS, and novelhog is often opened over plain HTTP.
 */
export function shortHash(text: string): string {
  let hash = 0x811c9dc5;
  for (const byte of new TextEncoder().encode(text)) {
    hash = Math.imul(hash ^ byte, 0x01000193);
  }
  return (hash >>> 0).toString(16).padStart(8, '0');
}

/** Whether a list item's text is in a block of its own (a paragraph or a list), which has the id. */
function holdsBlock(item: Element): boolean {
  const first = item.children.find((child) => child.type !== 'text' || child.value.trim() !== '');
  return first?.type === 'element' && BLOCKS.includes(first.tagName);
}

/** The text of a paragraph, an image standing as its alt text; blocks nested in it are left out. */
function textOf(parent: Parent): string {
  return parent.children
    .map((child) => {
      if (child.type === 'text') return child.value;
      if (child.type !== 'element' || BLOCKS.includes(child.tagName)) return '';
      const { alt } = child.properties;
      return child.tagName === 'img' && typeof alt === 'string' ? alt : textOf(child);
    })
    .join('');
}

/**
 * Rehype plugin: gives each paragraph of a chapter the id `<chapter id>-<hash>`. A paragraph is a
 * `p` (one that only holds an image too) or a list item with text of its own. The hash is of
 * `<n>:<text>`, n counting the paragraphs with that same text from 1. The text has its asterisks
 * left out (Markdown parsers differ on which ones are emphasis) and its white space collapsed.
 *
 * So an id stays when paragraphs around it come and go, and is gone once the text is edited.
 * Saved places and exported books refer to these ids: how they are made must never change. The
 * server makes the same ones for exports (`src/novelhog/paragraph_ids.py`).
 */
export function identifyParagraphs(chapterId: string) {
  return (tree: Parent) => {
    const seen = new Map<string, number>();
    const visit = (parent: Parent) => {
      for (const child of parent.children) {
        if (child.type !== 'element') continue;
        if (child.tagName === 'p' || (child.tagName === 'li' && !holdsBlock(child))) {
          const text = textOf(child).replaceAll('*', '').replace(SPACE, ' ').trim();
          const n = (seen.get(text) ?? 0) + 1;
          seen.set(text, n);
          child.properties.dataParagraphId = `${chapterId}-${shortHash(`${String(n)}:${text}`)}`;
        }
        visit(child);
      }
    };
    visit(tree);
  };
}
