# Validation, test split

Source articles 246323, gallery 2028762 panels, config `c63169485d06`.

| Alteration | n | Retrieved: hash | Retrieved: local | Retrieved: any | Detected (strong tier), 95% CI | Strong or review |
|---|---|---|---|---|---|---|
| re-encoded (JPEG 90) | 200 | 200 | 198 | 200 | 196/200 (98.0%, 95% CI 95.0-99.2) | 198 |
| horizontal reflection | 200 | 200 | 200 | 200 | 196/200 (98.0%, 95% CI 95.0-99.2) | 198 |
| vertical reflection | 200 | 200 | 198 | 200 | 196/200 (98.0%, 95% CI 95.0-99.2) | 197 |
| rotation 90 | 200 | 200 | 200 | 200 | 196/200 (98.0%, 95% CI 95.0-99.2) | 198 |
| rotation 180 | 200 | 200 | 199 | 200 | 197/200 (98.5%, 95% CI 95.7-99.5) | 199 |
| rotation 2-15 deg | 200 | 8 | 200 | 200 | 192/200 (96.0%, 95% CI 92.3-98.0) | 193 |
| rotation 15-75 deg | 200 | 0 | 196 | 196 | 194/200 (97.0%, 95% CI 93.6-98.6) | 195 |
| crop to 75% area | 200 | 3 | 196 | 196 | 192/200 (96.0%, 95% CI 92.3-98.0) | 194 |
| crop to 50% area | 200 | 0 | 193 | 193 | 185/200 (92.5%, 95% CI 88.0-95.4) | 185 |
| crop to 25% area | 200 | 0 | 189 | 189 | 181/200 (90.5%, 95% CI 85.6-93.8) | 187 |
| crop to 10% area | 200 | 0 | 125 | 125 | 79/200 (39.5%, 95% CI 33.0-46.4) | 107 |
| resized to 400 px | 200 | 199 | 199 | 200 | 194/200 (97.0%, 95% CI 93.6-98.6) | 195 |
| resized to 200 px | 200 | 200 | 194 | 200 | 194/200 (97.0%, 95% CI 93.6-98.6) | 195 |
| JPEG quality 20 | 200 | 200 | 199 | 200 | 192/200 (96.0%, 95% CI 92.3-98.0) | 194 |
| brightness/contrast/gamma | 200 | 189 | 197 | 197 | 189/200 (94.5%, 95% CI 90.4-96.9) | 191 |
| contrast inversion | 200 | 0 | 200 | 200 | 197/200 (98.5%, 95% CI 95.7-99.5) | 197 |
| unequal x/y scaling | 200 | 200 | 199 | 200 | 195/200 (97.5%, 95% CI 94.3-98.9) | 195 |
| added annotations | 200 | 172 | 200 | 200 | 191/200 (95.5%, 95% CI 91.7-97.6) | 192 |
| inside unsplit montage | 200 | 0 | 153 | 153 | 137/200 (68.5%, 95% CI 61.8-74.5) | 146 |
| combined republication | 200 | 11 | 191 | 191 | 181/200 (90.5%, 95% CI 85.6-93.8) | 182 |
| combined + reflection | 200 | 12 | 184 | 184 | 179/200 (89.5%, 95% CI 84.5-93.0) | 179 |
| ALL | 4200 | 2194 | 4010 | 4024 | 3853/4200 (91.7%, 95% CI 90.9-92.5) | 3917 |

| Negative pairs | n | Called strong | Called review | Highest agreement (blocks >= 8) |
|---|---|---|---|---|
| random pair | 1000 | 0/1000 (0.0%, 95% CI 0.0-0.4) | 0 | None |
| same image type | 1000 | 0/1000 (0.0%, 95% CI 0.0-0.4) | 0 | None |
| same article, other image | 1000 | 5/1000 (0.5%, 95% CI 0.2-1.2) | 5 | 0.9889 |
| retrieved lookalike | 2395 | 6/2395 (0.3%, 95% CI 0.1-0.5) | 3 | 0.9978 |

Every negative pair called strong or review must be looked at: it can be an undiscovered true duplicate. "Same article, other image" pairs may legitimately share content and are descriptive only.
