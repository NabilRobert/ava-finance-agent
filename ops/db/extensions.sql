-- Extensions Ava's database needs, created by an admin login before migrating
-- (the migration role can't create extensions). Idempotent.
-- pgvector stored the help index's embeddings (D8). Nothing uses it since D124; it and the
-- help_chunks table stay one release, then go together (docs/deploy.md).
CREATE EXTENSION IF NOT EXISTS vector;
