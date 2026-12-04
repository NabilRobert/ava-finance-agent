-- Extensions Ava's database needs, created by an admin login before migrating
-- (the migration role can't create extensions). Idempotent.
-- pgvector stores the help index's embeddings (D8).
CREATE EXTENSION IF NOT EXISTS vector;
