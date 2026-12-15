-- An edition is immutable. A running client stays pinned while a new one is published.
CREATE TABLE atlas_edition (
  edition text PRIMARY KEY CHECK (edition ~ '^[0-9a-f]{64}$'),
  dataset text NOT NULL,
  pack text NOT NULL,
  encoder text NOT NULL,
  stats jsonb NOT NULL,
  created timestamptz NOT NULL DEFAULT now(),
  UNIQUE (edition, pack)
);
CREATE TABLE atlas_head (
  pack text PRIMARY KEY,
  edition text NOT NULL,
  FOREIGN KEY (edition, pack) REFERENCES atlas_edition(edition, pack)
);
CREATE TABLE atlas_game (
  edition text NOT NULL REFERENCES atlas_edition,
  app bigint NOT NULL,
  title text NOT NULL,
  alias text,
  tags integer[] NOT NULL,
  cues text[] NOT NULL,
  reviews integer,
  leads smallint NOT NULL CHECK (leads >= 0),
  anchors smallint NOT NULL CHECK (anchors >= 0),
  PRIMARY KEY (edition, app)
);
CREATE INDEX atlas_title ON atlas_game (edition, lower(title),app);
CREATE INDEX atlas_tags ON atlas_game USING gin(tags);
CREATE TABLE atlas_source (
  edition text NOT NULL,
  app bigint NOT NULL,
  ref text NOT NULL,
  channel text NOT NULL CHECK (channel IN ('listing','announcement','review','catalog')),
  digest text NOT NULL,
  metadata jsonb NOT NULL,
  PRIMARY KEY (edition, ref),
  UNIQUE (edition, app, ref),
  FOREIGN KEY (edition, app) REFERENCES atlas_game
);
CREATE TABLE atlas_unit (
  edition text NOT NULL REFERENCES atlas_edition,
  key text NOT NULL,
  kind text NOT NULL CHECK (kind IN ('change','reaction','report','attribution','lead','study')),
  app bigint,
  ref text,
  topics text[] NOT NULL CHECK (cardinality(topics) > 0),
  phase text,
  op text,
  payload jsonb NOT NULL,
  body_hash text NOT NULL,
  terms tsvector NOT NULL,
  embedding vector(384),
  PRIMARY KEY (edition, key),
  FOREIGN KEY (edition, app, ref) REFERENCES atlas_source (edition, app, ref),
  CHECK ((kind = 'study' AND app IS NULL AND ref IS NULL) OR
         (kind <> 'study' AND app IS NOT NULL AND ref IS NOT NULL)),
  CHECK ((kind = 'change') = (phase IS NOT NULL AND op IS NOT NULL))
);
CREATE INDEX atlas_filter ON atlas_unit(edition, kind, app);
CREATE INDEX atlas_op ON atlas_unit(edition, phase, op) WHERE phase IS NOT NULL;
CREATE INDEX atlas_lex ON atlas_unit USING gin(terms);
CREATE INDEX atlas_topics ON atlas_unit USING gin(topics);
CREATE TABLE atlas_edge (
  edition text NOT NULL,
  study text NOT NULL,
  note text NOT NULL,
  perspective text NOT NULL CHECK (perspective IN ('support','counter')),
  PRIMARY KEY (edition, study, note),
  FOREIGN KEY (edition, study) REFERENCES atlas_unit,
  FOREIGN KEY (edition, note) REFERENCES atlas_unit,
  CHECK (study <> note)
);
CREATE INDEX atlas_note_edges ON atlas_edge (edition,note);

-- Scoped review tickets hold a fixed objection code. They cannot edit sources.
CREATE TABLE atlas_ticket (
  id text PRIMARY KEY CHECK (id ~ '^[0-9a-f]{64}$'),
  edition text NOT NULL,
  study text NOT NULL,
  note text NOT NULL,
  context_hash text NOT NULL,
  concern text NOT NULL CHECK (concern IN ('version','condition','population','measurement','alternative')),
  created timestamptz NOT NULL DEFAULT now(),
  FOREIGN KEY (edition,study,note) REFERENCES atlas_edge
);
CREATE INDEX atlas_scoped ON atlas_ticket(edition,context_hash,study);
CREATE TABLE atlas_review (
  id text NOT NULL REFERENCES atlas_ticket,
  step integer NOT NULL CHECK (step > 0),
  status text NOT NULL CHECK (status IN ('pending','accepted','dismissed','withdrawn')),
  created timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (id,step),
  CHECK ((step = 1) = (status = 'pending'))
);
