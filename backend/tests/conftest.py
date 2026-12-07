"""Safely isolate synthetic PostGIS cases from the history database."""

import os
from pathlib import Path
from uuid import uuid4

import psycopg
import pytest
from psycopg import sql
from psycopg.rows import dict_row

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def postgis_conn():
    dsn = os.environ.get("TEST_DATABASE_URL")
    if not dsn:
        pytest.skip("Set TEST_DATABASE_URL to run the PostGIS integration tests.")
    with psycopg.connect(dsn, autocommit=True, row_factory=dict_row) as connection:
        assert connection.info.dbname.endswith("_test")
        schema = sql.Identifier("fmb_" + uuid4().hex)
        connection.execute(sql.SQL("CREATE SCHEMA {}").format(schema))
        connection.execute(sql.SQL("SET search_path TO {}, public").format(schema))
        try:
            connection.execute((ROOT / "pipeline" / "schema.sql").read_text(), prepare=False)
            yield connection
        finally:
            connection.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(schema))
