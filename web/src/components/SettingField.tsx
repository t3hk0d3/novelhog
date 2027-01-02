import { useId } from 'react';
import type { ConfigItem } from '../api/client';
import { toText, type Edit, type SettingsField } from '../lib/settingsForm';

interface SettingFieldProps {
  field: SettingsField;
  item: ConfigItem;
  /** What the user did to the field, if anything; otherwise it shows the loaded value. */
  edit: Edit | undefined;
  problem: string | undefined;
  /** A remark below the field. */
  note?: string | undefined;
  onEdit: (edit: Edit) => void;
}

function status(item: ConfigItem, resetting: boolean): string {
  if (item.source === 'env') return `Set by ${item.variable}`;
  return item.source === 'database' && !resetting ? 'Saved here' : 'Default';
}

/** One row of the settings page: label, value with its unit, and where the value comes from. */
export function SettingField({ field, item, edit, problem, note, onEdit }: SettingFieldProps) {
  const id = useId();
  const resetting = edit !== undefined && 'reset' in edit;
  const unit = field.hint === undefined ? field.unit : `${field.unit ?? ''} (${field.hint})`;
  const describedBy = [
    unit === undefined ? null : `${id}-unit`,
    `${id}-status`,
    note === undefined ? null : `${id}-note`,
    problem === undefined ? null : `${id}-problem`,
  ];

  let text = toText(field.key, item.value);
  if (edit !== undefined) text = 'text' in edit ? edit.text : toText(field.key, item.default);

  return (
    <div
      role="group"
      aria-labelledby={`${id}-label`}
      className="grid gap-x-4 gap-y-1 py-3 sm:grid-cols-[minmax(0,1fr)_minmax(0,1fr)] sm:items-baseline"
    >
      {item.editable ? (
        <label id={`${id}-label`} htmlFor={id} className="text-sm font-semibold">
          {field.label}
        </label>
      ) : (
        <span id={`${id}-label`} className="text-sm font-semibold">
          {field.label}
        </span>
      )}
      <div className="flex min-w-0 flex-col gap-1">
        {item.editable ? (
          <div className="flex items-center gap-2">
            <input
              id={id}
              name={field.key}
              type="text"
              inputMode={item.min === null ? 'text' : 'decimal'}
              autoComplete="off"
              placeholder={item.min === null ? 'mailto:you@example.com' : undefined}
              value={text}
              readOnly={item.source === 'env'}
              aria-invalid={problem !== undefined}
              aria-describedby={describedBy.filter((part) => part !== null).join(' ')}
              onChange={(event) => {
                onEdit({ text: event.target.value });
              }}
              className={`min-h-11 scroll-mt-4 scroll-mb-28 rounded-lg border px-3 py-2 text-base read-only:bg-transparent read-only:text-ink-muted ${
                item.min === null ? 'w-full' : 'w-32'
              } ${problem === undefined ? 'border-line' : 'border-danger'} bg-page`}
            />
            {unit !== undefined && (
              <span id={`${id}-unit`} className="text-sm text-ink-muted">
                {unit}
              </span>
            )}
          </div>
        ) : (
          <p className="break-words">{toText(field.key, item.value) || 'not set'}</p>
        )}
        {problem !== undefined && (
          <p id={`${id}-problem`} role="alert" className="text-sm font-semibold text-danger">
            {problem}
          </p>
        )}
        <div className="flex flex-wrap items-center gap-x-3 text-xs text-ink-muted">
          <span id={`${id}-status`} className="break-all">
            {status(item, resetting)}
          </span>
          {item.editable && item.source === 'database' && !resetting && (
            <button
              type="button"
              aria-label={`Use default for ${field.label}`}
              onClick={() => {
                onEdit({ reset: true });
              }}
              className="py-1 font-semibold text-accent underline"
            >
              Use default
            </button>
          )}
        </div>
        {note !== undefined && (
          <p id={`${id}-note`} className="text-xs text-ink-muted">
            {note}
          </p>
        )}
      </div>
    </div>
  );
}
