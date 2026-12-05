import hashlib
import sqlite3
from contextlib import closing
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from app import backup
from app.core.config import Settings
from app.modules.files.backends.s3 import S3StorageBackend

CONTENT = b"quarterly notes\n"
CHECKSUM = hashlib.sha256(CONTENT).hexdigest()
ROWS = (
    ("one", "local", "journal/one.txt", len(CONTENT), CHECKSUM, None),
    ("two", "s3", "journal/two.txt", len(CONTENT), None, "2026-12-01"),
)
SCHEMA = """
    CREATE TABLE file_records (
        id TEXT PRIMARY KEY, storage_backend TEXT, storage_key TEXT,
        size_bytes INTEGER, checksum_sha256 TEXT, deleted_at TEXT
    );
    CREATE TABLE journal_entries (id INTEGER PRIMARY KEY, content TEXT);
    CREATE TABLE document_previews (file_id TEXT PRIMARY KEY, cache_path TEXT);
    INSERT INTO journal_entries VALUES (1, 'private journal');
    INSERT INTO document_previews VALUES ('one', '/old-host/cache.pdf');
"""


def seed_database(path: Path) -> sqlite3.Connection:
    db = sqlite3.connect(path)
    db.execute("PRAGMA journal_mode=WAL")
    db.execute("PRAGMA wal_autocheckpoint=0")
    db.executescript(SCHEMA)
    db.executemany("INSERT INTO file_records VALUES (?, ?, ?, ?, ?, ?)", ROWS)
    db.commit()
    return db


@pytest.fixture
def source(tmp_path, monkeypatch):
    uploads = tmp_path / "uploads"
    path = uploads / ROWS[0][2]
    path.parent.mkdir(parents=True)
    path.write_bytes(CONTENT)

    def get_object(*, Bucket, Key):
        assert (Bucket, Key) == ("test-bucket", ROWS[1][2])
        return {"Body": BytesIO(CONTENT)}

    monkeypatch.setattr(S3StorageBackend, "_client", lambda _backend: SimpleNamespace(get_object=get_object))
    db_path = tmp_path / "source.db"
    settings = Settings(
        app_env="dev", database_url=f"sqlite+aiosqlite:///{db_path}", upload_dir=str(uploads),
        s3_bucket="test-bucket",
    )
    with closing(seed_database(db_path)):
        yield settings


@pytest.mark.asyncio
async def test_backup_and_restore_wal_database_with_local_and_s3_files(tmp_path, source):
    bundle = tmp_path / "bundle"
    manifest = await backup.create_backup(source, bundle)
    assert manifest == backup.verify_backup(bundle)
    assert len(manifest.attachments) == 2
    assert [item.name for item in (bundle / "objects").iterdir()] == [CHECKSUM]

    target = tmp_path / "restored"
    await backup.restore_backup(bundle, target)
    with closing(sqlite3.connect(target / "lifeos.sqlite3")) as db:
        assert db.execute("SELECT * FROM journal_entries").fetchall() == [(1, "private journal")]
        assert db.execute("SELECT * FROM document_previews").fetchall() == []
        files = db.execute(
            "SELECT storage_backend, storage_key, checksum_sha256, deleted_at FROM file_records ORDER BY id"
        ).fetchall()

    assert [row[0] for row in files] == ["local", "local"]
    assert [row[2] for row in files] == [CHECKSUM, CHECKSUM]
    assert files[1][3] == "2026-12-01"
    assert files[0][1] != files[1][1]
    assert [(target / "uploads" / row[1]).read_bytes() for row in files] == [CONTENT, CONTENT]
    assert (target / "RESTORED").is_file()

    with closing(sqlite3.connect(Path(source.database_url.split("///", 1)[1]))) as db:
        assert db.execute("SELECT storage_backend, storage_key FROM file_records ORDER BY id").fetchall() == [
            row[1:3] for row in ROWS
        ]


@pytest.mark.asyncio
async def test_restore_rejects_corrupt_bytes_and_existing_destination(tmp_path, source):
    bundle = tmp_path / "bundle"
    await backup.create_backup(source, bundle)
    target = tmp_path / "restored"
    target.mkdir()
    sentinel = target / "existing"
    sentinel.write_text("keep me")
    with pytest.raises(backup.BackupError, match="already exists"):
        await backup.restore_backup(bundle, target)
    assert sentinel.read_text() == "keep me"

    (bundle / "objects" / CHECKSUM).write_bytes(b"corrupt data")
    new_target = tmp_path / "fresh"
    with pytest.raises(backup.BackupError, match="checksum mismatch"):
        await backup.restore_backup(bundle, new_target)
    assert not new_target.exists()


@pytest.mark.asyncio
async def test_missing_attachment_prevents_publishing_a_bundle(tmp_path, source):
    (Path(source.upload_dir) / ROWS[0][2]).unlink()
    destination = tmp_path / "backup"
    with pytest.raises(backup.BackupError, match="Could not read registered attachment one"):
        await backup.create_backup(source, destination)
    assert not destination.exists()


@pytest.mark.asyncio
async def test_postgres_tool_uses_explicit_connection_without_password_in_arguments(monkeypatch):
    child = SimpleNamespace(wait=AsyncMock(return_value=0))
    launch = AsyncMock(return_value=child)
    monkeypatch.setattr(backup.asyncio, "create_subprocess_exec", launch)
    url = backup.database_url("postgresql://owner:private@localhost:5434/lifeos_test")
    await backup.postgres_tool("pg_restore", "--single-transaction", "lifeos.dump", url=url)
    args = launch.await_args.args
    env = launch.await_args.kwargs["env"]
    assert "--dbname=postgresql://owner@localhost:5434/lifeos_test" in args
    assert all("private" not in arg for arg in args)
    assert env["PGPASSWORD"] == "private"
