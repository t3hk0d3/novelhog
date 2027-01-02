import { QueryClient } from '@tanstack/react-query';
import { act, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import type { Config } from '../api/client';
import { App } from '../App';
import { FakeEventSource } from '../test/FakeEventSource';
import { makeConfig } from '../test/fixtures';
import { testClient } from '../test/render';

// The push state (and its /settings request) is not under test here.
vi.mock('../hooks/usePush', () => ({
  usePush: () => ({ status: 'hidden', busy: false, subscribe: vi.fn(), unsubscribe: vi.fn() }),
}));

const SHORTEST = 'Check for new chapters at most every';
const LONGEST = 'Check for new chapters at least every';
const DELAY = 'Pause between requests';
const PAGES = 'Table of contents pages per sync';
const CONTACT = 'Push contact';
const PUBLIC_URL = 'Public URL';

type Reply = () => Response | Promise<Response>;

/** What the fake server answers; tests replace either while the page is open. */
let onGet: Reply;
let onPatch: Reply;
/** The `values` of every PATCH, in order. */
let sent: unknown[];
let requests: string[];
let client: QueryClient;

const ok = (config: Config): Reply => {
  return () => Response.json(config);
};
const fails = (status: number, error: Record<string, unknown>): Reply => {
  return () => Response.json({ error }, { status });
};

beforeEach(() => {
  document.title = 'novelhog';
  localStorage.clear();
  FakeEventSource.instances = [];
  sent = [];
  requests = [];
  onGet = ok(makeConfig());
  onPatch = ok(makeConfig());
  client = testClient();
  vi.stubGlobal('EventSource', FakeEventSource);
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string, init?: RequestInit) => {
      requests.push(`${init?.method ?? 'GET'} ${url}`);
      if (init?.method !== 'PATCH') return onGet();
      sent.push((JSON.parse(init.body as string) as { values: unknown }).values);
      return onPatch();
    }),
  );
});

afterEach(() => {
  vi.unstubAllGlobals();
});

function mount() {
  render(
    <MemoryRouter initialEntries={['/settings']}>
      <App queryClient={client} />
    </MemoryRouter>,
  );
}

function ready() {
  act(() => {
    FakeEventSource.instances[0]?.emit('ready');
  });
}

/** Opens the page on `config` and waits for its fields. */
async function open(config: Config = makeConfig()) {
  onGet = ok(config);
  mount();
  ready();
  await screen.findByRole('textbox', { name: DELAY });
}

const field = (name: string) => screen.getByRole('textbox', { name });
const button = (name: string) => screen.getByRole('button', { name });
/** The row (label, input, status) of the setting called `label`. */
const row = (label: string) => screen.getByRole('group', { name: label });

async function retype(name: string, text: string) {
  await userEvent.clear(field(name));
  if (text !== '') await userEvent.type(field(name), text);
}

