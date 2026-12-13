# Sanyam — Configuration Test Log

> Research log for the parameter sweeps. Every row is a causal replay using the production engine and paper broker. Historical option premiums are reconstructed when no option-chain archive exists.

**Samples**

- **9 sessions:** 1, 2, 3, 4, 7, 8, 9, 10 and 11 December 2026

- **3 Dec:** single-session sweep

- **Historical 5 sessions:** 7–11 December 2026, measured before the multi-position and 10-minute close-window changes


**Columns**

- **Return %** = net P&L ÷ starting capital

- **DD % cap** = absolute max drawdown ÷ starting capital

- **PF** = gross wins ÷ gross losses. `∞` means no losing trade in that run.

- **RR** = reward/risk target. `Off` uses the percentage target.

- **Risk** = max loss per trade. **Daily** = daily max loss.

- **Open** = max simultaneous positions. **Trades/day** = daily trade cap.


## 1L and 20k sweeps

| ID | Sample | Capital | Mode | Confl | Conf | SL/Tgt | RR | Open | Trades/day | Risk | Daily | Budget | Extras | Trades | Net ₹ | Return % | Win % | PF | Max DD ₹ | DD % cap |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 3 Dec 1m relaxed RR1 | 3 Dec | 100,000 | 1m-1m | 6 | 55 | 10/25 | 1:1 | 3 | 6 | 3,000 | 8,000 | 100,000 | none | 5 | 4,982.22 | 5.0% | 100.0% | ∞ | 1,333.85 | 1.3% |
| 3 Dec 2m relaxed | 3 Dec | 100,000 | custom-2m | 6 | 55 | 10/25 | Off | 3 | 6 | 3,000 | 8,000 | 100,000 | none | 2 | 2,946.29 | 2.9% | 100.0% | ∞ | 1,703.83 | 1.7% |
| 3 Dec 1m relaxed | 3 Dec | 100,000 | 1m-1m | 6 | 55 | 10/25 | Off | 3 | 6 | 3,000 | 8,000 | 100,000 | none | 2 | 2,770.76 | 2.8% | 100.0% | ∞ | 1,820.66 | 1.8% |
| 3 Dec 2m strict | 3 Dec | 100,000 | custom-2m | 8 | 62 | 10/25 | Off | 3 | 6 | 3,000 | 8,000 | 100,000 | none | 1 | 1,930.05 | 1.9% | 100.0% | ∞ | 386.20 | 0.4% |
| 3 Dec 3m strict | 3 Dec | 100,000 | custom-3m | 8 | 62 | 10/25 | Off | 3 | 6 | 3,000 | 8,000 | 100,000 | none | 1 | 1,754.52 | 1.8% | 100.0% | ∞ | 79.13 | 0.1% |
| 3 Dec 1m strict | 3 Dec | 100,000 | 1m-1m | 8 | 62 | 10/25 | Off | 3 | 6 | 3,000 | 8,000 | 100,000 | none | 1 | 1,754.52 | 1.8% | 100.0% | ∞ | 668.55 | 0.7% |
| 3 Dec 1m strict RR3 | 3 Dec | 100,000 | 1m-1m | 8 | 62 | 10/25 | 1:3 | 3 | 6 | 3,000 | 8,000 | 100,000 | none | 1 | 1,754.52 | 1.8% | 100.0% | ∞ | 668.55 | 0.7% |
| 3 Dec 5m strict | 3 Dec | 100,000 | 5m-5m | 8 | 62 | 10/25 | Off | 3 | 6 | 3,000 | 8,000 | 100,000 | none | 0 | 0.00 | 0.0% | — | — | 0.00 | 0.0% |
| 3 Dec 5m 6/55 | 3 Dec | 100,000 | 5m-5m | 6 | 55 | 10/25 | Off | 3 | 6 | 3,000 | 8,000 | 100,000 | none | 0 | 0.00 | 0.0% | — | — | 0.00 | 0.0% |
| 3 Dec hybrid 6/55 | 3 Dec | 100,000 | hybrid-5m | 6 | 55 | 10/25 | Off | 3 | 6 | 3,000 | 8,000 | 100,000 | none | 0 | 0.00 | 0.0% | — | — | 0.00 | 0.0% |
| 1L 2m strict RR3 | 9 sessions | 100,000 | custom-2m | 8 | 62 | 10/25 | 1:3 | 3 | 6 | 3,000 | 8,000 | 100,000 | none | 15 | 36,293.94 | 36.3% | 53.3% | 3.96 | 6,604.27 | 6.6% |
| 1L 1m strict RR3 | 9 sessions | 100,000 | 1m-1m | 8 | 62 | 10/25 | 1:3 | 3 | 6 | 3,000 | 8,000 | 100,000 | none | 15 | 31,734.56 | 31.7% | 53.3% | 3.95 | 5,792.97 | 5.8% |
| 1L 2m strict | 9 sessions | 100,000 | custom-2m | 8 | 62 | 10/25 | Off | 3 | 6 | 3,000 | 8,000 | 100,000 | none | 16 | 31,626.24 | 31.6% | 62.5% | 4.53 | 6,433.78 | 6.4% |
| 1L 2m strict open2 | 9 sessions | 100,000 | custom-2m | 8 | 62 | 10/25 | Off | 2 | 6 | 3,000 | 8,000 | 100,000 | none | 16 | 31,626.24 | 31.6% | 62.5% | 4.53 | 6,433.78 | 6.4% |
| 1L 1m strict | 9 sessions | 100,000 | 1m-1m | 8 | 62 | 10/25 | Off | 3 | 6 | 3,000 | 8,000 | 100,000 | none | 16 | 29,864.88 | 29.9% | 62.5% | 4.49 | 5,792.97 | 5.8% |
| 1L 2m relaxed | 9 sessions | 100,000 | custom-2m | 6 | 55 | 10/25 | Off | 3 | 6 | 3,000 | 8,000 | 100,000 | none | 19 | 29,582.47 | 29.6% | 57.9% | 3.46 | 9,092.45 | 9.1% |
| 1L 3m strict | 9 sessions | 100,000 | custom-3m | 8 | 62 | 10/25 | Off | 3 | 6 | 3,000 | 8,000 | 100,000 | none | 12 | 28,133.34 | 28.1% | 66.7% | 4.97 | 3,586.13 | 3.6% |
| 1L 1m relaxed | 9 sessions | 100,000 | 1m-1m | 6 | 55 | 10/25 | Off | 3 | 6 | 3,000 | 8,000 | 100,000 | none | 20 | 27,745.74 | 27.7% | 55.0% | 3.37 | 9,864.41 | 9.9% |
| 1L 5m strict | 9 sessions | 100,000 | 5m-5m | 8 | 62 | 10/25 | Off | 3 | 6 | 3,000 | 8,000 | 100,000 | none | 10 | 26,751.82 | 26.8% | 70.0% | 11.15 | 3,855.52 | 3.9% |
| 1L 2m strict RR1 | 9 sessions | 100,000 | custom-2m | 8 | 62 | 10/25 | 1:1 | 3 | 6 | 3,000 | 8,000 | 100,000 | none | 20 | 26,679.42 | 26.7% | 75.0% | 4.53 | 3,840.66 | 3.8% |
| 1L 2m strict open1 | 9 sessions | 100,000 | custom-2m | 8 | 62 | 10/25 | Off | 1 | 6 | 3,000 | 8,000 | 100,000 | none | 12 | 26,319.80 | 26.3% | 66.7% | 4.65 | 3,149.24 | 3.1% |
| 1L 5m 7/58 | 9 sessions | 100,000 | 5m-5m | 7 | 58 | 10/25 | Off | 3 | 6 | 3,000 | 8,000 | 100,000 | none | 12 | 25,500.76 | 25.5% | 58.3% | 7.56 | 4,513.00 | 4.5% |
| 1L 5m 6/55 | 9 sessions | 100,000 | 5m-5m | 6 | 55 | 10/25 | Off | 3 | 6 | 3,000 | 8,000 | 100,000 | none | 13 | 23,336.13 | 23.3% | 53.9% | 4.86 | 6,677.63 | 6.7% |
| 1L 5m strict RR3 | 9 sessions | 100,000 | 5m-5m | 8 | 62 | 10/25 | 1:3 | 3 | 6 | 3,000 | 8,000 | 100,000 | none | 8 | 22,249.92 | 22.2% | 50.0% | 4.98 | 6,266.99 | 6.3% |
| 20k 2m 3k | 9 sessions | 20,000 | custom-2m | 8 | 62 | 10/25 | Off | 1 | 6 | 3,000 | 6,000 | 20,000 | none | 13 | 22,006.52 | 110.0% | 61.5% | 4.32 | 3,093.11 | 15.5% |
| 20k 1m 2.5k | 9 sessions | 20,000 | 1m-1m | 8 | 62 | 10/25 | Off | 1 | 6 | 2,500 | 5,000 | 20,000 | none | 12 | 19,369.91 | 96.8% | 66.7% | 6.26 | 3,154.52 | 15.8% |
| 20k 5m 3k | 9 sessions | 20,000 | 5m-5m | 8 | 62 | 10/25 | Off | 1 | 6 | 3,000 | 6,000 | 20,000 | none | 10 | 19,259.46 | 96.3% | 70.0% | 7.74 | 2,650.81 | 13.3% |
| 20k 3m 3k | 9 sessions | 20,000 | custom-3m | 8 | 62 | 10/25 | Off | 1 | 6 | 3,000 | 6,000 | 20,000 | none | 10 | 18,596.55 | 93.0% | 60.0% | 4.96 | 2,735.19 | 13.7% |
| 20k 2m 2.5k | 9 sessions | 20,000 | custom-2m | 8 | 62 | 10/25 | Off | 1 | 6 | 2,500 | 5,000 | 20,000 | none | 13 | 16,997.00 | 85.0% | 61.5% | 4.07 | 2,999.00 | 15.0% |
| 20k 5m 2.5k open2 | 9 sessions | 20,000 | 5m-5m | 8 | 62 | 10/25 | Off | 2 | 6 | 2,500 | 5,000 | 20,000 | none | 10 | 15,698.61 | 78.5% | 70.0% | 10.00 | 3,144.78 | 15.7% |
| 20k 3m 2.5k | 9 sessions | 20,000 | custom-3m | 8 | 62 | 10/25 | Off | 1 | 6 | 2,500 | 5,000 | 20,000 | none | 10 | 15,061.22 | 75.3% | 60.0% | 4.62 | 2,109.39 | 10.5% |
| 20k 2m 2k open2 | 9 sessions | 20,000 | custom-2m | 8 | 62 | 10/25 | Off | 2 | 6 | 2,000 | 4,000 | 20,000 | none | 14 | 14,341.54 | 71.7% | 57.1% | 3.67 | 2,999.00 | 15.0% |
| 20k 1m 1.5k open2 | 9 sessions | 20,000 | 1m-1m | 8 | 62 | 10/25 | Off | 2 | 6 | 1,500 | 3,000 | 20,000 | none | 15 | 13,816.91 | 69.1% | 60.0% | 4.53 | 3,014.48 | 15.1% |
| 20k 5m 2.5k | 9 sessions | 20,000 | 5m-5m | 8 | 62 | 10/25 | Off | 1 | 6 | 2,500 | 5,000 | 20,000 | none | 9 | 13,398.52 | 67.0% | 66.7% | 7.89 | 1,753.60 | 8.8% |
| 20k 1m 2k open2 | 9 sessions | 20,000 | 1m-1m | 8 | 62 | 10/25 | Off | 2 | 6 | 2,000 | 4,000 | 20,000 | none | 16 | 13,387.73 | 66.9% | 56.2% | 3.43 | 3,014.48 | 15.1% |
| 20k 2m 2k | 9 sessions | 20,000 | custom-2m | 8 | 62 | 10/25 | Off | 1 | 6 | 2,000 | 4,000 | 20,000 | none | 13 | 12,630.26 | 63.2% | 53.9% | 3.07 | 2,999.00 | 15.0% |
| 1L 5m strict RR1 | 9 sessions | 100,000 | 5m-5m | 8 | 62 | 10/25 | 1:1 | 3 | 6 | 3,000 | 8,000 | 100,000 | none | 12 | 12,600.34 | 12.6% | 58.3% | 3.09 | 4,273.01 | 4.3% |
| 20k 2m 1.5k open2 | 9 sessions | 20,000 | custom-2m | 8 | 62 | 10/25 | Off | 2 | 6 | 1,500 | 3,000 | 20,000 | none | 14 | 12,582.51 | 62.9% | 64.3% | 4.32 | 2,810.23 | 14.1% |
| 20k 1m 1.5k | 9 sessions | 20,000 | 1m-1m | 8 | 62 | 10/25 | Off | 1 | 6 | 1,500 | 3,000 | 20,000 | none | 11 | 10,447.14 | 52.2% | 63.6% | 4.94 | 1,577.25 | 7.9% |
| 20k 1m 2k | 9 sessions | 20,000 | 1m-1m | 8 | 62 | 10/25 | Off | 1 | 6 | 2,000 | 4,000 | 20,000 | none | 12 | 10,017.96 | 50.1% | 58.3% | 3.36 | 2,125.73 | 10.6% |
| 20k 1m 1.5k RR3 | 9 sessions | 20,000 | 1m-1m | 8 | 62 | 10/25 | 1:3 | 1 | 6 | 1,500 | 3,000 | 20,000 | none | 10 | 9,983.11 | 49.9% | 50.0% | 3.77 | 2,901.51 | 14.5% |
| 20k 2m 1.5k | 9 sessions | 20,000 | custom-2m | 8 | 62 | 10/25 | Off | 1 | 6 | 1,500 | 3,000 | 20,000 | none | 12 | 8,340.33 | 41.7% | 58.3% | 2.85 | 2,722.10 | 13.6% |
| 20k 1m 1k open2 | 9 sessions | 20,000 | 1m-1m | 8 | 62 | 10/25 | Off | 2 | 6 | 1,000 | 2,000 | 20,000 | none | 9 | 8,160.42 | 40.8% | 55.6% | 4.24 | 2,265.27 | 11.3% |
| 20k 2m strict RR3 | 9 sessions | 20,000 | custom-2m | 8 | 62 | 10/25 | 1:3 | 1 | 6 | 1,500 | 3,000 | 20,000 | none | 11 | 8,130.20 | 40.7% | 45.5% | 2.49 | 3,348.83 | 16.7% |
| 20k 2m 1k open2 | 9 sessions | 20,000 | custom-2m | 8 | 62 | 10/25 | Off | 2 | 6 | 1,000 | 2,000 | 20,000 | none | 8 | 7,681.90 | 38.4% | 62.5% | 6.48 | 2,161.42 | 10.8% |
| 20k 2m relaxed 2k | 9 sessions | 20,000 | custom-2m | 6 | 55 | 10/25 | Off | 1 | 6 | 2,000 | 4,000 | 20,000 | none | 16 | 7,027.52 | 35.1% | 43.8% | 1.60 | 5,524.18 | 27.6% |
| 20k 5m 1.5k | 9 sessions | 20,000 | 5m-5m | 8 | 62 | 10/25 | Off | 1 | 6 | 1,500 | 3,000 | 20,000 | none | 8 | 6,956.20 | 34.8% | 62.5% | 4.58 | 1,496.27 | 7.5% |
| 20k 5m 2k | 9 sessions | 20,000 | 5m-5m | 8 | 62 | 10/25 | Off | 1 | 6 | 2,000 | 4,000 | 20,000 | none | 9 | 6,401.49 | 32.0% | 55.6% | 3.56 | 2,109.50 | 10.5% |
| 20k 2m relaxed 1.5k | 9 sessions | 20,000 | custom-2m | 6 | 55 | 10/25 | Off | 1 | 6 | 1,500 | 3,000 | 20,000 | none | 14 | 5,987.38 | 29.9% | 50.0% | 1.87 | 4,099.33 | 20.5% |
| 20k 1m 1.5k SL12/T20 | 9 sessions | 20,000 | 1m-1m | 8 | 62 | 12/20 | Off | 1 | 6 | 1,500 | 3,000 | 20,000 | none | 11 | 4,363.10 | 21.8% | 54.5% | 1.94 | 3,023.72 | 15.1% |
| 20k 1m 1k | 9 sessions | 20,000 | 1m-1m | 8 | 62 | 10/25 | Off | 1 | 6 | 1,000 | 2,000 | 20,000 | none | 6 | 3,834.54 | 19.2% | 50.0% | 2.83 | 1,301.64 | 6.5% |
| 20k 2m 1k | 9 sessions | 20,000 | custom-2m | 8 | 62 | 10/25 | Off | 1 | 6 | 1,000 | 2,000 | 20,000 | none | 6 | 3,802.36 | 19.0% | 50.0% | 2.81 | 1,577.25 | 7.9% |
| 20k 2m 1k SL12/T20 | 9 sessions | 20,000 | custom-2m | 8 | 62 | 12/20 | Off | 1 | 6 | 1,000 | 2,000 | 20,000 | none | 4 | 3,682.57 | 18.4% | 75.0% | 11.14 | 713.99 | 3.6% |
| 1L 1m relaxed RR1 | 9 sessions | 100,000 | 1m-1m | 6 | 55 | 10/25 | 1:1 | 3 | 20 | 3,000 | 8,000 | 100,000 | none | 28 | 3,608.65 | 3.6% | 50.0% | 1.16 | 10,137.34 | 10.1% |
| 20k 1m 1.5k RR1 | 9 sessions | 20,000 | 1m-1m | 8 | 62 | 10/25 | 1:1 | 1 | 6 | 1,500 | 3,000 | 20,000 | none | 12 | 3,293.31 | 16.5% | 58.3% | 1.72 | 2,626.75 | 13.1% |
| 20k 2m SL8/T20 | 9 sessions | 20,000 | custom-2m | 8 | 62 | 8/20 | Off | 1 | 6 | 1,500 | 3,000 | 20,000 | none | 12 | 3,137.54 | 15.7% | 50.0% | 1.61 | 3,316.00 | 16.6% |
| 20k 2m SL12/T20 | 9 sessions | 20,000 | custom-2m | 8 | 62 | 12/20 | Off | 1 | 6 | 1,500 | 3,000 | 20,000 | none | 11 | 2,993.47 | 15.0% | 54.5% | 1.56 | 3,173.21 | 15.9% |
| 20k 2m strict RR1 | 9 sessions | 20,000 | custom-2m | 8 | 62 | 10/25 | 1:1 | 1 | 6 | 1,500 | 3,000 | 20,000 | none | 12 | 2,863.15 | 14.3% | 58.3% | 1.61 | 2,184.55 | 10.9% |
| 20k 5m 1k | 9 sessions | 20,000 | 5m-5m | 8 | 62 | 10/25 | Off | 1 | 6 | 1,000 | 2,000 | 20,000 | none | 4 | 2,187.65 | 10.9% | 50.0% | 3.14 | 1,283.02 | 6.4% |
| 20k 2m relaxed 1k | 9 sessions | 20,000 | custom-2m | 6 | 55 | 10/25 | Off | 1 | 6 | 1,000 | 2,000 | 20,000 | none | 5 | -1,938.56 | -9.7% | 20.0% | 0.37 | 3,406.29 | 17.0% |

