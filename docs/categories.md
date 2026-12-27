# Categories

Each candidate image pair gets exactly one of eight categories (`category` in the public table). In categories 1–7 the two images are the same picture; in category 8 they are not.

The categories describe what the two articles have printed: the image, and how each article describes the patient and the image's source. They say nothing about how the image came to be in both articles. There are many legitimate reasons for that, and no category is a finding or an allegation of misconduct.

| # | Name | What it means | How it was assigned |
|---|---|---|---|
| 1 | Different descriptions | The same image appears in two articles that describe the patient differently. | The clinical details given with the image (age, sex, diagnosis, history) are incompatible between the two articles. A citation of the earlier article does not by itself change the category. |
| 2 | Shared comparison | The same control or comparison image appears beside two different cases. | The image is a reference or control panel, shown next to two different index cases, and the later article does not name its source. |
| 3 | Different authors | The same image appears in two articles with no author in common that describe the patient alike. | The clinical details are compatible with one patient, and the two author lists do not overlap. |
| 4 | Authors in common | The same image appears in two articles with authors in common that describe the patient alike. | The clinical details are compatible with one patient, the author lists overlap, and the later article does not say the patient was reported before. This covers a case reported again on its own and a case included in a series. |
| 5 | Two editions | One report appears in two places, for example as a translation or a parallel edition. | The two articles are substantially the same report. |
| 6 | Source named | The later article names the earlier one as the source of the image or of the case. | A reader of the later article can tell the image or patient was reported before: an explicit credit, or an explicit statement that this is the same patient. A reference-list entry alone was not counted. |
| 7 | Open | The same image appears in two articles, and how they relate is left open. | The image is the same, but the information in the two articles does not settle which of the descriptions above applies. Used whenever the evidence conflicts. |
| 8 | False match | The two images are not the same picture, or share only a template or background. | Different images, or the same printout layout, chart, drawing or background with different content. |

Pairs that GPT-6.3 Astra alone placed in category 1 are not published under it, because no person has checked them.

The study's working file uses internal codes for these categories (`r4`, `r3`, `r2`, `r1`, `rep`, `dis`, `unc`, `fal`, in the order 1–8).

## Attribution codes

Image identity, image attribution and patient attribution were assessed as three independent questions.

**Image attribution**

| Code | Meaning |
|---|---|
| A0 | No identifiable attribution or citation |
| A1 | Earlier article cited only as a reference, in the background, discussion or literature review |
| A2 | Earlier article cited next to the figure or its description, without an explicit statement that the image comes from it |
| A3 | Explicit attribution of the image to the matched earlier article ("reproduced from", "adapted from", "courtesy of", or equivalent) |
| A4 | Explicit attribution to a third-party source (another publication, an educational resource, a website, a video) |
| A5 | Attribution indeterminate or impossible to verify |

A1 and A2 on their own were not counted as "Source named" (category 6).

**Patient attribution**

| Code | Meaning |
|---|---|
| P1 | The image is presented as belonging to two clearly different patients or specimens |
| P2 | Same patient or specimen, with sufficiently concordant clinical information |
| P3 | An explicitly illustrative, comparative, educational or reference image, not presented as the index patient's |
| P4 | A reused control or comparator panel |
| P5 | Patient or specimen identity indeterminate |

Different authors or institutions alone do not establish different patients. Minor demographic discrepancies can reflect anonymisation, reporting errors or follow-up over time, so the whole clinical context is weighed.