describe('Settings (rendered through App at /settings)', () => {
  describe('loading', () => {
    it('waits for the live stream before it requests the settings', async () => {
      mount();
      expect(requests).toEqual([]);
      ready();
      await screen.findByRole('textbox', { name: DELAY });
      expect(requests).toEqual(['GET /api/v1/config']);
    });

    it('shows the groups in order', async () => {
      await open();
      const titles = screen.getAllByRole('heading', { level: 2 }).map((h) => h.textContent);
      expect(titles).toEqual(['Refreshing', 'Downloading', 'Images', 'Notifications', 'Access']);
    });

    it('shows each value in its friendly unit', async () => {
      await open();
      expect(screen.getAllByRole('textbox').map((i) => (i as HTMLInputElement).value)).toEqual([
        '6',
        '30',
        '1',
        '1000',
        '2',
        '40',
        '1600',
        '',
        '',
      ]);
      expect(within(row(SHORTEST)).getByText('hours')).toBeInTheDocument();
      expect(within(row(LONGEST)).getByText('days')).toBeInTheDocument();
    });

    it('tells where each value comes from', async () => {
      await open(
        makeConfig({ request_delay: { source: 'database' }, max_toc_pages: { source: 'env' } }),
      );
      expect(within(row(SHORTEST)).getByText('Default')).toBeInTheDocument();
      expect(within(row(DELAY)).getByText('Saved here')).toBeInTheDocument();
      expect(within(row(PAGES)).getByText('Set by NOVELHOG_MAX_TOC_PAGES')).toBeInTheDocument();
    });

    it('makes only a setting from the environment read-only', async () => {
      await open(makeConfig({ max_toc_pages: { source: 'env' } }));
      expect(field(PAGES)).toHaveAttribute('readonly');
      expect(field(DELAY)).not.toHaveAttribute('readonly');
    });

    it('shows unset access settings without inputs', async () => {
      await open();
      expect(within(row('Allowed hosts')).getByText('not set')).toBeInTheDocument();
      expect(within(row('Private network')).getByText('blocked')).toBeInTheDocument();
      expect(within(row('Allowed hosts')).queryByRole('textbox')).not.toBeInTheDocument();
    });

    it('shows access settings that are set', async () => {
      await open(
        makeConfig({
          allowed_hosts: { value: ['a.test', 'b.test'], source: 'env' },
          allow_private_fetch: { value: true, source: 'env' },
        }),
      );
      expect(within(row('Allowed hosts')).getByText('a.test, b.test')).toBeInTheDocument();
      expect(within(row('Private network')).getByText('allowed')).toBeInTheDocument();
    });

    it('offers "Use default" only for saved settings', async () => {
      await open(
        makeConfig({ request_delay: { source: 'database' }, max_toc_pages: { source: 'env' } }),
      );
      expect(screen.getAllByRole('button', { name: /^Use default/ })).toHaveLength(1);
      expect(within(row(DELAY)).getByRole('button', { name: /^Use default/ })).toBeInTheDocument();
    });

    it('names the browser tab', async () => {
      await open();
      expect(document.title).toBe('Settings · novelhog');
    });

    it('shows a failure and loads again on "Try again"', async () => {
      onGet = fails(500, { code: 'internal_error', message: 'boom' });
      mount();
      ready();
      expect(await screen.findByRole('alert')).toHaveTextContent('boom');
      onGet = ok(makeConfig());
      await userEvent.click(button('Try again'));
      expect(await screen.findByRole('textbox', { name: DELAY })).toHaveValue('1');
    });
  });

  describe('editing', () => {
    it('disables Save and Discard while nothing has changed', async () => {
      await open();
      expect(button('Save')).toBeDisabled();
      expect(button('Discard')).toBeDisabled();
      await retype(DELAY, '1');
      expect(button('Save')).toBeDisabled();
    });

    it('enables both after a change, and Discard restores the loaded value', async () => {
      await open();
      await retype(DELAY, '5');
      expect(button('Save')).toBeEnabled();
      await userEvent.click(button('Discard'));
      expect(field(DELAY)).toHaveValue('1');
      expect(button('Discard')).toBeDisabled();
    });

    it('keeps typed text through a refetch and updates the other fields', async () => {
      await open();
      await retype(DELAY, '5');
      onGet = ok(makeConfig({ request_delay: { value: 3 }, max_toc_pages: { value: 7 } }));
      await act(() => client.invalidateQueries());
      await waitFor(() => {
        expect(field(PAGES)).toHaveValue('7');
      });
      expect(field(DELAY)).toHaveValue('5');
    });

    it('reports a blank number on Save, moves to it and sends nothing', async () => {
      await open();
      await retype(DELAY, '');
      await userEvent.click(button('Save'));
      expect(within(row(DELAY)).getByRole('alert')).toHaveTextContent('Enter a number');
      expect(field(DELAY)).toHaveAccessibleDescription(/Enter a number/);
      expect(field(DELAY)).toBeInvalid();
      expect(field(DELAY)).toHaveFocus();
      expect(sent).toEqual([]);
    });

    it('drops the message once the field is edited', async () => {
      await open();
      await retype(DELAY, '');
      await userEvent.click(button('Save'));
      await userEvent.type(field(DELAY), '4');
      expect(screen.queryByRole('alert')).not.toBeInTheDocument();
    });

    it('notes that push also needs the public URL, while that is not set', async () => {
      await open();
      expect(within(row(CONTACT)).getByText(/need the public URL/)).toBeInTheDocument();
    });

    it('leaves the note out once the public URL is set', async () => {
      await open(makeConfig({ public_url: { value: 'https://n.test', source: 'env' } }));
      expect(within(row(CONTACT)).queryByText(/need the public URL/)).not.toBeInTheDocument();
    });

    it('notes that a saved public URL does not open novelhog under that name', async () => {
      await open();
      expect(field(PUBLIC_URL)).toHaveAccessibleDescription(/NOVELHOG_ALLOWED_HOSTS/);
    });

    it('leaves that note out for a public URL from the environment', async () => {
      await open(makeConfig({ public_url: { value: 'https://n.test', source: 'env' } }));
      expect(field(PUBLIC_URL)).toHaveAttribute('readonly');
      expect(field(PUBLIC_URL)).not.toHaveAccessibleDescription(/NOVELHOG_ALLOWED_HOSTS/);
    });

    it('shows an example for each text field', async () => {
      await open();
      expect(field(CONTACT)).toHaveAttribute('placeholder', 'mailto:you@example.com');
      expect(field(PUBLIC_URL)).toHaveAttribute('placeholder', 'https://novels.example.com');
    });
  });

  describe('saving', () => {
    it('sends only the changed settings, in base units', async () => {
      await open();
      await retype(SHORTEST, '12');
      await retype(CONTACT, 'mailto:me@example.com');
      await userEvent.click(button('Save'));
      expect(sent).toEqual([
        { refresh_min_interval: 43200, vapid_subject: 'mailto:me@example.com' },
      ]);
    });

    it('sends a public URL as typed', async () => {
      await open();
      await retype(PUBLIC_URL, 'https://n.test');
      await userEvent.click(button('Save'));
      expect(sent).toEqual([{ public_url: 'https://n.test' }]);
    });

    it('sends null for "Use default", after showing the default', async () => {
      await open(makeConfig({ request_delay: { value: 5, source: 'database' } }));
      await userEvent.click(within(row(DELAY)).getByRole('button', { name: /^Use default/ }));
      expect(field(DELAY)).toHaveValue('1');
      await userEvent.click(button('Save'));
      expect(sent).toEqual([{ request_delay: null }]);
    });

    it('shows the returned values, says so and disables Save', async () => {
      await open();
      onPatch = ok(makeConfig({ request_delay: { value: 5, source: 'database' } }));
      await retype(DELAY, '5.0');
      await userEvent.click(button('Save'));
      expect(
        await screen.findByText('Saved. The worker uses the new settings from its next task.'),
      ).toBeInTheDocument();
      expect(field(DELAY)).toHaveValue('5');
      expect(within(row(DELAY)).getByText('Saved here')).toBeInTheDocument();
      expect(button('Save')).toBeDisabled();
    });

    it('invalidates the settings query', async () => {
      await open();
      client.setQueryData(['settings'], {});
      await retype(DELAY, '5');
      await userEvent.click(button('Save'));
      await waitFor(() => {
        expect(client.getQueryState(['settings'])?.isInvalidated).toBe(true);
      });
    });

    it('disables Save while the request runs and keeps what is typed meanwhile', async () => {
      await open();
      let respond: (response: Response) => void = () => undefined;
      onPatch = () =>
        new Promise((resolve) => {
          respond = resolve;
        });
      await retype(DELAY, '5');
      await userEvent.click(button('Save'));
      expect(button('Save')).toBeDisabled();
      await retype(PAGES, '7');
      respond(Response.json(makeConfig({ request_delay: { value: 5, source: 'database' } })));
      await screen.findByText(/^Saved\./);
      expect(field(PAGES)).toHaveValue('7');
      expect(button('Save')).toBeEnabled();
    });

    it.each([
      [422, 'invalid_setting', 'Must not be above the longest refresh interval'],
      [409, 'setting_locked', 'This setting is set by NOVELHOG_REFRESH_MIN_INTERVAL'],
    ])('shows a %d beside its field and keeps every edit', async (status, code, message) => {
      await open();
      onPatch = fails(status, { code, message, details: { key: 'refresh_min_interval' } });
      await retype(SHORTEST, '900');
      await retype(DELAY, '5');
      await userEvent.click(button('Save'));
      expect(await within(row(SHORTEST)).findByRole('alert')).toHaveTextContent(message);
      expect(field(SHORTEST)).toHaveValue('900');
      expect(field(SHORTEST)).toHaveFocus();
      expect(field(DELAY)).toHaveValue('5');
    });

    it('gives a refused range in the unit of the field', async () => {
      await open();
      onPatch = fails(422, {
        code: 'invalid_setting',
        message: 'Must be between 900 and 31536000',
        details: { key: 'refresh_min_interval' },
      });
      await retype(SHORTEST, '0.1');
      await userEvent.click(button('Save'));
      expect(await within(row(SHORTEST)).findByRole('alert')).toHaveTextContent(
        'Must be between 0.25 and 8760 hours',
      );
    });

    it('shows a toast for any other failure and keeps every edit', async () => {
      await open();
      onPatch = () => Promise.reject(new TypeError('Failed to fetch'));
      await retype(DELAY, '5');
      await userEvent.click(button('Save'));
      expect(await screen.findByText('Failed to fetch')).toBeInTheDocument();
      expect(field(DELAY)).toHaveValue('5');
      expect(button('Save')).toBeEnabled();
    });
  });
});
