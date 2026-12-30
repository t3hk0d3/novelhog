import { expect, test, type Page } from '@playwright/test';

// The fake backend's chapter 5 is the long one: images above and between its paragraphs.
const CHAPTER = 5;

interface NovelSummary {
  id: string;
}

test.beforeEach(async ({ request }) => {
  const response = await request.get('/api/v1/novels');
  expect(response.ok()).toBe(true);
  for (const novel of (await response.json()) as NovelSummary[]) {
    expect((await request.delete(`/api/v1/novels/${novel.id}`)).ok()).toBe(true);
  }
});

/** Adds the fake novel and downloads its long chapter through the API; returns its page. */
async function downloadedChapter(request: Page['request'], name: string): Promise<string> {
  const created = await request.post('/api/v1/novels', {
    data: { toc_url: `https://fake.test/${name}-position` },
  });
  expect(created.ok()).toBe(true);
  const { id } = (await created.json()) as NovelSummary;
  let chapterId = '';
  const chapter = async () => {
    const list = await request.get(
      `/api/v1/novels/${id}/chapters?offset=${String(CHAPTER - 1)}&limit=1`,
    );
    return ((await list.json()) as { items: { id: string; state: string }[] }).items[0];
  };
  await expect.poll(async () => (await chapter())?.state).toBe('not_requested');
  const queued = await request.patch(`/api/v1/novels/${id}/chapters`, {
    data: { state: 'pending', chapters: [CHAPTER] },
  });
  expect(queued.ok()).toBe(true);
  await expect
    .poll(async () => {
      const item = await chapter();
      chapterId = item?.id ?? '';
      return item?.state;
    })
    .toBe('downloaded');
  return `/novels/${id}/chapters/${chapterId}`;
}

/** How far the paragraph's top is from the top of the window (px). */
const topOf = (page: Page, id: string) =>
  page
    .locator(`[data-paragraph-id="${id}"]`)
    .evaluate((element) => Math.round(element.getBoundingClientRect().top));

test('a chapter reopens at the same paragraph after the text was laid out anew', async ({
  page,
}, info) => {
  await page.setViewportSize({ width: 700, height: 300 });
  await page.goto(await downloadedChapter(page.request, info.project.name));
  const paragraphs = page.locator('[data-paragraph-id]');
  await expect(paragraphs.first()).toBeVisible();
  const ids = await paragraphs.evaluateAll((all) =>
    all.map((element) => element.getAttribute('data-paragraph-id') ?? ''),
  );
  expect(new Set(ids).size).toBe(ids.length);
  const target = ids[Math.floor(ids.length / 2)] ?? '';

  await paragraphs.nth(Math.floor(ids.length / 2)).evaluate((element) => {
    window.scrollTo(0, window.scrollY + element.getBoundingClientRect().top);
  });
  await expect
    .poll(() => page.evaluate(() => localStorage.getItem('novelhog.reader.positions')))
    .toContain(target);

  await page.setViewportSize({ width: 360, height: 300 });
  await page.evaluate(() => {
    localStorage.setItem('novelhog.reader', JSON.stringify({ fontSize: 'xlarge' }));
  });
  await page.reload();
  await expect(paragraphs.first()).toBeVisible();
  await expect.poll(async () => Math.abs(await topOf(page, target))).toBeLessThanOrEqual(2);
});

test('an address with a paragraph hash opens there, and a reload keeps the place read since', async ({
  page,
}, info) => {
  await page.setViewportSize({ width: 360, height: 300 });
  const address = await downloadedChapter(page.request, `${info.project.name}-link`);
  await page.goto(address);
  const paragraphs = page.locator('[data-paragraph-id]');
  await expect(paragraphs.first()).toBeVisible();
  const ids = await paragraphs.evaluateAll((all) =>
    all.map((element) => element.getAttribute('data-paragraph-id') ?? ''),
  );
  const target = ids[Math.floor(ids.length / 2)] ?? '';

  const hash = target.split('-')[1] ?? '';

  // A changed `#` in the open page, as a followed link makes it.
  await page.evaluate((value) => {
    window.location.hash = value;
  }, hash);
  await expect.poll(async () => Math.abs(await topOf(page, target))).toBeLessThanOrEqual(1);

  // The same address opened anew, with the images still to load.
  await page.goto('/');
  await page.goto(`${address}#${hash}`);
  await expect(paragraphs.first()).toBeVisible();
  await expect.poll(async () => Math.abs(await topOf(page, target))).toBeLessThanOrEqual(1);

  // Reading on from there drops the `#`, so a reload does not go back to the link.
  await page.keyboard.press('PageUp');
  await expect.poll(() => new URL(page.url()).hash).toBe('');
  await expect.poll(() => page.evaluate(() => window.scrollY)).toBeGreaterThan(0);
  await page.waitForTimeout(600); // the scroll ends and is saved
  const top = await topOf(page, target);
  expect(top).toBeGreaterThan(50);
  await page.reload();
  await expect(paragraphs.first()).toBeVisible();
  await expect.poll(async () => Math.abs((await topOf(page, target)) - top)).toBeLessThanOrEqual(2);
});