## Historical 5-session tests

These were measured before the current multi-position and 10-minute close-window changes. They are kept for comparison, not as current defaults.

| Configuration | Trades | Net ₹ | Win % | PF | Max DD ₹ | Notes |
|---|---|---|---|---|---|---|
| 5s hard SL/TP | 8 | 16,329.33 | 62.5% | 5.36 | 2,898.12 | max open 1 |
| 5s profit lock 10/30 | 10 | 8,303.16 | 60.0% | 2.84 | 3,205.92 | max open 1 |
| 5s profit lock 20/50 | 8 | 14,077.04 | 62.5% | 4.76 | 2,898.12 | max open 1 |
| 5s 20/50 + 3m momentum | 8 | 14,219.83 | 62.5% | 4.79 | 2,898.12 | max open 1 |
| 5s 1:1 RR | 7 | 9,050.98 | 57.1% | 3.41 | 2,898.12 | max open 1 |
| 5s 1:2 RR | 7 | 8,020.21 | 42.9% | 2.43 | 6,266.99 | max open 1 |
| 5s 1:3 RR | 7 | 12,946.69 | 42.9% | 3.31 | 6,266.99 | max open 1 |
| 5s 2 trades/day cap | 5 | 5,721.56 | 40.0% | 2.53 | 2,898.12 | max open 1 |
| 5s 1-loss pause | 4 | 772.78 | 25.0% | 1.21 | 2,898.12 | max open 1 |

