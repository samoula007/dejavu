# Method and results

## Corpus

- **Source:** the PubMed Central open-access subset, articles typed as case reports.
- **Pairs:** a later article, first published January 2018 to December 2026, is compared with every earlier article published up to 60 months before it.
- **Exclusions:** articles already retracted, and figures without a caption (author portraits, logos, visual abstracts).
- **Size:** 396,562 articles and 1,229,159 figures. Figures were cut into panels, and 2,050,536 photographic panels were searched. Charts, blank, very small and textureless panels were set aside.

## Detection

The detection software is in [`pipeline/`](../pipeline). All of its thresholds are in `pipeline/mfcir/config.yaml`, fixed at configuration fingerprint `c63169485d06` before the run.

1. **Panels.** Each figure is split along the gutters between its panels.
2. **Search.** Every panel is reduced to at most 160 distinctive local features (RootSIFT keypoints), looked up as published, mirrored, inverted, and mirrored and inverted. A 128-bit perceptual hash covers panels with little texture. A pair needs at least 6 geometrically consistent features to go further.
3. **Verification.** One image is turned and scaled onto the other (RANSAC on up to 1,500 keypoints), then compared block by block.
4. **Strong match:** at least 15 matching keypoints, and close agreement in at least 60% of at least 12 compared blocks.
5. **Templates.** When more than a quarter of the visible content differs after alignment, the pair is set aside as a shared layout: the same printout or chart with different content.

The run used the GPU implementation in [`pipeline/gpu`](../pipeline/gpu). On a 420-copy test corpus it lost none of the reference implementation's detections, and the pairs both found had identical scores (`data/validation/gpu_equivalence/`).

**Output:** 6,094 strong matches between 3,749 article pairs and 4,369 publications. The detector's scores for each are in `data/detection/candidate_pairs.csv`.

## How well the detection works

Measured on a held-out test split ([`data/validation/summary_test.md`](../data/validation/summary_test.md)).

- **Altered copies found:** 4,200 altered copies of real figures (21 kinds of alteration, 200 each) were hidden among 2,028,762 panels. **3,853 were found as strong matches (91.7%, 95% CI 90.9–92.5).**
  - Above 94% for recompression, mirroring, rotation, resizing, contrast changes, inversion, uneven stretching and added annotations.
  - Lowest for crops down to a tenth of the image (39.5%) and copies buried inside an unsplit montage (68.5%).
- **Pairs that should not match:**
  - Random pairs and pairs of the same image type: 0 of 2,000 called strong.
  - Retrieved look-alikes: 6 of 2,395 (0.3%).
  - Other images from the same article: 5 of 1,000 (0.5%).

## How each match was classified

Every strong match got one of eight categories ([categories.md](categories.md)).

- **Read by hand:** the adjudicator classified 4,230 of the 6,094 pairs by eye (69.4%), including every pair finally called a false match.
- **Read by GPT-6.3 Astra:** all other pairs were read blind, with no access to earlier verdicts, using both images, the complete texts of both articles, their captions and references, and supplementary pages where available. Pairs with an open question were read again at the model's highest setting, against the full published PDFs.
- **Three separate questions:** is the picture the same, does the later article name its source, and do both articles give it to the same patient? A reference-list citation alone was not counted as naming the source.
- **Not published:** 464 pairs placed in category 1 by Astra alone are listed without a category, because no person has checked them.
- **Held:** 100 pairs with a journal notice to weigh, conflicting information, a source discrepancy, or an open question about the picture itself are held for a further check, and carry no category in the public table.

The result was frozen on 25 December 2026. The public table, `data/public/dejavu_pairs.csv`, records for each pair whether it was classified by hand, by Astra, or by both.

## Results

| # | Category | Image pairs |
|---|---|---|
| 1 | Different descriptions | 700 |
| 2 | Shared comparison | 61 |
| 3 | Different authors | 386 |
| 4 | Authors in common | 574 |
| 5 | Two editions | 423 |
| 6 | Source named | 173 |
| 7 | Open | 164 |
| 8 | False match | 3,613 |
| | **Total** | **6,094** |

- **Same picture (categories 1–7):** 2,481 image pairs, from 1,358 article pairs and 2,573 publications.
- **Different descriptions (category 1):** 528 distinct article pairs.

In the public table, the 100 held pairs and the 464 pairs classified by AI only are shown without a category, so its counts per category are lower than these totals.
