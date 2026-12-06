CREATE TABLE events (id integer, tag varchar, payload varchar, ts date);

INSERT INTO events VALUES
  (1, 'core : web', 'a, b, c', DATE '2026-01-05'),
  (2, 'core : api', 'd, e', DATE '2026-02-10'),
  (3, 'ops', 'f', DATE '2026-03-15'),
  (4, 'ops : web', 'g, h', DATE '2026-04-20');

CREATE TABLE report_tr AS
SELECT id,
       if(id > 2, 'big', 'small') AS klass,
       year(ts) AS yr,
       array_join(transform(split(tag, ' : '), x -> trim(x)), '|') AS tags,
       array_join(split(payload, ', '), '|') AS payload_flat
FROM events;
