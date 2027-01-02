import type { ReactNode } from 'react';

interface IconProps {
  name?: string;
  className?: string;
  children: ReactNode;
}

function Svg({ name, className, children }: IconProps) {
  return (
    <svg
      viewBox="0 0 24 24"
      width="20"
      height="20"
      fill="none"
      stroke="currentColor"
      strokeWidth="2"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      data-icon={name}
      className={className}
    >
      {children}
    </svg>
  );
}

export function MonitorIcon() {
  return (
    <Svg name="monitor">
      <rect x="3" y="4" width="18" height="12" rx="2" />
      <path d="M8 20h8M12 16v4" />
    </Svg>
  );
}

export function SunIcon() {
  return (
    <Svg name="sun">
      <circle cx="12" cy="12" r="4" />
      <path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4" />
    </Svg>
  );
}

export function MoonIcon() {
  return (
    <Svg name="moon">
      <path d="M21 12.8A9 9 0 1 1 11.2 3 7 7 0 0 0 21 12.8z" />
    </Svg>
  );
}

export function CheckIcon() {
  return (
    <Svg name="check" className="size-4">
      <path d="M5 12l5 5 9-10" />
    </Svg>
  );
}

export function ChevronLeftIcon() {
  return (
    <Svg name="chevron-left">
      <path d="M15 5l-7 7 7 7" />
    </Svg>
  );
}

export function ChevronRightIcon() {
  return (
    <Svg name="chevron-right">
      <path d="M9 5l7 7-7 7" />
    </Svg>
  );
}

export function CopyIcon() {
  return (
    <Svg name="copy">
      <rect x="9" y="9" width="11" height="11" rx="2" />
      <path d="M5 15V6a2 2 0 0 1 2-2h8" />
    </Svg>
  );
}

export function ExternalLinkIcon() {
  return (
    <Svg name="external-link">
      <path d="M14 4h6v6M20 4l-9 9M18 14v5a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1h5" />
    </Svg>
  );
}

const BELL_BODY = 'M6 9a6 6 0 0 1 12 0c0 6 2 7 2 7H4s2-1 2-7M10 20a2 2 0 0 0 4 0';

export function BellIcon() {
  return (
    <Svg name="bell">
      <path d={BELL_BODY} />
    </Svg>
  );
}

export function BellFilledIcon() {
  return (
    <Svg name="bell-filled">
      <path d={BELL_BODY} fill="currentColor" />
    </Svg>
  );
}

/** A bell with a diagonal strike-through. */
export function BellOffIcon() {
  return (
    <Svg name="bell-off">
      <path d={BELL_BODY} />
      <path d="M3 3l18 18" />
    </Svg>
  );
}

export function PlusIcon({ className }: { className?: string } = {}) {
  return (
    <Svg name="plus" className={className}>
      <path d="M12 5v14M5 12h14" />
    </Svg>
  );
}

/** A gear. */
export function SettingsIcon() {
  return (
    <Svg name="settings">
      <circle cx="12" cy="12" r="3" />
      <path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-2.8 1.18V21a2 2 0 1 1-4 0v-.09a1.65 1.65 0 0 0-2.9-1.08l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06a1.65 1.65 0 0 0-1.18-2.8H3a2 2 0 1 1 0-4h.09a1.65 1.65 0 0 0 1.08-2.9l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06a1.65 1.65 0 0 0 2.8-1.18V3a2 2 0 1 1 4 0v.09a1.65 1.65 0 0 0 2.8 1.18l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06a1.65 1.65 0 0 0 1.18 2.8H21a2 2 0 1 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z" />
    </Svg>
  );
}

export function CloseIcon() {
  return (
    <Svg name="close">
      <path d="M6 6l12 12M18 6L6 18" />
    </Svg>
  );
}

/** A raised hand: "stop", for the ends of the book. */
export function HandIcon() {
  return (
    <Svg name="hand">
      <path d="M18 11V6a2 2 0 0 0-4 0" />
      <path d="M14 10V4a2 2 0 0 0-4 0v6" />
      <path d="M10 10.5V6a2 2 0 0 0-4 0v8" />
      <path d="M18 8a2 2 0 1 1 4 0v6a8 8 0 0 1-8 8h-2c-2.8 0-4.5-.86-5.99-2.34l-3.6-3.6a2 2 0 0 1 2.83-2.82L7 15" />
    </Svg>
  );
}

export function DownloadIcon() {
  return (
    <Svg name="download">
      <path d="M12 4v11M7 11l5 5 5-5M5 20h14" />
    </Svg>
  );
}

export function RetryIcon() {
  return (
    <Svg name="retry">
      <path d="M20 12a8 8 0 1 1-2.6-5.9M20 4v5h-5" />
    </Svg>
  );
}
