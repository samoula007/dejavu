# déjàvuproject: the website

Presents the image-reuse study and lets people explore every classified match. Part of the DejaVu repository: it reads the frozen classification from the private working file (set `FREEZE_DIR` to its folder; the build stops without it), and the images and article data from a detection run folder (`SOURCE_DIR`, default `../detection-run`). That folder is only read, never changed. The images, the database and the build output are never committed.

## Run it

Needs Node 22.18 or newer and about 2 GB of free disk.

```sh
npm install
npm run import         # reads ../detection-run, extracts the images, builds the site's data
npm run build:worker   # production build
npm start              # http://127.0.0.1:3000, only reachable from this computer
```

`npm run dev` starts the development version at the same address.
If the study is somewhere else: `SOURCE_DIR=/path/to/detection-run npm run import`.

## Choose what is shown

Edit **`content.yaml`**, then run:

```sh
npm run content
```

Reload the page: every page, count, chart and export follows. No new build is needed, and it works while the site is running
(pages may fail to load for a few seconds while the data is replaced).

```yaml
hide:                  # match IDs, articles, tiers, licences or statuses
  - 3542344-3588100
  - PMC3576294
  - layout
  - licence CC BY-NC-ND
  - false_positive
show:                  # exceptions
  - 5528423-6275374
confirmed:
  - 1529741-3063807
false_positive:
  - 5512090-7020006
notes:
  1529741-3063807: The later article credits the earlier one.
```

- The more specific rule wins: match, article, status, part, licence, tier.
- Everything not mentioned is shown as "unreviewed".
- A typo or unknown ID stops the command, names the line and changes nothing.
- **`reviewed:`** "Different descriptions" plates that only Astra classified stay off the site until they are listed here. List one after a person has checked it, or move it with `category:`. Then run `npm run content` and `scripts/public-data.ts`.
- Hidden matches are left out of the database completely, and their images are no longer served.
- `home:` picks the two examples on the home and method pages.

### The final classification

The seven parts, the notes under each plate, the curiosities and the numbers on the Method page all come from the study's final freeze. The freeze is private and never committed. Point `FREEZE_DIR` at it (or put it in `data/freeze`), then build:

```sh
FREEZE_DIR=/path/to/private/freeze npm run content
```

- `DejaVu_Final.csv` is checked against `SHA256SUMS`, and the command stops if it is missing. An unknown match, a duplicate or a missing column stops the command and changes nothing.
- **Left out:** false matches, through `hide` in `content.yaml`.
- **Held back:** matches the study flags for a further check of the source or the assignment, and matches whose reviewer leaves open whether the picture itself is the same. The command prints how many. List one under `show:` in `content.yaml` to bring it back.
- **Notes** are the reviewers' own words. Sentences that judge people or contain internal codes are dropped (`lib/freeze.ts`).
- The front page takes its examples only from Parts IV, V and VI (`EXAMPLES` in `lib/parts.ts`).
- To move one match yourself, use `category:` in `content.yaml`.

Project name, team, contact, citation and address (dejavuproject.org) are in **`site.config.ts`**. Anything in [brackets] still has to be filled in. Changing that file needs a new build.

## Licences

`licences.json` holds the exact licence of each article and any credit printed with a figure, read from PubMed Central by `node --no-warnings scripts/licences.ts`. The rules are in `lib/licences.ts` and `lib/site-data.ts`:

- No Creative Commons licence found, or a caption that names another owner or a permission: the plate is shown without images.
- No-derivatives licence on either image: side by side only. The aligned copies are not uploaded.
- Printed credits appear next to the category.

Changes made after publication are listed in `lib/corrections.ts`, which fills `/corrections`.

## Update the data

When the study output changes, run `npm run import` again. Images that are already converted are skipped, and `content.yaml` is never touched.

## Test

```sh
npm run typecheck
npm test               # importer, content file, search and filters
npm run test:e2e       # real browser, desktop and phone, against `npm start`
```

The browser tests need Chromium once: `npx playwright install chromium`.

## How it is put together

| Part | Where |
|---|---|
| Import: review files to `data/import.sqlite` and `data/images/` | `scripts/import.ts` |
| Content rules and classification to `data/site.sql` | `scripts/content.ts`, `lib/content.ts`, `lib/freeze.ts`, `lib/site-data.ts` |
| Load into the local copies of D1 and R2 (`.wrangler/`) | `scripts/load-local.ts` |
| Filters: URL, form and query | `lib/filters.ts` |
| The two images and their matching features | `components/figures.tsx` |
| Filter sentence and year scale | `components/filters.tsx` |
| Home page, plate page, timeline, gallery | `components/plates.tsx`, `components/timeline.tsx`, `components/cards.tsx` |
| Sentences written from the data | `lib/prose.ts` |
| Colours and type | the top of `app/globals.css` |

The site is a Next.js app in a Cloudflare Worker (through OpenNext). Text and search live in D1, images in R2.
Static hosting was ruled out because there are over 25,000 image files and the free plan allows 20,000.
Locally, Wrangler imitates D1 and R2, so the same code runs in both places.

## Deploy to Cloudflare

The site runs at [dejavuproject.org](https://dejavuproject.org) as a Cloudflare Worker (`wrangler.jsonc`): pages and search from the Worker with a D1 database, images as static assets served from Cloudflare's edge.

```sh
npx wrangler login                                   # once; the credential stays on this computer
FREEZE_DIR=/path/to/private/freeze SOURCE_DIR=/path/to/detection-run npm run import
npx wrangler d1 execute DB --remote --file data/site.sql -y
npm run build:worker                                 # builds, then stages the shown images as static assets
npx wrangler deploy
```

- **Images:** `build:worker` copies only the images listed in `data/images.json` (those of shown plates, never the ones under `private:`) into the build. Nothing image-related is committed.
- **To update online:** change `content.yaml`, run `npm run content`, then the `d1 execute`, `build:worker` and `deploy` lines.
- **Search engines** are asked to stay away until `allowSearchEngines` is `true` in `site.config.ts`.
- **Protection:** a Cloudflare rate-limiting rule on the domain blocks any single visitor making more than 300 requests in 10 seconds.
