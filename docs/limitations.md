# Limitations and responsible use

## What the classifications mean

- **No intent, no allegation.** The categories describe what two articles have printed. No intent was assessed, and nothing here is a finding or an allegation of misconduct, plagiarism or fraud. Reporting errors, editorial processes, shared institutional archives, translations and author-approved reuse can all produce the patterns described.
- **Partly AI-classified.** The adjudicator classified 4,230 of the 6,094 pairs (69.4%) by hand, including every final false match. The others were classified by GPT-6.3 Astra and can contain errors.
- **Not published.** 464 pairs that Astra alone placed in "Different descriptions" carry no category or note in the public table, and are not on the website, because no person has checked them.
- **One human reviewer.** Pairs were not reviewed independently by two people, so no agreement between reviewers is reported.
- **Held pairs.** 100 pairs are held for a further check (a journal notice, conflicting information about the patients, a source discrepancy, or an open question about whether the picture is the same). They carry no category in the public table.
- **Different descriptions are not proof of different patients.** A conflict in clinical details (age, history) can come from reporting errors, anonymisation or follow-up over time, and does not by itself establish that the image was given to two patients.
- **Source discrepancies.** For 26 records the matched image was missing from one or both PDFs: the PMC image files differ from the published PDF. One figure had a published correction. Check the `pdf_check` column before citing a case.

## What the detector can miss

- **Sensitivity is 91.7% on altered copies.** It is lower for small crops (39.5% at 10% of the area) and for copies inside an unsplit montage (68.5%). Real reuse is therefore undercounted.
- **Panels set aside before matching:** graphics, charts, textureless and very small panels.
- **Out of scope:** pairs outside the 60-month look-back, pairs where either article was already retracted, and pairs involving a figure without a caption.
- **Weaker tiers not adjudicated:** only strong pairs were adjudicated. Weaker-tier pairs may hide further genuine overlaps.

## Using the data about individual articles

- Check the full articles and the published PDFs yourself before drawing a conclusion about any pair.
- Describe a case with its category's own wording and its caveats (`remark`, `pdf_check`), not with a stronger word.
- Authors and editors can report errors through the process in [corrections.md](corrections.md).

## Images and licences

No figure is distributed with this repository. Each figure belongs to its authors and publisher under the article's own licence, and many articles are under non-commercial (NC) or no-derivatives (ND) terms. The scripts fetch figures from PMC for research use. Republishing figures, crops or aligned overlays requires checking each article's licence.

The website shows images for research, criticism and review, with their source, authors and exact licence. It leaves out images whose licence could not be confirmed or whose caption names another owner or a permission, and shows no aligned view when either image is under a no-derivatives licence. The licences are recorded in `web/licences.json`, read from PubMed Central.
