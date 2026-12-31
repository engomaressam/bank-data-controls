# Bank data controls

Can you trust a bank's numbers, and who can read its customers' data? This project answers both with tests instead of promises.

It generates a year of bank data, plants 1,110 known errors in it, and then measures how many of them each check finds. The checked data goes from MySQL to a PostgreSQL warehouse, where every total has to match to the cent. Personal data is encrypted before it reaches the database, and the access rules are tested by signing in as each person.

All data is synthetic. The figures below come from [`results/`](results), and every push runs everything again on GitHub Actions and fails if they no longer match.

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

| Check | Planted | Flagged | Correct | Precision | Recall |
|---|---|---|---|---|---|
| Withdrawal stored as a negative amount | 200 | 200 | 200 | 100% | 100% |
| Account number that does not exist | 150 | 150 | 150 | 100% | 100% |
| Empty or impossible birth date | 50 | 50 | 50 | 100% | 100% |
| Transaction sent twice | 250 | 251 | 250 | 99.6% | 100% |
| Day and month swapped | 300 | 305 | 300 | 98.4% | 100% |
| Decimal point lost (amount x 100) | 120 | 123 | 116 | 94.3% | 96.7% |
| **Typing error that hits another real account** | 40 | 0 | 0 | | **0%** |

Three things I take from it:

- **The obvious date rule accuses honest rows.** "Value date more than ten days from the posting date" finds all 300 swapped dates, but 400 of its 700 hits are real corrections: 43% precision. Asking whether the date makes sense *after swapping it back* brings that to 98.4%. The 5 wrong hits are genuine back-dated entries, which the pipeline would "correct" by mistake.
- **Some errors leave no trace in the data.** A mistyped account number that belongs to somebody else looks perfectly normal. No rule here finds one, and a control list that doesn't say so is misleading. That error has to be stopped at entry, with a check digit.
- **A check can be broken and look fine.** My first birth-date rule found 17 of 50. MySQL 8.4 turned `CAST(NULLIF(birth_date, '') AS DATE)` into NULL for every row and only raised a warning. Only the planted errors showed it. Now a warning inside a check stops the run.

## Do the books match?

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
- **Erasing a person doesn't change the books.** Names live only in the vault, and the totals stay the same after the row is gone.

## Run it

You need Python 3.12 and Docker.

```bash
export MYSQL_ROOT_PASSWORD=choose-one PGPASSWORD=choose-one
export BANK_DATA_KEY=$(python -c "import secrets; print(secrets.token_hex(32))")
docker compose up -d
pip install -r requirements.txt
python -m pytest        # 35 tests; 11 of them need no database
python -m bankctl       # the whole run, rewrites results/
```

It drops and recreates the databases `bank_staging`, `bank_core` and `bank_vault` and the PostgreSQL schema `dw`, so point it only at servers made for it.

| Folder | What is in it |
|---|---|
| [`bankctl/`](bankctl) | generator, pipeline, reconciliation, encryption, access tests |
| [`sql/mysql/checks/`](sql/mysql/checks) | one file per check, each a single query |
| [`sql/`](sql) | the MySQL schema, the load, the access rules, the PostgreSQL star schema |
| [`tests/`](tests) | the promises above, as tests |

## Limits

- The errors are ones I planted, at rates I chose. Real files have stranger ones, and these precision figures won't carry over.
- MySQL's binary log keeps the raw rows that passed through staging. A real system would encrypt that log or load the personal data without staging it.
- There is no key rotation. The key comes from an environment variable; in production it belongs in a key vault.

The idea came from the capstone of the IBM Data Management Professional Certificate, which I finished in December 2026. Its sample has 20 transactions, and I wanted to see the same controls work on 200,000. No course data or text is used here.
