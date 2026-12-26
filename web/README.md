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

Nothing has been deployed. Before the first time, settle these with the doctor:

- the patient images and author names may be made public;
- the licences allow it: many articles are under no-derivatives (ND) or non-commercial (NC) terms, and cropped or aligned copies may count as derivatives. `hide: [licence CC BY-NC-ND]` leaves a licence out;
- `site.config.ts` has no [brackets] left.

You probably need the Workers Paid plan: the free plan allows 10 ms of computing time per request and a limited number of database rows read per day, and one findings page reads the match table several times. Check current prices first.

```sh
npx wrangler login
npx wrangler d1 create clinical-image-matches      # copy the database_id into wrangler.jsonc
npx wrangler r2 bucket create clinical-image-matches

npx wrangler d1 execute DB --remote --file data/site.sql
npx wrangler r2 bulk put clinical-image-matches --remote --filename data/images.json --content-type image/webp

npm run build:worker
npx wrangler deploy
```

Then connect dejavuproject.org to the Worker under Workers > Settings > Domains. The domain has to be in the same Cloudflare account first.

- **To update online:** `npm run content`, then the `d1 execute` line. Repeat the `r2 bulk put` line only if images were added. The site is briefly unavailable while D1 replaces its tables.
- **After hiding something:** its image stops being served at once, but browsers may keep a copy for up to a day. The file stays in the private bucket until you delete it there.
- **Search engines** are asked to stay away until `allowSearchEngines` is `true`. That is a request, not a lock: use Cloudflare Access to keep a preview private.
