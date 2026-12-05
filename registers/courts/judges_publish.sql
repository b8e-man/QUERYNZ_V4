-- registers/courts/judges.py: the judges and their mentions, published (Arthur, 5 December 2026)

-- one row per judge, with how many judgment mentions and judgments joined to them
CREATE OR REPLACE VIEW pub.court_judges AS
SELECT j.key, j.name, j.benches, j.since, j.notices,
       (SELECT count(*) FROM courts.judge_mentions m WHERE m.judge = j.key) AS mentions
  FROM courts.judges j;

-- one row per judge a judgment names: the judge it is (joined), or the judges it could be (ambiguous), or none
CREATE OR REPLACE VIEW pub.court_judge_mentions AS
SELECT m.person, m.judge, j.name AS judge_name, m.outcome, m.candidates, m.person AS key
  FROM courts.judge_mentions m LEFT JOIN courts.judges j ON j.key = m.judge;
