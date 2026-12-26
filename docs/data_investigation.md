# Data investigation: Yahoo prices checked against NSE

Checked on 26 December 2026. Period: 1 January 2018 to 30 November 2026.

## Method

Yahoo's adjusted closes for the five assets were compared with the official closes in NSE's daily
bhavcopy files, for every date in the period. If Yahoo is right, adjusted price / NSE close stays
constant except on a dividend, split, bonus, rights or demerger date. Any other change is a disagreement.

## Findings

| Date | Asset | Yahoo | NSE evidence | Decision |
| --- | --- | --- | --- | --- |
| 19 and 20 Dec 2019 | GOLDBEES | 0.3355, 0.3365 | Closes 33.55 and 33.65. The unit split from Rs 100 to Re 1 took effect on 19 Dec 2019 (NSE circular NSE/CML/42873) | Replace. Yahoo divided by 100 twice. Its volume (166,442,200) is also exactly 100 times NSE's (1,664,422) |
| 23 Dec 2019 | GOLDBEES | 33.65 | Close 33.65 | Keep. The +9,900% move came from the 20 Dec error |
| 24 Oct 2025 | GOLDBEES | missing | Traded normally: close 100.42, volume 45,384,572 | Add |
| 18 Mar 2025 | All five | 17 Mar closes repeated | Four prices moved by 0.8% to 2.6%; Reliance was almost unchanged | Replace four, keep Reliance |
| 2 May 2025 | All five | Off by 0.2% to 0.7% | Official closes differ | Replace |
| 1 Nov 2024 | GOLDBEES | Previous close repeated | Close 66.62, not 66.92 | Replace |
| 18 Mar 2019 | Sun Pharma | Off by 0.16% | Close 465.65 | Replace |
| 15 Jan 2026 | All five | A row of repeated prices | No NSE file: exchange holiday for Maharashtra municipal elections | Remove |
| 13 Feb 2019, 29 Mar 2019 | All five | No row | Normal trading days | Add |
| 1 Feb 2020, 12 Nov 2023, 20 Jan 2024, 2 Mar 2024, 18 May 2024, 1 Feb 2026, 8 Nov 2026 | All five | No row | Weekend sessions with official closes | Add |

Every other repeated price was confirmed by NSE as a genuine unchanged close.

## How a price is repaired

    clean price = previous clean price x (NSE close / NSE previous close)

NSE closes are not adjusted for dividends, so they cannot be pasted into an adjusted series. The ratio
can be used on any date without a corporate action. For 19 Dec 2019 the previous close is divided by
100 for the split (3359.60 becomes 33.596).

## Known limitations

- **Reliance, 20 Jul 2023 (Jio Financial demerger).** Yahoo shows -0.12%. Using NSE's previous close of
  2841.85, close of 2619.85 and the derived Jio Financial price of 261.85, a holder's return was about
  +1.40%. Yahoo's demerger adjustment is therefore about 1.5 percentage points off for that day. Left
  unchanged and disclosed.
- Dividend adjustments are Yahoo's and were not recalculated.
- The checks cannot see a trading day that is absent for every asset. The comparison with NSE found
  those, so it must be repeated if the tickers or the period change.
- Some weekend sessions are shorter than a normal day. Their returns still count as one trading day.
