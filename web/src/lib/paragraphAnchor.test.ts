import { afterEach, describe, expect, it, vi } from 'vitest';
import { anchorAtTop, offsetOfAnchor } from './paragraphAnchor';

const id = (n: number) => `CH000000000001-${String(n).padStart(8, '0')}`;

/** Paragraphs 100 px tall, 20 px apart, the first 50 px down the page, scrolled to `scrollY`. */
function page(count: number, scrollY: number) {
  vi.stubGlobal('scrollY', scrollY);
  document.body.replaceChildren(
    ...Array.from({ length: count }, (_, n) => {
      const element = document.createElement('p');
      element.setAttribute('data-paragraph-id', id(n));
      element.getBoundingClientRect = () => new DOMRect(0, 50 + n * 120 - scrollY, 300, 100);
      return element;
    }),
  );
}

afterEach(() => {
  vi.unstubAllGlobals();
  document.body.replaceChildren();
});

describe('anchorAtTop', () => {
  it('is the paragraph at the top of the window and how far down it', () => {
    page(10, 50 + 4 * 120 + 25);
    expect(anchorAtTop()).toEqual({ id: id(4), within: 0.25 });
  });

  it('is the end of the paragraph above when the top is between two', () => {
    page(10, 50 + 4 * 120 + 110);
    expect(anchorAtTop()).toEqual({ id: id(4), within: 1 });
  });

  it('is null above the first paragraph and without paragraphs', () => {
    page(10, 0);
    expect(anchorAtTop()).toBeNull();
    page(0, 500);
    expect(anchorAtTop()).toBeNull();
  });
});

describe('offsetOfAnchor', () => {
  it('is the scroll position that puts the spot back at the top', () => {
    page(10, 300);
    expect(offsetOfAnchor({ id: id(4), within: 0.25 })).toBe(50 + 4 * 120 + 25);
  });

  it('is null for a paragraph that is not there', () => {
    page(3, 0);
    expect(offsetOfAnchor({ id: id(7), within: 0 })).toBeNull();
  });
});
