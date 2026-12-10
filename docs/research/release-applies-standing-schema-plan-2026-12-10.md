# The release sets up each lane's standing tables and views: the plan (10 December 2026)

Arthur asked for a plan that mitigates the risks. Standing means never rebuilt: queues, ledgers, request tables, and
the published functions and views over them. A lane's rebuilt tables stay with its load.

| # | Step | Mitigates |
| --- | --- | --- |
| 1 | One file per lane, `<lane>/standing.sql`. It may hold only CREATE TABLE / INDEX IF NOT EXISTS, ALTER TABLE … ADD COLUMN IF NOT EXISTS, CREATE OR REPLACE FUNCTION / VIEW, GRANT and REVOKE. A test parses every file and fails on anything else (DROP, DELETE, TRUNCATE, UPDATE, other ALTERs) | a destructive statement |
| 2 | The same test checks every published view and function in a file is granted to the read and product logins | a missing grant |
| 3 | `support/schema`: applies the files as the owner login, each file in one transaction, with lock_timeout 5 s and statement_timeout 60 s; a lock timeout retries three times, 30 s apart, then fails | a lock that stalls the board |
| 4 | It applies only on the primary (`pg_is_in_recovery()` false) and skips the standby; the standby receives the change by replication | the wrong database |
| 5 | A ledger table records each file's sha256, commit and time; an unchanged file is skipped | needless locks every release |
| 6 | The release applies the target commit's files (read with `git show`) BEFORE it moves the copy; if any file fails, the copy is not moved and the result says which statement failed and why | code and database out of step; a view another view depends on |
| 7 | Tests on the sample database in a scratch schema: applied twice changes nothing; a view change that Postgres refuses leaves the release unmoved | all of the above, proven |
| 8 | Arthur runs the first apply himself; after that it runs with every release | the step's new power, on his word |
| 9 | First user: the companies lane's name search, moved out of the monitor (`name_ddl`). Other lanes' self-made tables move one at a time after | the definitions being split |

Each step is committed and tested before the next.
