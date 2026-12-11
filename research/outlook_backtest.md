# Outlook backtest

Data: `data\out`, 1500 topic/territory series. Pretend-today weeks (index from the first week): 102, 110, 118, 126, 134, 142. Each forecast sees only weeks up to its pretend today and is compared with the next 13 weeks of the data. Calendar: 8 days from the outlook_trends step in usecase.yaml (Heartline Day, Spring Lantern Festival, Laugh Out Week, Remembrance Screenings, Summer Blockbuster Kickoff, Midsummer Movie Night, Fright Night, Winter Family Festival).

| Model | Error, next month (weeks 1-4) | Error, next quarter (weeks 1-13) | Hot weeks found | False hot | Hot missed | Forecast weeks lifted by calendar |
|---|---:|---:|---:|---:|---:|---:|
| naive | 5.27 | 5.22 | 3 | 296 | 313 | 0 |
| moving_avg | 4.09 | 4.04 | 0 | 0 | 316 | 0 |
| damped | 4.99 | 5.43 | 4 | 514 | 312 | 0 |
| fade phi 0.8 | 4.45 | 4.07 | 0 | 4 | 316 | 0 |
| fade phi 0.9 | 4.77 | 4.31 | 1 | 17 | 315 | 0 |
| fade phi 0.95 | 4.99 | 4.61 | 1 | 51 | 315 | 0 |
| seasonal_naive | 4.99 | 5.05 | 75 | 358 | 241 | 0 |
| seasonal_fade | 4.41 | 4.08 | 46 | 152 | 270 | 0 |
| naive + calendar | 5.18 | 5.20 | 60 | 540 | 256 | 1183 |
| moving_avg + calendar | 4.00 | 4.01 | 30 | 294 | 286 | 1183 |
| damped + calendar | 4.89 | 5.41 | 53 | 744 | 263 | 1183 |
| fade phi 0.8 + calendar | 4.35 | 4.05 | 30 | 214 | 286 | 1183 |
| fade phi 0.9 + calendar | 4.67 | 4.28 | 43 | 226 | 273 | 1183 |
| fade phi 0.95 + calendar | 4.90 | 4.58 | 49 | 270 | 267 | 1183 |
| seasonal_naive + calendar | 5.11 | 5.18 | 188 | 993 | 128 | 1183 |
| seasonal_fade + calendar | 4.39 | 4.13 | 117 | 582 | 199 | 1183 |

Error is the mean absolute difference in search interest (0-100 scale). A hot week is uplift >= 1.5 against the 12-week mean at pretend today.

Lowest quarter error overall: **moving_avg + calendar**; without the calendar: **moving_avg**.
Calendar effect on fade (phi 0.8): quarter error 4.07 without, 4.05 with; false hot weeks 4 without, 214 with.

Limits: the history is noise around a flat level per series plus the yearly festival bumps the generator plants (SEASONS in data/generate.py) before the latest 12 weeks. Planted spikes sit only in the last weeks before as_of_date, so no backtest window contains one. Seasonal models need at least two past years; on 52-week data they fall back to no season. The seasons are ones we planted, so a seasonal model finding them shows the pipeline works, not how real audiences behave.
