"""The Table definitions the code uses match the database the migrations build: Alembic's
`check` compares the two and fails on any difference (a missing index, default or
constraint), so neither can drift from the other unnoticed. `make schema-check` runs this
alone."""

from alembic import command
from alembic.config import Config

from tests.conftest import REPO_ROOT, database_url


def test_the_table_definitions_match_the_migrations(template_database: str) -> None:
    config = Config(str(REPO_ROOT / "alembic.ini"))
    config.attributes["database_url"] = database_url("ava_owner", template_database)
    command.check(config)
