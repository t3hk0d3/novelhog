import { useLayoutEffect, useRef } from 'react';
import { useLocation } from 'react-router';
import {
  anchorAtTop,
  isParagraphId,
  offsetOfAnchor,
  type ParagraphAnchor,
} from '../lib/paragraphAnchor';
import { offsetFor, ratioOf, savePosition, savedAnchor, savedRatio } from '../lib/readingPosition';

/** How long after the last scroll the position is written (ms). */
const SAVE_MS = 400;
/** After the text appears, images that load may push it down; the spot is held for this long (ms). */
const SETTLE_MS = 3000;

/** Input that means the reader has taken over the scrolling. */
const USER_EVENTS = ['touchstart', 'wheel', 'keydown', 'mousedown'] as const;

/**
 * Where the page is scrolled for the open chapter. A new chapter starts at the top; once its text
 * is in (`ready`) the position it was left at, if any, is restored, and held while images load
 * and shift the text, until the reader scrolls. Scrolling is saved a moment after it stops and
 * when the page is hidden or left, keyed by chapter in `lib/readingPosition`.
 *
 * An address ending in `#<hash>`, the part of a paragraph id after the chapter's, opens the
 * chapter at that paragraph instead. Until the reader scrolls, the position they had left the
 * chapter at is kept; once they do, the new one is saved and the `#...` is dropped from the
 * address, so a reload opens where they are now. A paragraph that is not in the chapter is ignored.
 *
 * These are layout effects on purpose: the cleanup for the chapter being left must run in the
 * same commit that swaps its text out, before the browser reports the scroll the shorter page
 * causes (that would otherwise be saved as this chapter's position).
 */
export function useReadingPosition(chapterId: string, ready: boolean) {
  // The key changes with every visit, so following the same link again goes there again.
  const { hash, key: visit } = useLocation();
  /** The visit whose link the reader has scrolled away from: new text must not go back to it. */
  const leftVisit = useRef<string | null>(null);

  useLayoutEffect(() => {
    window.scrollTo(0, 0);
  }, [chapterId]);

  useLayoutEffect(() => {
    if (!ready) return;
    const id = chapterId;
    const target = savedRatio(id);
    const targetAnchor = savedAnchor(id);
    const linkedId = `${chapterId}-${hash.slice(1)}`;
    const linked =
      isParagraphId(linkedId) && leftVisit.current !== visit ? { id: linkedId, within: 0 } : null;
    const following = linked !== null && offsetOfAnchor(linked) !== null;
    let taken = false;
    let last: { ratio: number; anchor: ParagraphAnchor | null } | null = null;
    let timer: ReturnType<typeof setTimeout> | undefined;

    const apply = () => {
      if (taken) return;
      if (following) {
        window.scrollTo(0, offsetOfAnchor(linked) ?? 0);
        return;
      }
      if (target === null) return;
      const { scrollHeight } = document.documentElement;
      const offset =
        (targetAnchor && offsetOfAnchor(targetAnchor)) ??
        offsetFor(target, scrollHeight, window.innerHeight);
      window.scrollTo(0, offset);
    };
    const flush = () => {
      clearTimeout(timer);
      timer = undefined;
      if (last === null) return;
      savePosition(id, last.ratio, Date.now(), last.anchor);
      last = null;
      if (!following) return;
      leftVisit.current = visit;
      // Not through the router: that would be a new visit and move the page.
      if (window.location.hash === hash) {
        const { pathname, search } = window.location;
        window.history.replaceState(window.history.state, '', pathname + search);
      }
    };
    const onScroll = () => {
      if (following && !taken) return;
      last = {
        ratio: ratioOf(window.scrollY, document.documentElement.scrollHeight, window.innerHeight),
        anchor: anchorAtTop(),
      };
      timer ??= setTimeout(flush, SAVE_MS);
    };
    const onUser = () => {
      taken = true;
    };
    const onImage = (event: Event) => {
      if (event.target instanceof HTMLImageElement) apply();
    };
    const onHidden = () => {
      if (document.visibilityState === 'hidden') flush();
    };

    apply();
    window.addEventListener('scroll', onScroll, { passive: true });
    window.addEventListener('pagehide', flush);
    document.addEventListener('visibilitychange', onHidden);
    for (const name of USER_EVENTS) window.addEventListener(name, onUser, { passive: true });
    document.addEventListener('load', onImage, true);
    const settled = setTimeout(() => {
      document.removeEventListener('load', onImage, true);
    }, SETTLE_MS);

    return () => {
      clearTimeout(settled);
      document.removeEventListener('load', onImage, true);
      document.removeEventListener('visibilitychange', onHidden);
      window.removeEventListener('scroll', onScroll);
      window.removeEventListener('pagehide', flush);
      for (const name of USER_EVENTS) window.removeEventListener(name, onUser);
      flush();
    };
  }, [chapterId, ready, hash, visit]);
}
