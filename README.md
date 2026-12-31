# Bank data controls

[![controls](https://github.com/engomaressam/bank-data-controls/actions/workflows/controls.yml/badge.svg)](https://github.com/engomaressam/bank-data-controls/actions/workflows/controls.yml)

Can you trust a bank's numbers, and who can read its customers' data? This project answers both with tests instead of promises.

It generates a year of bank data with 200,000 transactions, plants 1,110 known errors in it, and then measures how many of them each check finds. The checked data goes from MySQL to a PostgreSQL warehouse, where every total has to match to the cent. After staging, personal data is kept only in encrypted form, with the key outside the database, and the access rules are tested by signing in as each person.

All data is synthetic. The figures below come from [`results/`](results), and every push runs everything again on GitHub Actions and fails if a result file changes.

The same results as a [dashboard on Tableau Public](https://public.tableau.com/app/profile/omar.essam3753/viz/Bankdatacontrols/Bankdatacontrolsgenerateddatanorealbank).

```mermaid
flowchart LR
  F[CSV files<br>200,000 transactions] --> S[(MySQL<br>staging)]
  S --> C{SQL checks}
  C -->|certain correction| K[(MySQL core)]
  C -->|clean| K
  C -->|needs a person| H[(held)]
  S -->|encrypted in Python| V[(MySQL vault)]
  K --> W[(PostgreSQL<br>star schema)]
  K <-->|totals must match| W
```

## What the checks find

One data set could be luck, so every check is scored on ten, each with its own random year and 1,110 planted errors:

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="results/figures/detection-dark.svg">
  <img alt="Bar chart of the errors found and missed in ten data sets; the table below has the same numbers" src="results/figures/detection-light.svg">
</picture>

| Check | Planted | Found | False alarms | Precision, worst to best | Recall, worst to best |
|---|---|---|---|---|---|
| Withdrawal stored as a negative amount | 2,000 | 2,000 | 0 | 100% | 100% |
| Account number that does not exist | 1,500 | 1,500 | 0 | 100% | 100% |
| Empty or impossible birth date | 500 | 500 | 0 | 100% | 100% |
| Transaction sent twice | 2,500 | 2,500 | 19 | 97.7% to 100% | 100% |
| Day and month swapped | 3,000 | 3,000 | 41 | 97.7% to 99.7% | 100% |
| Decimal point lost (amount x 100) | 1,200 | 1,109 | 104 | 85.0% to 94.3% | 88.3% to 97.5% |
| **Another customer's account number** | 400 | 3 | | | **0% to 2.5%** |

Four things I take from it:

- **One run would have flattered me.** The first data set gave the decimal-point check 94.3% precision. That turned out to be the best of the ten; the worst is 85.0%.
- **The obvious date rule accuses honest rows.** "Value date more than ten days from the posting date" finds every swapped date, but 4 in 7 of its hits are real corrections: 43% precision. Asking whether the date makes sense *after swapping it back* brings that to at least 97.7%. The 41 wrong hits are genuine back-dated entries, which the pipeline "corrects" by mistake.
- **Some errors look perfectly normal.** That is a transaction booked to another customer's account. The 3 found of 400 are accidents: another check happened to object to the row. A control list that doesn't say so is misleading. The next section looks at where to stop this error instead.
- **A check can be broken and look fine.** My first birth-date rule found 17 of 50. MySQL 8.4 turned `CAST(NULLIF(birth_date, '') AS DATE)` into NULL for every row and only raised a warning. Only the planted errors showed it. Now a warning inside a check stops the run.

## The error the data does not show

It has to be stopped while the account number is being typed. To see how well that can work, I took 6,500 account numbers, made every possible typing error of three kinds on each of them, and counted how many land in somebody else's account:

| Account numbers | One digit wrong | Two neighbours swapped | Two digits wrong |
|---|---|---|---|
| Consecutive, no check digit | **42%** | **33%** | **15%** |
| Consecutive, 1 check digit (Luhn, as on bank cards) | 0 | 0.76% | 2.3% |
| Consecutive, 2 check digits (mod 97, as in an IBAN) | 0 | 0 | 0.25% |
| Random 8 digits, no check digit | 0.007% | 0.005% | 0.007% |

Numbering accounts one after the other is what makes a typing error dangerous: nearly half of the single-digit errors hit a real customer. One check digit refuses all of those; two also refuse every swap of neighbours.

A check digit doesn't help when somebody picks the wrong customer, because that number is valid. For that, the screen has to show the account holder's name before the booking.

## Do the books match?

This is the first of the ten data sets, taken all the way to the warehouse:

| | |
|---|---|
| Transactions in the file | 200,000 |
| Loaded | 199,476 (505 of them corrected and marked) |
| Held for a person to decide | 524 |
| Unexplained | 0 rows, 0.00 |
| Total in MySQL and in PostgreSQL | 30,108,955.56 in both |
| Groups compared (month, branch, type) | 665, none differs |

One test changes a single amount in the warehouse by one cent and expects the reconciliation to fail.

## Who can read what?

| | Teller | Finance | Analyst | Privacy officer |
|---|---|---|---|---|
| Read encrypted personal data | yes | no | no | yes |
| Erase a person | no | no | no | yes |
| Read customers, without names | yes | no | no | no |
| Read transactions | yes | yes | no | no |
| Book a transaction | yes | no | no | no |
| Change or delete a transaction | no | no | no | no |
| Read held transactions | no | yes | no | no |
| Read totals by branch and month | no | no | yes | no |

- **MySQL adds rights up.** One `GRANT SELECT ON *.*` for a report tool opens every table, and the grants on the sensitive table still look clean. [A test](tests/test_access.py) makes exactly that mistake. The audit in [`access.py`](bankctl/access.py) finds it, because it follows every route: global, database, table, column and role.
- **The key never reaches the database.** Values are encrypted in Python with AES-256-GCM, so whoever reads the table through that grant gets ciphertext. Each value is tied to its customer and its field, so it can't be copied to another row.
- **Nothing readable is left behind.** A test searches every text and binary column of both databases for an e-mail address.
- **The key can be replaced while people work.** Every value names its key, so old and new work side by side. A test stops the replacement after 1,000 of 5,000 people, looks customers up on both keys, finishes it, and then shows that the old key opens nothing.
- **Erasing a person doesn't change the books.** Names live only in the vault, and the totals stay the same after the row is gone.

## Run it

You need Python 3.12 and Docker.

```bash
export MYSQL_ROOT_PASSWORD=choose-one PGPASSWORD=choose-one
export BANK_DATA_KEY=$(python -c "import secrets; print(secrets.token_hex(32))")
docker compose up -d
pip install -r requirements.txt
python -m pytest               # 50 tests; 23 of them need no database
python -m bankctl              # the whole run, rewrites results/
python -m bankctl.seeds        # the checks on ten data sets
python -m bankctl.checkdigit   # the typing errors; needs no database
python -m bankctl.figures      # the chart
```

It drops and recreates the databases `bank_staging`, `bank_core` and `bank_vault` and the PostgreSQL schema `dw`, so point it only at servers made for it.

| Folder | What is in it |
|---|---|
| [`bankctl/`](bankctl) | generator, pipeline, reconciliation, encryption, access tests |
| [`sql/mysql/checks/`](sql/mysql/checks) | one file per check, each a single query |
| [`sql/`](sql) | the MySQL schema, the load, the access rules, the PostgreSQL star schema |
| [`tests/`](tests) | the promises above, as tests |
| [`results/`](results) | every figure on this page. [`exceptions.csv`](results/exceptions.csv) lists each error found, missed or wrongly reported, and what happened to it; [`books.csv`](results/books.csv) has the 665 groups side by side |

## Limits

- The errors are ones I planted, at rates I chose. Real files have stranger ones, and these precision figures won't carry over.
- MySQL's binary log keeps the raw rows that passed through staging. A real system would encrypt that log or load the personal data without staging it.
- The key comes from an environment variable; in production it belongs in a key vault, which would also start the replacement.

The idea came from the capstone of the IBM Data Management Professional Certificate, which I finished in December 2026. Its sample has 20 transactions, and I wanted to see the same controls work on 200,000. No course data or text is used here.
