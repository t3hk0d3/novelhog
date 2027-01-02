import { describe, expect, it } from 'vitest';
import { makeConfig } from '../test/fixtures';
import { rangeProblem, readEdits, toText } from './settingsForm';

const NOTHING = { values: {}, problems: {} };

describe('toText', () => {
  it.each([
    ['refresh_min_interval', 21600, '6'],
    ['refresh_max_interval', 2592000, '30'],
    ['max_image_bytes', 2097152, '2'],
    ['max_image_pixels', 40000000, '40'],
    ['refresh_min_interval', 1000, '0.2778'],
    ['request_delay', 2.5, '2.5'],
    ['image_max_dimension', 0, '0'],
  ])('shows %s %d as %s', (key, value, text) => {
    expect(toText(key, value)).toBe(text);
  });

  it('shows an unset contact as an empty text', () => {
    expect(toText('vapid_subject', null)).toBe('');
  });
});

describe('readEdits', () => {
  it('returns changed numbers in base units', () => {
    const edits = {
      refresh_min_interval: { text: '12' },
      refresh_max_interval: { text: '60' },
      request_delay: { text: ' 2.5 ' },
      max_image_bytes: { text: '0.3' },
      max_image_pixels: { text: '50' },
    };
    expect(readEdits(makeConfig(), edits)).toEqual({
      values: {
        refresh_min_interval: 43200,
        refresh_max_interval: 5184000,
        request_delay: 2.5,
        max_image_bytes: 314573,
        max_image_pixels: 50000000,
      },
      problems: {},
    });
  });

  it('returns nothing without edits, even for a value that is not whole in its unit', () => {
    const config = makeConfig({ refresh_min_interval: { value: 1000, source: 'database' } });
    expect(readEdits(config, {})).toEqual(NOTHING);
  });

  it('returns nothing for text typed back to the loaded text', () => {
    const config = makeConfig({ refresh_min_interval: { value: 1000, source: 'database' } });
    expect(readEdits(config, { refresh_min_interval: { text: '0.2778' } })).toEqual(NOTHING);
  });

  it('returns nothing for other text with the loaded value', () => {
    expect(readEdits(makeConfig(), { refresh_min_interval: { text: '6.0' } })).toEqual(NOTHING);
  });

  it('returns null for a saved setting marked for reset', () => {
    const config = makeConfig({ max_toc_pages: { value: 7, source: 'database' } });
    expect(readEdits(config, { max_toc_pages: { reset: true } }).values).toEqual({
      max_toc_pages: null,
    });
  });

  it('returns nothing for a reset once the setting is no longer saved', () => {
    expect(readEdits(makeConfig(), { max_toc_pages: { reset: true } })).toEqual(NOTHING);
  });

  it('returns a changed contact without surrounding spaces', () => {
    const edits = { vapid_subject: { text: ' mailto:me@example.com ' } };
    expect(readEdits(makeConfig(), edits).values).toEqual({
      vapid_subject: 'mailto:me@example.com',
    });
  });

  it('returns null for an emptied contact when one is saved', () => {
    const config = makeConfig({
      vapid_subject: { value: 'mailto:me@example.com', source: 'database' },
    });
    expect(readEdits(config, { vapid_subject: { text: ' ' } }).values).toEqual({
      vapid_subject: null,
    });
  });

  it('returns nothing for an emptied contact when none is saved', () => {
    expect(readEdits(makeConfig(), { vapid_subject: { text: ' ' } })).toEqual(NOTHING);
  });

  it.each(['', '  ', 'soon', '2,5', 'Infinity'])('reports %j as not a number', (text) => {
    expect(readEdits(makeConfig(), { request_delay: { text } })).toEqual({
      values: {},
      problems: { request_delay: 'Enter a number' },
    });
  });
});

describe('rangeProblem', () => {
  const problem = (key: string, value: number | string | null) =>
    rangeProblem(makeConfig(), key, value);

  it('gives the accepted range in the unit of the field', () => {
    expect(problem('refresh_min_interval', 1)).toBe('Must be between 0.25 and 8760 hours');
    expect(problem('max_image_bytes', 104857600)).toBe('Must be between 0.001 and 50 MB');
    expect(problem('max_toc_pages', 0)).toBe('Must be between 1 and 100000');
  });

  it('is null for a value inside the range, a reset and a setting without one', () => {
    expect(problem('refresh_min_interval', 900)).toBeNull();
    expect(problem('refresh_min_interval', null)).toBeNull();
    expect(problem('vapid_subject', 'nobody')).toBeNull();
  });
});
