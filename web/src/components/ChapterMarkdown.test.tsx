import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { shortHash } from '../lib/paragraphIds';
import { ChapterMarkdown } from './ChapterMarkdown';

const PNG = 'data:image/png;base64,iVBORw0KGgo=';

describe('ChapterMarkdown', () => {
  describe('paragraphs, emphasis and lists', () => {
    it('renders them as paragraph, em/strong and list elements', () => {
      const { container } = render(
        <ChapterMarkdown
          markdown={'One *two* **three**\n\nNext paragraph\n\n- a\n- b\n\n1. x\n2. y'}
        />,
      );
      expect(container.querySelectorAll('p')).toHaveLength(2);
      expect(container.querySelector('em')).toHaveTextContent('two');
      expect(container.querySelector('strong')).toHaveTextContent('three');
      expect(container.querySelectorAll('ul > li')).toHaveLength(2);
      expect(container.querySelectorAll('ol > li')).toHaveLength(2);
    });
  });

  describe('paragraph ids', () => {
    const CHAPTER = 'CH000000000001';
    const idsOf = (markdown: string) => {
      const { container, unmount } = render(
        <ChapterMarkdown markdown={markdown} chapterId={CHAPTER} />,
      );
      const ids = [...container.querySelectorAll('[data-paragraph-id]')].map((element) =>
        element.getAttribute('data-paragraph-id'),
      );
      unmount();
      return ids;
    };

    it('are on each paragraph, image and list item once', () => {
      const markdown = `One\n\n![map](${PNG})\n\n- a\n- b\n    - c\n\nTwo\n\n1. x\n\n    y\n1. z`;
      const texts = ['One', 'map', 'a', 'b', 'c', 'Two', 'x', 'y', 'z'];
      expect(idsOf(markdown)).toEqual(texts.map((text) => `${CHAPTER}-${shortHash(`1:${text}`)}`));
    });

    // Saved places refer to these exact ids: if this test fails, they would all be lost.
    it('never change', () => {
      expect(idsOf('One *two*\\\nthree\n\nOne *two*\\\nthree')).toEqual([
        `${CHAPTER}-1db5e9bc`,
        `${CHAPTER}-c25580b9`,
      ]);
    });

    it('differ for paragraphs with the same text', () => {
      const ids = idsOf('\\*\n\nOne\n\n\\*\n\n\\*');
      expect(new Set(ids).size).toBe(4);
    });

    it('stay when a paragraph is added before them, and change with the text', () => {
      const [one, two] = idsOf('One\n\nTwo');
      expect(idsOf('New\n\nOne\n\nTwo').slice(1)).toEqual([one, two]);
      const [, edited] = idsOf('One\n\nTwo!');
      expect(edited).not.toBe(two);
    });

    it('are left out without a chapter id', () => {
      const { container } = render(<ChapterMarkdown markdown={'One\n\n- a'} />);
      expect(container.querySelector('[data-paragraph-id]')).toBeNull();
    });
  });

  describe('image with a data:image/png URI', () => {
    it('is not loaded lazily: the data is already here, and lazy images would keep their height unknown', () => {
      render(<ChapterMarkdown markdown={`![a map](${PNG})`} />);
      expect(screen.getByRole('img', { name: 'a map' })).not.toHaveAttribute('loading', 'lazy');
    });

    it('renders an img with that src', () => {
      render(<ChapterMarkdown markdown={`![a map](${PNG})`} />);
      expect(screen.getByRole('img', { name: 'a map' })).toHaveAttribute('src', PNG);
    });
  });

  describe('image with a multi-megabyte data URI', () => {
    it('renders it with its src intact', () => {
      const big = `data:image/png;base64,${'A'.repeat(3_000_000)}`;
      render(<ChapterMarkdown markdown={`![big](${big})`} />);
      expect(screen.getByRole('img', { name: 'big' })).toHaveAttribute('src', big);
    });
  });

  describe('image with a data URI of another type or a http(s)/javascript URL', () => {
    it.each([
      ['svg data', 'data:image/svg+xml;base64,PHN2Zz48L3N2Zz4='],
      ['html data', 'data:text/html;base64,PHNjcmlwdD4='],
      ['http', 'http://example.com/a.png'],
      ['https', 'https://example.com/a.png'],
      ['javascript', 'javascript:alert(1)'],
    ])('does not render the src of %s', (_name, url) => {
      const { container } = render(<ChapterMarkdown markdown={`![alt text](${url})`} />);
      expect(container.querySelector('img[src]')).toBeNull();
      expect(screen.getByText('alt text')).toBeInTheDocument();
    });
  });

  describe('raw HTML in the text', () => {
    it('is not rendered as markup', () => {
      const { container } = render(
        <ChapterMarkdown markdown={'<script>alert(1)</script>\n\nHello <b>bold</b>'} />,
      );
      expect(container.querySelector('script')).toBeNull();
      expect(container.querySelector('b')).toBeNull();
    });
  });

  describe('"[image unavailable]" text', () => {
    it('is shown as plain text', () => {
      render(<ChapterMarkdown markdown={'Before\n\n\\[image unavailable\\]\n\nAfter'} />);
      expect(screen.getByText('[image unavailable]')).toBeInTheDocument();
    });
  });
});
