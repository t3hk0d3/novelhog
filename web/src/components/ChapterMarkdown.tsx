import { useMemo } from 'react';
import Markdown, { type Components, type ExtraProps, type UrlTransform } from 'react-markdown';
import type { ChapterContent } from '../api/client';
import { PARAGRAPH_ATTRIBUTE } from '../lib/paragraphAnchor';

type Paragraphs = ChapterContent['paragraphs'];

/** The only image sources a chapter may carry: the inline images the server embeds (spec 8.2). */
const IMAGE_DATA_URI = /^data:image\/(?:png|jpeg|gif|webp);base64,[A-Za-z0-9+/]*={0,2}$/;

// react-markdown's default filter drops `data:` URLs; chapters embed their images that way, so
// only those are let through and everything else (links, other data types) is removed.
const urlTransform: UrlTransform = (url) => (IMAGE_DATA_URI.test(url) ? url : null);

/** Whether a list item's text is in a block of its own (a paragraph or a list), which has the id. */
function holdsBlock(node: ExtraProps['node']): boolean {
  const first = node?.children.find((child) => child.type === 'element' || child.value.trim());
  return first?.type === 'element' && ['p', 'ul', 'ol'].includes(first.tagName);
}

function componentsFor(paragraphs: Paragraphs): Components {
  const idByLine = new Map(paragraphs.map(({ id, line }) => [line, id]));
  const anchor = (node: ExtraProps['node']) => ({
    [PARAGRAPH_ATTRIBUTE]: idByLine.get(node?.position?.start.line ?? 0),
  });
  return {
    p: ({ node, children }) => (
      <p className="mb-[1em]" {...anchor(node)}>
        {children}
      </p>
    ),
    ul: ({ children }) => <ul className="mb-[1em] list-disc pl-6">{children}</ul>,
    ol: ({ children }) => <ol className="mb-[1em] list-decimal pl-6">{children}</ol>,
    li: ({ node, children }) => <li {...(holdsBlock(node) ? {} : anchor(node))}>{children}</li>,
    img: ({ src, alt }) =>
      typeof src === 'string' ? (
        <img
          src={src}
          alt={alt ?? ''}
          decoding="async"
          className="mx-auto my-4 h-auto max-w-full"
        />
      ) : (
        <span className="text-ink-muted">{alt}</span>
      ),
  };
}

const NONE: Paragraphs = [];

/**
 * A chapter's Markdown as styled elements; raw HTML is never rendered. Each of `paragraphs`
 * carries its id in `data-paragraph-id`.
 */
export function ChapterMarkdown({
  markdown,
  paragraphs = NONE,
}: {
  markdown: string;
  paragraphs?: Paragraphs;
}) {
  // New components remount the whole text, so they are kept for as long as the paragraphs are.
  const components = useMemo(() => componentsFor(paragraphs), [paragraphs]);
  return (
    <Markdown urlTransform={urlTransform} components={components}>
      {markdown}
    </Markdown>
  );
}
