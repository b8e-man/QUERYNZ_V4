-- registers/trusts/build.py: the trusts, published (Arthur, 5 December 2026). No view carries an address: none is read.
-- A suppressed holder or director is "[name suppressed]" in every view; the row and the shares stay.

-- one row per current parcel held jointly or by a trustee, nominee or custodian; `candidate` is a candidate group the
-- links method has NOT ruled on (`candidate_ruling` says so)
CREATE OR REPLACE VIEW pub.trust_parcels AS
SELECT p.key, p.entity_key, p.company, p.company_number, p.nzbn, p.parcel, p.shares, p.issued, p.holders, p.joint,
       p.trustee, p.name, p.started_on, p.candidate,
       CASE WHEN p.candidate IS NULL THEN NULL ELSE g.ruling END AS candidate_ruling,
       (SELECT array_agg(h.name ORDER BY h.position) FROM trusts.holdings h WHERE h.parcel_key = p.key) AS holder_names,
       p.document, p.place
  FROM trusts.parcels p LEFT JOIN trusts.candidate_groups g ON g.key = p.candidate;

-- one row per holding in those parcels: the holder as filed, its word, and the company it is where one is found
CREATE OR REPLACE VIEW pub.trust_holdings AS
SELECT h.key, h.parcel_key, h.position, h.name, h.suppressed, h.holder_type, h.word, h.holder_key, h.basis, h.shares,
       c.name AS holder_company
  FROM trusts.holdings h LEFT JOIN pub.companies c ON c.key = h.holder_key;

-- the people behind a company holder: its current directors as the companies register lists them
CREATE OR REPLACE VIEW pub.trust_holder_people AS
SELECT b.holder_key || '/' || b.director_key AS key, b.holder_key, b.director_key, b.name, b.suppressed, b.appointed_on
  FROM trusts.behind b;

-- parcels in two or more companies held by the identical set of holder names: CANDIDATE trusts, unruled
CREATE OR REPLACE VIEW pub.trust_candidate_groups AS
SELECT key, holder_names, parcels, companies, ruling,
       'same co-holders across companies: an identity claim the links method has not ruled on' AS note
  FROM trusts.candidate_groups;

-- one row per trust an MP or a councillor declared, by its declared name; `holder_key` only where a company of exactly
-- that name holds a parcel here
CREATE OR REPLACE VIEW pub.trust_declared AS
SELECT d.key, d.source, d.body, d.member, d.declared, d.capacity, d.first_as_at, d.last_as_at, d.years, d.rows,
       d.holder_key, c.name AS holder_company, d.holdings
  FROM trusts.declared d LEFT JOIN pub.companies c ON c.key = d.holder_key;
