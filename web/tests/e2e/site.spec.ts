import { expect, test, type Page } from "@playwright/test";
const API = "http://127.0.0.1:3000";
const count = /^[\d,]+ plates?\b/;
const total = async (p: Page) => Number((await p.getByText(count).first().innerText()).match(/[\d,]+/)![0].replaceAll(",", ""));
const first = (p: Page) => p.locator('main a[href^="/match/"]').first();

  test("home: choosing a year brings out its plate", async ({ page }) => {
    await page.goto("/");
    await expect(page.getByRole("heading", { level: 1 })).toContainText("printed in more than one case report");
    await expect(page.getByText("2,395 matches found among 396,562 articles")).toBeVisible();
  const tab = page.getByRole("tab", { selected: true }), before = await tab.getAttribute("id");
  await tab.press("ArrowRight");
  await expect(page.getByRole("tab", { selected: true })).not.toHaveAttribute("id", before!);
  await expect(page.getByRole("tabpanel").getByText(/^Fig\. 2\./)).toBeVisible();
});

test("list: search and filter, share the URL, step through matches, come back", async ({ page }) => {
  await page.goto("/findings");
  const all = await total(page);
  await page.getByRole("button", { name: /^Difference/ }).click();
  await page.getByRole("dialog").getByRole("button", { name: /is mirrored/ }).click();
  await expect(page).toHaveURL(/change=mirrored/);
  await expect.poll(() => total(page)).toBeLessThan(all);
  const mirrored = await total(page);
  await page.getByRole("searchbox").fill("cureus");
  await expect(page).toHaveURL(/q=cureus/);
  await expect.poll(() => total(page)).toBeLessThan(mirrored);
  const n = await total(page), plate = page.getByRole("heading", { level: 1, name: /^Plate [\d,]+$/ });
  await page.goto(page.url());
  expect(await total(page)).toBe(n);
  await first(page).click();
  await expect(plate).toBeVisible();
  await expect(page).toHaveURL(/[?&]n=1(&|$)/);
  await page.getByRole("link", { name: "Next plate" }).click();
  await expect(page).toHaveURL(/[?&]n=2(&|$)/);
  await page.goBack();
  await page.goBack();
  await expect(page).toHaveURL(/change=mirrored/);
});

test("match: landmarks, the four ways to lay one image on the other, zoom, then side by side again", async ({ page, isMobile }) => {
  await page.goto("/match/6662334-6704618");
  const features = page.getByTestId("features"), stack = page.getByTestId("stack"), mode = (name: string) => page.getByRole("radio", { name });
  await expect(features).toHaveCount(0);
  await page.getByRole("checkbox", { name: /landmarks/ }).check();
  await expect(features.locator("circle").first()).toBeAttached();
  await page.getByRole("checkbox", { name: "Line them up" }).check();
  await expect(features).toHaveCount(0);
  for (const name of ["Two inks", "Overlay", "Slider", "Blink"]) {
    await mode(name).check();
    await expect(stack.locator("img").first()).toBeAttached();
  }
  await mode("Overlay").check();
  await expect(page.getByRole("slider", { name: /Fade/ })).toBeVisible();
  await mode("Slider").check();
  await expect(page.getByRole("slider", { name: /dividing line/ })).toBeVisible();
  // Phones pinch instead: they have no zoom buttons.
  if (!isMobile) { await page.getByRole("button", { name: "Zoom in" }).click(); await expect(page.getByRole("button", { name: /^150%/ })).toBeVisible(); }
  await mode("Side by side").check();
  await expect(stack).toHaveCount(0);
  if (!isMobile) await expect(page.getByRole("button", { name: /^100%/ })).toBeDisabled();
  await page.locator('a[href^="/article/"]').first().click();
  await expect(page.getByRole("heading", { level: 2, name: /this article/ })).toBeVisible();
});

test("list: drag across the years, and arrow keys leaf through the plates", async ({ page, isMobile }) => {
  await page.goto("/findings");
  const all = await total(page), years = page.getByRole("group", { name: /Year of second printing/ }), box = (await years.boundingBox())!;
  if (isMobile) await years.getByRole("button", { name: /^2024/ }).press("Enter");
  else { await page.mouse.move(box.x + box.width * 0.05, box.y + 60); await page.mouse.down(); await page.mouse.move(box.x + box.width * 0.3, box.y + 60, { steps: 4 }); await page.mouse.up(); }
  await expect(page).toHaveURL(isMobile ? /from=2024&to=2024/ : /from=2018&to=2020/);
  await expect.poll(() => total(page)).toBeLessThan(all);
  await first(page).click();
  await expect(page).toHaveURL(/[?&]n=1(&|$)/);
  await expect(page.getByRole("heading", { level: 1, name: /^Plate/ })).toBeVisible();
  // The keys work once the page has come alive, which can take a moment.
  await expect(async () => { if (!/[?&]n=2(&|$)/.test(page.url())) await page.keyboard.press("ArrowRight"); await expect(page).toHaveURL(/[?&]n=2(&|$)/, { timeout: 4000 }); }).toPass({ timeout: 25000 });
});

