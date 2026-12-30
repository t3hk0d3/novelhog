import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { render } from '@testing-library/react';
import { createElement } from 'react';
import { describe, expect, it } from 'vitest';
import { ChapterMarkdown } from '../components/ChapterMarkdown';
import { shortHash } from './paragraphIds';

interface Shared {
  hashes: { text: string; hash: string }[];
  chapters: { name: string; chapter_id: string; markdown: string; ids: string[] }[];
}

/** Shared with tests/unit/test_paragraph_ids.py: exported books must have the same ids. */
const shared = JSON.parse(
  readFileSync(join(import.meta.dirname, '../../../tests/fixtures/paragraph_ids.json'), 'utf8'),
) as Shared;

describe('shortHash', () => {
  it.each(shared.hashes)('matches the shared fixture: $text', ({ text, hash }) => {
    expect(shortHash(text)).toBe(hash);
  });
});

describe('identifyParagraphs', () => {
  it.each(shared.chapters)('matches the shared fixture: $name', (chapter) => {
    const { container } = render(
      createElement(ChapterMarkdown, {
        markdown: chapter.markdown,
        chapterId: chapter.chapter_id,
      }),
    );
    const marked = [...container.querySelectorAll('[data-paragraph-id]')];
    expect(marked.map((element) => element.getAttribute('data-paragraph-id'))).toEqual(chapter.ids);
  });
});
