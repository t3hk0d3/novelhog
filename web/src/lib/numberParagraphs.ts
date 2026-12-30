import type { ExtraProps } from 'react-markdown';

type Element = NonNullable<ExtraProps['node']>;
type Parent = Pick<Element, 'children'>;

/** Whether a list item's text is in a block of its own (a paragraph or a list), which is counted. */
function holdsBlock(item: Element): boolean {
  const first = item.children.find((child) => child.type !== 'text' || child.value.trim() !== '');
  return first?.type === 'element' && ['p', 'ul', 'ol'].includes(first.tagName);
}

/**
 * Rehype plugin: gives each paragraph of a chapter the id `<chapter id>-<n>`, n counting from 1
 * down the text. A paragraph is a `p` (one that only holds an image too) or a list item with text
 * of its own.
 *
 * Saved places in a chapter refer to these ids, so what counts as a paragraph must never change.
 * The numbers shift when a new download of the chapter adds or removes a paragraph.
 */
export function numberParagraphs(chapterId: string) {
  return (tree: Parent) => {
    let count = 0;
    const visit = (parent: Parent) => {
      for (const child of parent.children) {
        if (child.type !== 'element') continue;
        if (child.tagName === 'p' || (child.tagName === 'li' && !holdsBlock(child))) {
          count += 1;
          child.properties.dataParagraphId = `${chapterId}-${String(count)}`;
        }
        visit(child);
      }
    };
    visit(tree);
  };
}
