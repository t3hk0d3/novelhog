import { describe, expect, it } from 'vitest';
import { shortHash } from './paragraphIds';

describe('shortHash', () => {
  it.each([
    ['', '811c9dc5'],
    ['a', 'e40c292c'],
    ['foobar', 'bf9cf968'],
    ['他敲了两次门', '141ca93c'],
  ])('is the 32-bit FNV-1a of %j', (text, hash) => {
    expect(shortHash(text)).toBe(hash);
  });
});
