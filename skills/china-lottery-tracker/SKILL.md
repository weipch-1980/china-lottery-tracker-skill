---
name: china-lottery-tracker
description: Maintain a separate long-term archive for China's 双色球 and 超级大乐透. Use when the user uploads a real ticket, asks to verify a draw or prize, requests a weekly lottery report, needs a database backup or integrity check, or asks for five clearly non-predictive diversified combinations for the next issue. Do not use for other lottery games or for claims that historical results predict future draws.
metadata:
  short-description: 双色球与超级大乐透兑奖、周报和独立档案
---

# China Lottery Tracker

Use this skill only for **双色球 (`ssq`)** and **超级大乐透 (`dlt`)**. Keep all records in this plugin's independent SQLite database and never merge them into another project.

## Runtime setup

1. Determine the plugin root:
   - Prefer the `PLUGIN_ROOT` environment variable when available.
   - Otherwise resolve two parent directories above this `SKILL.md` file.
2. Run Python commands from the plugin root.
3. Store mutable records outside the installed source tree:
   - If `PLUGIN_DATA` is available, the CLI automatically uses `PLUGIN_DATA/lottery.sqlite3`.
   - `LOTTERY_TRACKER_DB` explicitly overrides that path.
   - In a normal source checkout, the fallback is `data/lottery.sqlite3`.
4. Initialize or check the database before processing records:

```bash
python -m lottery_tracker init
python -m lottery_tracker doctor
```

## Required ticket inputs

For a real ticket, capture and verify:

- game and issue number
- purchase date
- every selected number
- single, multiple, or banker-drag format
- multiplier
- whether a 大乐透 ticket includes additional play
- ticket amount and an optional local ticket reference

When the source is an image, inspect it visually and explicitly re-check ambiguous digits. Do not silently guess unclear numbers.

## Per-issue workflow

### 1. Preserve and transcribe the ticket

1. Keep the original ticket image or source record under the writable plugin-data directory when local file access is available.
2. Convert the ticket to the schema shown in `examples/ssq_ticket.json` or `examples/dlt_ticket.json` under the plugin root.
3. Compare the computed combination count and price with the printed amount.
4. Stop and re-check the transcription if they differ.
5. Import only after verification:

```bash
python -m lottery_tracker import-ticket <ticket.json>
```

Never store identity numbers, bank-card details, payment credentials, or other redemption-sensitive personal data.

### 2. Obtain the official draw

Prefer the built-in official adapters:

```bash
python -m lottery_tracker sync ssq --count 5
python -m lottery_tracker sync dlt --count 5
```

Use only the official China Welfare Lottery or China Sports Lottery source for a final result. If the official endpoint is unavailable, manually verify the official page, create a draw JSON from the matching example, and import it. Keep that result marked as manually verified rather than pretending it was fetched automatically.

### 3. Settle the issue

```bash
python -m lottery_tracker settle ssq <issue>
python -m lottery_tracker settle dlt <issue>
```

Apply the rule version selected by issue number. Do not estimate floating first- or second-prize amounts. Leave the amount pending until the official per-unit prize is available. Record temporary promotions or prize-pool adjustments separately and include them in verified totals only after an official-source check.

### 4. Report the result

For each real ticket, report:

- game, issue, and draw date
- official winning numbers
- ticket reference and stake
- winning tiers and winning-unit counts
- base, additional, and confirmed promotional prize amounts
- total verified prize, pending amount, and net result
- verification status
- official source and redemption-deadline note

State clearly when any amount or rule state remains pending. The physical ticket and official lottery authority remain authoritative.

### 5. Generate the next five combinations

```bash
python -m lottery_tracker recommend ssq <next-issue> --count 5
python -m lottery_tracker recommend dlt <next-issue> --count 5
```

These combinations are random selections with structural diversification and audit metadata. Never describe them as predictions or as improving the mathematical chance of any valid single combination. Do not encourage increased spending, loss-chasing, or guaranteed-win claims.

## Weekly workflow

At the end of each reporting week:

```bash
python -m lottery_tracker settle-all
python -m lottery_tracker weekly-report YYYY-MM-DD
python -m lottery_tracker doctor
python -m lottery_tracker backup
```

The weekly report must separate:

- actual purchase spending
- verified prize income
- pending or provisional amounts
- 双色球 and 超级大乐透 results
- cumulative spending, prizes, and net result
- theoretical recommendation back-testing, excluded from real profit and loss

## Final checks

Before declaring the task complete:

1. Confirm the game and issue match the ticket and draw.
2. Confirm all ticket numbers, multiplier, additional play, and printed amount were re-checked.
3. Confirm the draw source is official or explicitly marked manual/unverified.
4. Confirm floating prizes and special-rule states are not guessed.
5. Run `python -m lottery_tracker doctor`.
6. Distinguish real tickets from recommendations and verified money from pending money.
