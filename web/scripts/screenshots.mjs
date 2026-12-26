import { chromium } from "@playwright/test";
import { mkdirSync } from "node:fs";
const [,, sizes, ...paths] = process.argv; mkdirSync("shots", { recursive: true });
const b = await chromium.launch(), W = { phone: [390, 844], tablet: [820, 1180], desktop: [1440, 900] };
for (const s of sizes.split(",")) { const c = await b.newContext({ viewport: { width: W[s][0], height: W[s][1] }, reducedMotion: "reduce" }); 
 for (const spec of paths) { const [p, name, mode] = spec.split("@"), pg = await c.newPage(); pg.on("console", (m) => m.type() === "error" && console.log(s, p, m.text().slice(0, 300))); pg.on("pageerror", (e) => console.log(s, p, "ERR", e.message.slice(0, 300)));
  await pg.goto("http://127.0.0.1:3000" + p); await pg.waitForLoadState("networkidle"); if (mode) { await (mode[0] === "~" ? pg.getByRole("button", { name: mode.slice(1) }) : mode[0] === "=" ? pg.getByRole("radio", { name: mode.slice(1) }) : pg.getByText(mode).first()).click({ timeout: 5000 }); await pg.waitForTimeout(300); }
  const o = await pg.evaluate(() => document.documentElement.scrollWidth - innerWidth); if (o > 0) console.log(s, p, "OVERFLOW", o);
  await pg.evaluate(async () => { for (let y = 0; y < document.body.scrollHeight; y += 600) { scrollTo(0, y); await new Promise((r) => setTimeout(r, 60)); } scrollTo(0, 0); }); await pg.waitForLoadState("networkidle");
  await pg.screenshot({ path: `shots/${name}-${s}.jpg`, type: "jpeg", quality: 70, fullPage: !mode }); await pg.close(); } await c.close(); }
await b.close();