test("parts: from the contents to a classified plate and its reasons", async ({ page }) => {
  await page.goto("/");
  const row = page.getByRole("navigation", { name: "Contents" }).getByRole("link", { name: /Different descriptions/ }), n = Number((await row.locator(".data").innerText()).replace(/\D/g, ""));
  await row.click();
  await expect(page).toHaveURL(/cat=r4/);
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Different descriptions");
  expect(await total(page)).toBe(n);
  await first(page).click();
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(/^Plate/);
  await expect(page.locator("main").getByRole("link", { name: "Different descriptions" })).toBeVisible();
  await expect(page.getByText(/Classified by hand/)).toBeVisible();
});

test("index: a journal leads to its plates", async ({ page }) => {
  await page.goto("/journals");
  const row = page.getByRole("link", { name: /^Cureus\s*[\d,]+$/ }), n = Number((await row.innerText()).replace(/\D/g, ""));
  await row.click();
  await expect(page).toHaveURL(/journal=Cureus/);
  expect(await total(page)).toBe(n);
});

test("no page scrolls sideways or logs an error", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  page.on("console", (m) => { if (m.type() === "error") errors.push(m.text()); });
  for (const p of ["/", "/findings", "/findings?view=table", "/journals", "/match/6662334-6704618", "/statistics", "/method", "/about", "/corrections"]) {
    await page.goto(p, { waitUntil: "load" });
    expect(await page.evaluate(() => document.documentElement.scrollWidth), p).toBeLessThanOrEqual(page.viewportSize()!.width);
  }
  expect(errors).toEqual([]);
});

test("the table agrees with the count, and the data is only on GitHub", async ({ page, request }) => {
  await page.goto("/findings?cat=rep&view=table");
  const n = await total(page);
  await expect(page.getByRole("row")).toHaveCount(Math.min(n, 100) + 1);
  await expect(page.getByRole("link", { name: "Data on GitHub" })).toHaveAttribute("href", /github\.com/);
  expect((await request.get(`${API}/findings/export.csv`)).status()).toBe(404);
});

test("empty lists, odd input, pages past the end, unknown addresses", async ({ page, request }) => {
  await page.goto("/findings?q=zzzzqqqq");
  await expect(page.getByText(/^Nothing fits/)).toBeVisible();
  await page.goto("/findings?cat=rep&page=9999");
  await expect(page).not.toHaveURL(/9999/);
  expect((await page.goto("/findings?q=%22%27*&from=x&group=;"))!.status()).toBe(200);
  for (const p of ["/nothing", "/match/1-1", "/article/PMC1"]) expect((await page.goto(p))!.status()).toBe(404);
  await expect(page.getByRole("heading", { level: 1 })).toContainText("nothing at this address");
  expect((await request.get(`${API}/images/full/000000000000000000000000.webp`)).status()).toBe(404);
});

test("rights: exact licence, notice above the images, side by side only under a no-derivatives licence", async ({ page }) => {
  await page.goto("/match/6049849-6069045");
  await expect(page.locator('a[rel~="license"]').first()).toHaveAttribute("href", /creativecommons\.org\/licenses\/[a-z-]+\/\d\.\d\/$/);
  await expect(page.getByRole("radio")).toHaveCount(1);
  await expect(page.getByRole("checkbox", { name: "Line them up" })).toHaveCount(0);
  const notice = (await page.getByText(/It is not a finding of misconduct by anyone/).boundingBox())!, image = (await page.locator("[data-pane]").first().boundingBox())!;
  expect(notice.y + notice.height).toBeLessThanOrEqual(image.y);
  await expect(page.getByRole("link", { name: /ask for removal/ })).toHaveAttribute("href", /^mailto:.+subject=Plate%208/);
});

test("rights: no image without a clear licence, printed credit at the top, unchecked plates are gone", async ({ page }) => {
  await page.goto("/match/1529359-3003013");
  await expect(page.locator("main img")).toHaveCount(0);
  await expect(page.getByText(/could not confirm that its licence/).first()).toBeVisible();
  await page.goto("/match/4032132-4581141");
  await expect(page.getByText(/^Printed with the later image: .*courtesy/)).toBeVisible();
  expect((await page.goto("/match/4546377-6198620"))!.status()).toBe(404);
  await page.goto("/corrections");
  await expect(page.locator('main a[href^="mailto:"]')).toBeVisible();
});

test("notices: a journal's correction is at the top, plates under a notice are gone, undated pairs have no order", async ({ page }) => {
  await page.goto("/match/4126353-4136538");
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Plate 1,129");
  await expect(page.locator("main").getByRole("link", { name: "Source named" })).toBeVisible();
  const notice = (await page.getByText(/^The journal has corrected the later article/).boundingBox())!, image = (await page.locator("[data-pane]").first().boundingBox())!;
  expect(notice.y).toBeLessThan(image.y);
  for (const id of ["4140854-4628960", "4630989-6194827"]) expect((await page.goto(`/match/${id}`))!.status()).toBe(404);
  await page.goto("/match/5007783-5007830");
  await expect(page.getByRole("group", { name: /^Image A\./ })).toBeVisible();
});
