import type { Config, ConfigItem, ConfigValues } from '../api/client';

/** How the page shows one setting: in `unit`, which is `factor` of the API's base unit. */
export interface SettingsField {
  key: string;
  label: string;
  unit?: string;
  /** What a special value means. */
  hint?: string;
  placeholder?: string;
  factor?: number;
}

export interface SettingsGroup {
  title: string;
  fields: SettingsField[];
}

export const GROUPS: SettingsGroup[] = [
  {
    title: 'Refreshing',
    fields: [
      {
        key: 'refresh_min_interval',
        label: 'Check for new chapters at most every',
        unit: 'hours',
        factor: 3600,
      },
      {
        key: 'refresh_max_interval',
        label: 'Check for new chapters at least every',
        unit: 'days',
        factor: 86400,
      },
    ],
  },
  {
    title: 'Downloading',
    fields: [
      { key: 'request_delay', label: 'Pause between requests', unit: 'seconds' },
      { key: 'max_toc_pages', label: 'Table of contents pages per sync' },
    ],
  },
  {
    title: 'Images',
    fields: [
      { key: 'max_image_bytes', label: 'Largest download', unit: 'MB', factor: 1048576 },
      { key: 'max_image_pixels', label: 'Largest image', unit: 'megapixels', factor: 1000000 },
      { key: 'image_max_dimension', label: 'Shrink to', unit: 'px', hint: '0 = off' },
    ],
  },
  {
    title: 'Notifications',
    fields: [
      { key: 'vapid_subject', label: 'Push contact', placeholder: 'mailto:you@example.com' },
      { key: 'public_url', label: 'Public URL', placeholder: 'https://novels.example.com' },
    ],
  },
  {
    title: 'Access',
    fields: [
      { key: 'allowed_hosts', label: 'Allowed hosts' },
      { key: 'allow_private_fetch', label: 'Private network' },
    ],
  },
];

const FIELDS = new Map(GROUPS.flatMap((group) => group.fields).map((field) => [field.key, field]));
/** The only number that may have decimals in its base unit. */
const FRACTIONAL = 'request_delay';

/** What the user did to one field since the settings were loaded or saved. */
export type Edit = { text: string } | { reset: true };
export type Edits = Partial<Record<string, Edit>>;

const factorOf = (key: string): number => FIELDS.get(key)?.factor ?? 1;

/** A setting's value in its friendly unit, with at most four decimals; '' when unset. */
export function toText(key: string, value: ConfigItem['value']): string {
  if (value === null) return '';
  if (typeof value === 'number') return String(Number((value / factorOf(key)).toFixed(4)));
  if (typeof value === 'boolean') return value ? 'allowed' : 'blocked';
  return Array.isArray(value) ? value.join(', ') : value;
}

/**
 * The changes to send, in base units, and the fields that cannot be read.
 *
 * Edits that change nothing are left out. The server owns the ranges and reports values outside.
 */
export function readEdits(
  config: Config,
  edits: Edits,
): { values: ConfigValues; problems: Record<string, string> } {
  const values: ConfigValues = {};
  const problems: Record<string, string> = {};
  for (const item of config.items) {
    const { key } = item;
    const edit = edits[key];
    if (edit === undefined) continue;
    const text = 'reset' in edit ? null : edit.text.trim();
    const isNumber = item.min !== null;
    if (text === null || (text === '' && !isNumber)) {
      if (item.source === 'database') values[key] = null;
      continue;
    }
    if (text === toText(key, item.value)) continue;
    if (!isNumber) {
      values[key] = text;
      continue;
    }
    const typed = Number(text);
    if (text === '' || !Number.isFinite(typed)) {
      problems[key] = 'Enter a number';
      continue;
    }
    const scaled = typed * factorOf(key);
    const value = key === FRACTIONAL ? scaled : Math.round(scaled);
    if (value !== item.value) values[key] = value;
  }
  return { values, problems };
}

/**
 * Why the server refused `value`, if it is outside the range the server gave for the setting. The
 * server's own message has the range in base units; this one has it in the unit of the field.
 */
export function rangeProblem(
  config: Config,
  key: string,
  value: ConfigValues[string] | undefined,
): string | null {
  const item = config.items.find((candidate) => candidate.key === key);
  if (typeof value !== 'number' || item === undefined) return null;
  const { min, max } = item;
  if (min === null || max === null || (min <= value && value <= max)) return null;
  const unit = FIELDS.get(key)?.unit;
  const range = `Must be between ${toText(key, min)} and ${toText(key, max)}`;
  return unit === undefined ? range : `${range} ${unit}`;
}
