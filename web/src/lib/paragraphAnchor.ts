/**
 * Places in a chapter named by paragraph: which one is at the top of the window, and where a named
 * one is now. The ids come from the server and stay with a paragraph across downloads.
 */

export const PARAGRAPH_ATTRIBUTE = 'data-paragraph-id';

/** A spot in the text: a paragraph and how far down it (0..1 of its height). */
export interface ParagraphAnchor {
  id: string;
  within: number;
}

const PARAGRAPH_ID = /^PG[a-z0-9]{12}$/;
/** Scroll positions are whole pixels, so a paragraph may sit this far below the top (px). */
const ROUNDING = 1;

export function isParagraphId(value: unknown): value is string {
  return typeof value === 'string' && PARAGRAPH_ID.test(value);
}

/** The spot at the top of the window, or null above the first paragraph. */
export function anchorAtTop(): ParagraphAnchor | null {
  const elements = document.querySelectorAll(`[${PARAGRAPH_ATTRIBUTE}]`);
  // Tops only increase down the text: find the last paragraph that starts at or above the top.
  let low = 0;
  let high = elements.length;
  while (low < high) {
    const middle = (low + high) >> 1;
    const top = elements[middle]?.getBoundingClientRect().top ?? Infinity;
    if (top <= ROUNDING) low = middle + 1;
    else high = middle;
  }
  const element = elements[low - 1];
  const id = element?.getAttribute(PARAGRAPH_ATTRIBUTE);
  if (!element || !isParagraphId(id)) return null;
  const { top, height } = element.getBoundingClientRect();
  return { id, within: height > 0 ? Math.min(1, Math.max(0, -top / height)) : 0 };
}

/** The scroll position that puts the spot at the top, or null if the paragraph is not there. */
export function offsetOfAnchor({ id, within }: ParagraphAnchor): number | null {
  const element = document.querySelector(`[${PARAGRAPH_ATTRIBUTE}="${id}"]`);
  if (!element) return null;
  const { top, height } = element.getBoundingClientRect();
  return Math.max(0, Math.round(window.scrollY + top + within * height));
}
