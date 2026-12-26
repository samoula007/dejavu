# DejaVu

**Reused clinical images in published case reports: detection software, adjudication method and the frozen dataset.**

DejaVu searched 396,562 open-access case reports in PubMed Central (later articles published 2018–2026, compared with earlier articles up to 60 months before) for the same clinical image appearing in two different publications. It flagged 6,094 strong candidate image pairs. Each pair was then classified through a multistage, human-supervised, AI-assisted adjudication.

| | |
|---|---|
| Articles searched | 396,562 |
| Figures processed | 1,229,159 (2,050,536 photographic panels) |
| Strong candidate image pairs (primary scope) | 6,094 |
| Distinct article pairs / publications | 3,749 / 4,369 |
| Pairs with confirmed image overlap (categories 1–7) | 2,481 image pairs, 1,358 article pairs |
| Pairs reviewed by a human | 4,230 of 6,094 (69.4%) |
| Data frozen | 25 December 2026 |

## Final classification

| # | Category | What it means | Image pairs |
|---|---|---|---|
| 1 | Different descriptions | The same image appears in two articles that describe the patient differently. | 700 |
| 2 | Shared comparison | The same control or comparison image appears beside two different cases. | 61 |
| 3 | Different authors | The same image appears in two articles with no author in common that describe the patient alike. | 386 |
| 4 | Authors in common | The same image appears in two articles with authors in common that describe the patient alike. | 574 |
| 5 | Two editions | One report appears in two places, for example as a translation or a parallel edition. | 423 |
| 6 | Source named | The later article names the earlier one as the source of the image or of the case. | 173 |
| 7 | Open | The same image appears in two articles, and how they relate is left open. | 164 |
| 8 | False match | The two images are not the same picture, or share only a template or background. | 3,613 |
| | | **Total** | **6,094** |

Definitions are in [docs/categories.md](docs/categories.md). One article pair can hold several image pairs in different categories, so count distinct article pairs separately: category 1, for example, covers 528 article pairs. In the public table, 88 pairs are marked as held for a further check and carry no category.

**Waiting for review by a person.** 464 of the pairs counted in category 1 were classified by GPT-6.3 Astra alone. Since 26 December 2026 the public table lists them without a category or a note, and the website does not show them, until a person has checked them. The table above gives the frozen totals and still counts them.

> **How to read these results.** DejaVu is an independent project, neither run nor endorsed by any university, hospital, journal or publisher. It shows where the same image has been printed in two articles. There are many legitimate reasons for that, and nothing here is a finding or an allegation of misconduct, plagiarism or fraud. Categories, notes and statistics were made in part by AI, can contain errors, and are not professional advice. See [docs/limitations.md](docs/limitations.md) before citing any individual case.

## What is in this repository

| Folder | Contents |
|---|---|
| [`data/public/`](data/public/) | **The classification of all 6,094 pairs** (`dejavu_pairs.csv`), with the same category names and notes as the website |
| [`data/freeze_2026-12-25/`](data/freeze_2026-12-25/) | Manifest and checksums of the frozen working file the public table is generated from (the working file itself is kept private) |
| [`data/detection/`](data/detection/) | Detector scores for the 6,094 strong matches, articles searched per year, run summary |
| [`data/validation/`](data/validation/) | Sensitivity test on 4,200 artificially altered copies, and specificity on 5,395 negative pairs |
| [`pipeline/mfcir/`](pipeline/mfcir/) | Detection software (MedForensics CIR 0.6.0), the reference implementation with frozen settings |
| [`pipeline/gpu/`](pipeline/gpu/) | GPU implementation used for the full run, tested to lose none of the reference implementation's detections |
| [`web/`](web/) | The website ([dejavuproject.org](https://dejavuproject.org)): Next.js on Cloudflare Workers |
| [`docs/`](docs/) | Method and results, categories, data dictionary, reproduction steps, limitations |

No images are distributed. Every figure belongs to its publisher and authors under the article's own licence. The scripts fetch figures again from PMC (see [docs/reproducing.md](docs/reproducing.md)).

## Quick start

Use `data/public/dejavu_pairs.csv`. One row is one candidate image pair; `category` (1–8) is the final classification. Column meanings are in [docs/data.md](docs/data.md).

## Documentation

- [Method and results](docs/methodology.md): corpus, detection, how well it works, how matches were classified
- [Categories](docs/categories.md): the eight categories and the attribution codes (A0–A5, P1–P5)
- [Data dictionary](docs/data.md)
- [Reproducing the results](docs/reproducing.md)
- [Limitations and responsible use](docs/limitations.md)
- [Corrections](docs/corrections.md): how authors and editors can report an error

## Team

DejaVu is made by Dr. Adel Arezki, [Dr. Iman Sadri](https://www.linkedin.com/in/sadri-iman/) and Samy Arezki. The project's website is [dejavuproject.org](https://dejavuproject.org). Corrections, replies and removal requests: [adel.arezki@hotmail.fr](mailto:adel.arezki@hotmail.fr).

## Licence

Code: [MIT](LICENSE). Data and documentation: [CC BY 4.0](data/LICENSE). Article metadata and captions quoted in the data remain the work of their authors and publishers.

## Citation

See [CITATION.cff](CITATION.cff).
