import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useRef, useState, type SubmitEvent } from 'react';
import { api, ApiError, type Config, type ConfigItem, type ConfigValues } from '../api/client';
import { ConnectionStatus } from '../components/ConnectionStatus';
import { SettingField } from '../components/SettingField';
import { useToast } from '../components/Toast';
import { useDocumentTitle } from '../hooks/useDocumentTitle';
import { useLiveReady } from '../hooks/useLiveEvents';
import { errorMessage } from '../lib/errors';
import { GROUPS, rangeProblem, readEdits, type Edit, type Edits } from '../lib/settingsForm';

const SAVED = 'Saved. The worker uses the new settings from its next task.';
const PUSH_NOTE = 'Push notifications also need the public URL.';
const PUBLIC_URL_NOTE =
  'The address notifications open. To open novelhog under this name, also add the name to NOVELHOG_ALLOWED_HOSTS where novelhog is installed.';
const ACCESS_NOTE =
  'These protect novelhog and your network. novelhog has no login, so they can only be changed with environment variables.';

type Problems = Partial<Record<string, string>>;

/** A remark below the setting `key`, where its value alone could mislead. */
function noteFor(key: string, publicUrl: ConfigItem | undefined): string | undefined {
  if (key === 'vapid_subject' && publicUrl?.value === null) return PUSH_NOTE;
  // The host check trusts a public URL only from the environment.
  if (key === 'public_url' && publicUrl?.source !== 'env') return PUBLIC_URL_NOTE;
  return undefined;
}

/** The settings page (`/settings`): what the server uses, and the values it may save. */
export function Settings() {
  useDocumentTitle('Settings');
  const config = useQuery({
    queryKey: ['config'],
    queryFn: api.getConfig,
    enabled: useLiveReady(),
  });
  return (
    <section className="flex flex-1 flex-col">
      <h1 className="mb-4 text-2xl font-bold">Settings</h1>
      <ConnectionStatus />
      {config.isLoadingError && (
        <div className="flex flex-col items-start gap-3">
          <p role="alert" className="text-danger">
            {errorMessage(config.error)}
          </p>
          <button
            type="button"
            onClick={() => void config.refetch()}
            className="min-h-11 rounded-lg border border-line px-4 font-semibold"
          >
            Try again
          </button>
        </div>
      )}
      {config.data && <SettingsForm config={config.data} />}
    </section>
  );
}

/**
 * The form holds only what the user changed (`edits`); every other field shows the loaded value,
 * so a refetch updates those and leaves typed text alone.
 */
function SettingsForm({ config }: { config: Config }) {
  const client = useQueryClient();
  const toast = useToast();
  const form = useRef<HTMLFormElement>(null);
  const [edits, setEdits] = useState<Edits>({});
  const [problems, setProblems] = useState<Problems>({});
  const items = new Map(config.items.map((item) => [item.key, item]));
  const pending = readEdits(config, edits);
  const changed = Object.keys({ ...pending.values, ...pending.problems }).length > 0;

  /** Shows the messages and moves to the first one, which may be off screen. */
  function report(found: Problems) {
    setProblems(found);
    const first = config.items.find((item) => found[item.key] !== undefined);
    const input = first && form.current?.elements.namedItem(first.key);
    if (input instanceof HTMLElement) input.focus();
  }

  const save = useMutation({
    mutationFn: ({ values }: { values: ConfigValues; sent: Edits }) => api.updateConfig(values),
    onSuccess: async (saved, { sent }) => {
      await client.cancelQueries({ queryKey: ['config'] }); // it may hold the values from before
      client.setQueryData(['config'], saved);
      // Keep what was typed while the request ran.
      setEdits((now) =>
        Object.fromEntries(Object.entries(now).filter(([key, edit]) => edit !== sent[key])),
      );
      setProblems({});
      toast.show(SAVED);
      void client.invalidateQueries({ queryKey: ['settings'] });
    },
    onError: (error, { values }) => {
      const key = error instanceof ApiError ? error.details?.key : undefined;
      if (typeof key === 'string' && items.get(key)?.editable) {
        report({ [key]: rangeProblem(config, key, values[key]) ?? error.message });
      } else {
        toast.show(errorMessage(error));
      }
    },
  });

  function submit(event: SubmitEvent) {
    event.preventDefault();
    if (!changed || save.isPending) return;
    report(pending.problems);
    if (Object.keys(pending.problems).length === 0) {
      save.mutate({ values: pending.values, sent: edits });
    }
  }

  function change(key: string, edit: Edit) {
    setEdits((now) => ({ ...now, [key]: edit }));
    setProblems((now) => ({ ...now, [key]: undefined }));
  }

  return (
    <form ref={form} noValidate onSubmit={submit} className="flex flex-1 flex-col gap-4">
      {GROUPS.map((group) => (
        <section key={group.title} className="rounded-xl border border-line bg-surface p-4">
          <h2 className="text-lg font-semibold">{group.title}</h2>
          {group.title === 'Access' && <p className="mt-1 text-sm text-ink-muted">{ACCESS_NOTE}</p>}
          <div className="divide-y divide-line">
            {group.fields.map((field) => {
              const item = items.get(field.key);
              if (item === undefined) return null;
              return (
                <SettingField
                  key={field.key}
                  field={field}
                  item={item}
                  edit={edits[field.key]}
                  problem={problems[field.key]}
                  note={noteFor(field.key, items.get('public_url'))}
                  onEdit={(edit) => {
                    change(field.key, edit);
                  }}
                />
              );
            })}
          </div>
        </section>
      ))}
      <div className="sticky bottom-0 -mx-4 mt-auto flex justify-end gap-2 border-t border-line bg-page px-4 py-3">
        <button
          type="button"
          disabled={!changed}
          onClick={() => {
            setEdits({});
            setProblems({});
          }}
          className="min-h-11 px-4 font-semibold disabled:opacity-60"
        >
          Discard
        </button>
        <button
          type="submit"
          disabled={!changed || save.isPending}
          className="min-h-11 rounded-lg bg-accent px-6 font-semibold text-accent-ink disabled:opacity-60"
        >
          Save
        </button>
      </div>
    </form>
  );
}