## What the sweep says

### 20k capital

- **Best balance:** 5m strict, ₹2,500 risk, max 1 open → +₹13,398, 66.7% win, PF 7.89, DD ₹1,754 (8.8% of capital).
- **Lowest risk:** 2m strict, ₹1,000 risk, SL 12 / target 20, max 1 open → +₹3,683, 75% win, PF 11.14, DD ₹714 (3.6% of capital).
- **Maximum profit:** 2m strict, ₹3,000 risk, max 1 open → +₹22,007, 61.5% win, PF 4.32, DD ₹3,093 (15.5% of capital).
- **Avoid multiple open positions at 20k:** 5m 2.5k, 2 open → +₹15,699 but DD ₹3,145 (15.7% of capital).

### 1L capital

- **Best net:** 2m strict, 1:3 RR, max 3 open → +₹36,294, 53.3% win, PF 3.96, DD ₹6,604 (6.6% of starting capital).
- **Best risk-adjusted:** 5m strict, RR off, max 3 open → +₹26,752, 70% win, PF 11.15, DD ₹3,856 (3.9% of capital).
- **Best trade count with positive expectancy:** 1m relaxed 1:1 → +₹3,609, 50% win, PF 1.16, 28 trades — high churn, not recommended as a default.

### 3 Dec alone

- The best single-day result was 1m relaxed with 1:1 RR: 5 trades, +₹4,982, 100% win. Across the other eight sessions the same settings lost ₹1,374 with PF 0.94, so it is an overfit, not a robust configuration.

> All results are small-sample research. The option surface is reconstructed where no chain archive exists. More sessions are required before treating any of these as durable.
