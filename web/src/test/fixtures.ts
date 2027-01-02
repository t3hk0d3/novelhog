import type { Chapter, ChapterState, Config, ConfigItem, Novel, Settings } from '../api/client';

/** A fully populated novel; override only what a test cares about. */
export function makeNovel(overrides: Partial<Novel> = {}): Novel {
  return {
    id: 'NV000000000001',
    title: 'The Ninth Cartographer',
    host: 'royalroad.com',
    toc_url: 'https://royalroad.com/fiction/1',
    import_error: null,
    importing: false,
    cover_url: null,
    followed: true,
    syncing: false,
    refresh_interval: 3600,
    next_refresh_at: '2026-10-19T12:00:00.000Z',
    last_refreshed_at: null,
    total_pages: 0,
    downloaded_pages: 0,
    pending_pages: 0,
    error_pages: 0,
    new_pages: 0,
    created_at: '2026-10-19T10:00:00.000Z',
    updated_at: '2026-10-19T10:00:00.000Z',
    ...overrides,
  };
}

/** A downloaded chapter at `position`; override only what a test cares about. */
export function makeChapter(position: number, overrides: Partial<Chapter> = {}): Chapter {
  return {
    id: `CH${String(position).padStart(12, '0')}`,
    position,
    url: `https://royalroad.com/fiction/1/chapter/${String(position)}`,
    title: `Page ${String(position)}`,
    state: 'downloaded',
    error: null,
    error_at: null,
    has_images: false,
    released_at: '2026-10-01T10:00:00.000Z',
    queued_at: null,
    updated_at: '2026-10-01T10:00:00.000Z',
    ...overrides,
  };
}

/** Chapters 1..count; `states` maps a position to its state, everything else is downloaded. */
export function makeChapters(count: number, states: Record<number, ChapterState> = {}): Chapter[] {
  return Array.from({ length: count }, (_, i) =>
    makeChapter(i + 1, { state: states[i + 1] ?? 'downloaded' }),
  );
}

/** A /settings body; `webpush` overrides the Web Push channel. */
export function makeSettings(
  webpush: Partial<Settings['notifications']['channels']['webpush']> = {},
): Settings {
  return {
    notifications: {
      channels: { webpush: { enabled: true, vapid_public_key: 'BAUD', ...webpush } },
    },
    static_base_url: '/static',
    refresh_min_interval: 900,
    refresh_max_interval: 86400,
  };
}

type ConfigRow = [key: string, value: ConfigItem['value'], min: number | null, max: number | null];

const CONFIG_ROWS: ConfigRow[] = [
  ['refresh_min_interval', 21600, 900, 31536000],
  ['refresh_max_interval', 2592000, 900, 31536000],
  ['request_delay', 1, 0, 3600],
  ['max_toc_pages', 1000, 1, 100000],
  ['max_image_bytes', 2097152, 1024, 52428800],
  ['max_image_pixels', 40000000, 10000, 200000000],
  ['image_max_dimension', 1600, 0, 20000],
  ['vapid_subject', null, null, null],
  ['allowed_hosts', [], null, null],
  ['public_url', null, null, null],
  ['allow_private_fetch', false, null, null],
];
const READ_ONLY = ['allowed_hosts', 'public_url', 'allow_private_fetch'];

/** A /config body with every setting at its default; `overrides` change items by key. */
export function makeConfig(overrides: Record<string, Partial<ConfigItem>> = {}): Config {
  return {
    items: CONFIG_ROWS.map(([key, value, min, max]) => ({
      key,
      variable: `NOVELHOG_${key.toUpperCase()}`,
      value,
      default: value,
      source: 'default',
      editable: !READ_ONLY.includes(key),
      min,
      max,
      ...overrides[key],
    })),
  };
}
