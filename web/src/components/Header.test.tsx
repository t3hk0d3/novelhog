import { render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router';
import { describe, expect, it } from 'vitest';
import { Header } from './Header';

function renderHeader(props: Parameters<typeof Header>[0] = {}) {
  return render(
    <MemoryRouter>
      <Header {...props} />
    </MemoryRouter>,
  );
}

describe('Header', () => {
  it('is a banner with a brand link to the library', () => {
    renderHeader();
    expect(screen.getByRole('banner')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'novelhog' })).toHaveAttribute('href', '/');
  });

  it('shows the theme switcher', () => {
    renderHeader();
    expect(screen.getByRole('button', { name: /^Theme: / })).toBeInTheDocument();
  });

  it('links to the settings page', () => {
    renderHeader();
    expect(screen.getByRole('link', { name: 'Settings' })).toHaveAttribute('href', '/settings');
  });

  it('orders the controls: add novel, settings, theme switcher, then the bell', () => {
    renderHeader({
      addNovel: <button>Add novel</button>,
      bell: <button>Bell</button>,
    });
    const names = [...screen.getByRole('banner').querySelectorAll('a, button')].map(
      (control) => control.getAttribute('aria-label') ?? control.textContent,
    );
    expect(names).toEqual(['novelhog', 'Add novel', 'Settings', 'Theme: System', 'Bell']);
  });
});
