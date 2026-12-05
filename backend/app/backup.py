"""Operator CLI for backing up the LifeOS database and registered attachments."""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import os
import shutil
import sqlite3
import sys
from contextlib import closing, contextmanager
from datetime import datetime
from pathlib import Path
from typing import Literal

import asyncpg
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy.engine import URL, make_url
from sqlalchemy.exc import ArgumentError

from app.core.config import Settings, get_settings
from app.core.exceptions import AppError
from app.core.timezone import utc_now
from app.modules.files.backends import resolve_backend
from app.modules.files.backends.base import StorageBackend

MANIFEST = "manifest.json"
DUMP_NAMES = {"sqlite": "lifeos.sqlite3", "postgresql": "lifeos.dump"}
FILE_ROWS = """
    SELECT id, storage_backend, storage_key, size_bytes, checksum_sha256
    FROM file_records ORDER BY id
"""
BLOCK_SIZE = 1024 * 1024
RESTORE_DATABASE_ENV = "LIFEOS_RESTORE_DATABASE_URL"


class BackupError(Exception):
    pass


class FileReference(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str
    storage_backend: Literal["local", "s3"]
    storage_key: str
    size_bytes: int = Field(ge=0)
    checksum_sha256: str | None

    def restored_key(self) -> str:
        # Keep a distinct storage key for each record, even if the bytes match.
        return "restored/" + hashlib.sha256(self.id.encode()).hexdigest()


class Attachment(FileReference):
    blob_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")


class BackupManifest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    format_version: Literal[1]
    created_at: datetime
    database: Literal["sqlite", "postgresql"]
    database_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    attachments: list[Attachment]


@contextmanager
def new_directory(path: Path):
    try:
        path.mkdir(mode=0o700)
    except FileExistsError as exc:
        raise BackupError(f"Destination already exists: {path}") from exc
    try:
        yield path
    except BaseException:
        shutil.rmtree(path)
        raise


def file_digest(path: Path) -> str:
    if path.is_symlink() or not path.is_file():
        raise BackupError(f"Missing or invalid backup file: {path.name}")
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while chunk := stream.read(BLOCK_SIZE):
            digest.update(chunk)
    return digest.hexdigest()


def copy_verified(source: Path, target: Path, sha256: str) -> None:
    shutil.copyfile(source, target)
    if file_digest(target) != sha256:
        raise BackupError(f"Checksum mismatch while copying {source.name}")


def open_sqlite(path: Path) -> sqlite3.Connection:
    return sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)


def sqlite_references(path: Path) -> list[FileReference]:
    with closing(open_sqlite(path)) as db:
        if db.execute("PRAGMA integrity_check").fetchone() != ("ok",):
            raise BackupError("SQLite integrity check failed")
        db.row_factory = sqlite3.Row
        return [FileReference.model_validate(dict(row)) for row in db.execute(FILE_ROWS)]


def snapshot_sqlite(source: Path, dump: Path) -> list[FileReference]:
    if not source.is_file():
        raise BackupError("SQLite source must be an existing on-disk database")
    with closing(open_sqlite(source)) as original, closing(sqlite3.connect(dump)) as snapshot:
        original.backup(snapshot)
        # A bundle must be readable without SQLite journal sidecars.
        snapshot.execute("PRAGMA journal_mode=DELETE")
    return sqlite_references(dump)


def database_url(raw: str) -> URL:
    try:
        return make_url(Settings.normalize_database_url(raw))
    except (ArgumentError, ValueError) as exc:
        raise BackupError("Invalid database URL") from exc


def postgres_dsn(url: URL) -> str:
    return url.set(drivername="postgresql").render_as_string(hide_password=False)


def postgres_tool_env(url: URL) -> dict[str, str]:
    # Keep credentials out of command-line arguments and out of diagnostic output.
    if "sslpassword" in url.query:
        raise BackupError("Use a PostgreSQL client configuration for encrypted TLS keys")
    public_url = URL.create(
        "postgresql", username=url.username, host=url.host, port=url.port, database=url.database,
        query={key: value for key, value in url.query.items() if key != "password"},
    )
    env = {**os.environ, "PGDATABASE": public_url.render_as_string(hide_password=False)}
    password = url.password or url.query.get("password")
    if isinstance(password, str):
        env["PGPASSWORD"] = password
    return env


async def postgres_tool(command: str, *args: str, url: URL) -> None:
    env = postgres_tool_env(url)
    try:
        child = await asyncio.create_subprocess_exec(
            command, "--no-password", f"--dbname={env['PGDATABASE']}", *args,
            env=env, stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL,
        )
    except FileNotFoundError as exc:
        raise BackupError(f"{command} is required for PostgreSQL backups and restores") from exc
    try:
        return_code = await child.wait()
    except asyncio.CancelledError:
        if child.returncode is None:
            child.terminate()
            await child.wait()
        raise
    if return_code:
        raise BackupError(f"{command} failed with exit code {return_code}. Check connection, privileges and tool version.")


async def snapshot_postgres(url: URL, dump: Path) -> list[FileReference]:
    db = await asyncpg.connect(postgres_dsn(url))
    try:
        async with db.transaction(isolation="repeatable_read", readonly=True):
            snapshot = await db.fetchval("SELECT pg_export_snapshot()")
            rows = await db.fetch(FILE_ROWS)
            await postgres_tool(
                "pg_dump", "--format=custom", "--no-owner", "--no-privileges",
                f"--snapshot={snapshot}", f"--file={dump}", url=url,
            )
            return [FileReference.model_validate(dict(row)) for row in rows]
    finally:
        await db.close()


async def store_attachments(
    objects: Path, refs: list[FileReference], settings: Settings,
) -> list[Attachment]:
    objects.mkdir(mode=0o700)
    backends: dict[str, StorageBackend] = {}
    attachments = []
    for ref in refs:
        if ref.storage_backend not in backends:
            backends[ref.storage_backend] = resolve_backend(ref.storage_backend, settings)
        backend = backends[ref.storage_backend]
        staging = objects / ".blob"
        digest = hashlib.sha256()
        size = 0
        try:
            with staging.open("xb") as stream:
                async for chunk in await backend.open(ref.storage_key):
                    digest.update(chunk)
                    stream.write(chunk)
                    size += len(chunk)
        except AppError as exc:
            raise BackupError(f"Could not read registered attachment {ref.id}") from exc
        sha256 = digest.hexdigest()
        if size != ref.size_bytes or (ref.checksum_sha256 and ref.checksum_sha256.lower() != sha256):
            raise BackupError(f"Registered attachment {ref.id} differs from the database snapshot")
        blob = objects / sha256
        if blob.exists():
            staging.unlink()
        else:
            staging.rename(blob)
        attachments.append(Attachment(**ref.model_dump(), blob_sha256=sha256))
    return attachments


def publish_manifest(directory: Path, manifest: BackupManifest) -> None:
    incomplete = directory / ".manifest.json"
    incomplete.write_text(manifest.model_dump_json(indent=2) + "\n", encoding="utf-8")
    incomplete.rename(directory / MANIFEST)


async def create_backup(settings: Settings, destination: Path) -> BackupManifest:
    url = database_url(settings.database_url)
    kind = url.get_backend_name()
    if kind not in DUMP_NAMES:
        raise BackupError("Expected a SQLite or PostgreSQL source")
    with new_directory(destination):
        dump = destination / DUMP_NAMES[kind]
        if kind == "sqlite":
            refs = snapshot_sqlite(Path(url.database or ""), dump)
        else:
            refs = await snapshot_postgres(url, dump)
        attachments = await store_attachments(destination / "objects", refs, settings)
        manifest = BackupManifest(
            format_version=1, created_at=utc_now(), database=kind,
            database_sha256=file_digest(dump), attachments=attachments,
        )
        publish_manifest(destination, manifest)
        return manifest


def verify_references(refs: list[FileReference], manifest: BackupManifest) -> None:
    actual = [ref.model_dump() for ref in refs]
    expected = [ref.model_dump(exclude={"blob_sha256"}) for ref in manifest.attachments]
    if actual != sorted(expected, key=lambda row: row["id"]):
        raise BackupError("Database file records differ from the attachment manifest")


def verify_backup(bundle: Path) -> BackupManifest:
    path = bundle / MANIFEST
    if path.is_symlink() or not path.is_file():
        raise BackupError("Backup manifest missing. The bundle may be incomplete.")
    try:
        manifest = BackupManifest.model_validate_json(path.read_bytes())
    except ValidationError as exc:
        raise BackupError("Invalid or unsupported backup manifest") from exc
    dump = bundle / DUMP_NAMES[manifest.database]
    if file_digest(dump) != manifest.database_sha256:
        raise BackupError("Database snapshot checksum mismatch")
    if manifest.database == "sqlite":
        verify_references(sqlite_references(dump), manifest)
    else:
        with dump.open("rb") as stream:
            if stream.read(5) != b"PGDMP":
                raise BackupError("Expected a custom-format PostgreSQL dump")

    objects = bundle / "objects"
    if objects.is_symlink() or not objects.is_dir():
        raise BackupError("Backup attachments directory missing or invalid")
    checked: dict[str, int] = {}
    ids = set()
    for ref in manifest.attachments:
        if ref.id in ids:
            raise BackupError("Duplicate file record in the backup manifest")
        ids.add(ref.id)
        sha256 = ref.blob_sha256
        if sha256 not in checked:
            path = objects / sha256
            if file_digest(path) != sha256:
                raise BackupError(f"Attachment checksum mismatch for file {ref.id}")
            checked[sha256] = path.stat().st_size
        if checked[sha256] != ref.size_bytes or (ref.checksum_sha256 and ref.checksum_sha256.lower() != sha256):
            raise BackupError(f"Attachment metadata mismatch for file {ref.id}")
    return manifest


def restore_sqlite(dump: Path, destination: Path, manifest: BackupManifest) -> None:
    target = destination / DUMP_NAMES["sqlite"]
    copy_verified(dump, target, manifest.database_sha256)
    with closing(sqlite3.connect(target)) as db, db:
        db.executemany(
            "UPDATE file_records SET storage_backend = 'local', storage_key = ?, checksum_sha256 = ? WHERE id = ?",
            [(ref.restored_key(), ref.blob_sha256, ref.id) for ref in manifest.attachments],
        )
        if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='document_previews'").fetchone():
            db.execute("DELETE FROM document_previews")


async def restore_postgres(url: URL, dump: Path, destination: Path, manifest: BackupManifest) -> None:
    if url.get_backend_name() != "postgresql" or not url.database or url.database in ("postgres", "template0", "template1"):
        raise BackupError(f"{RESTORE_DATABASE_ENV} must name a fresh PostgreSQL database")
    db = await asyncpg.connect(postgres_dsn(url))
    try:
        if not await db.fetchval("SELECT pg_try_advisory_lock(837196636501)"):
            raise BackupError("A restore is already using the PostgreSQL destination")
        occupied = await db.fetchval("""
            SELECT EXISTS(
                SELECT 1 FROM pg_namespace
                WHERE nspname NOT IN ('public', 'information_schema') AND nspname !~ '^pg_'
            ) OR EXISTS(
                SELECT 1 FROM pg_class WHERE relnamespace = 'public'::regnamespace
            ) OR EXISTS(
                SELECT 1 FROM pg_proc WHERE pronamespace = 'public'::regnamespace
            ) OR EXISTS(
                SELECT 1 FROM pg_type WHERE typnamespace = 'public'::regnamespace
            ) OR EXISTS(
                SELECT 1 FROM pg_extension WHERE extname <> 'plpgsql'
            )
        """)
        if occupied:
            raise BackupError("PostgreSQL destination must be empty")
        staged_dump = destination / DUMP_NAMES["postgresql"]
        copy_verified(dump, staged_dump, manifest.database_sha256)
        await postgres_tool(
            "pg_restore", "--single-transaction", "--exit-on-error", "--no-owner", "--no-privileges",
            str(staged_dump), url=url,
        )
        async with db.transaction():
            verify_references([FileReference.model_validate(dict(row)) for row in await db.fetch(FILE_ROWS)], manifest)
            await db.executemany(
                "UPDATE file_records SET storage_backend = 'local', storage_key = $1, checksum_sha256 = $2 WHERE id = $3",
                [(ref.restored_key(), ref.blob_sha256, ref.id) for ref in manifest.attachments],
            )
            if await db.fetchval("SELECT to_regclass('public.document_previews') IS NOT NULL"):
                await db.execute("DELETE FROM document_previews")
        staged_dump.unlink()
    finally:
        await db.close()


async def restore_backup(bundle: Path, destination: Path, postgres_url: str | None = None) -> BackupManifest:
    manifest = verify_backup(bundle)
    if manifest.database == "postgresql" and not postgres_url:
        raise BackupError(f"Set {RESTORE_DATABASE_ENV} to an empty PostgreSQL destination before restoring")
    if manifest.database == "sqlite" and postgres_url:
        raise BackupError(f"Unset {RESTORE_DATABASE_ENV} when restoring SQLite")
    with new_directory(destination):
        uploads = destination / "uploads" / "restored"
        uploads.mkdir(mode=0o700, parents=True)
        for ref in manifest.attachments:
            copy_verified(bundle / "objects" / ref.blob_sha256, destination / "uploads" / ref.restored_key(), ref.blob_sha256)
        dump = bundle / DUMP_NAMES[manifest.database]
        if manifest.database == "sqlite":
            restore_sqlite(dump, destination, manifest)
        else:
            await restore_postgres(database_url(postgres_url), dump, destination, manifest)
        (destination / "RESTORED").write_text("LifeOS restore complete\n", encoding="utf-8")
        return manifest


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    subcommands = parser.add_subparsers(dest="action", required=True)
    create = subcommands.add_parser("create", help="Create a backup from the configured database and storage")
    create.add_argument("destination", type=Path)
    verify = subcommands.add_parser("verify", help="Verify the database and attachment checksums")
    verify.add_argument("bundle", type=Path)
    restore = subcommands.add_parser("restore", help="Restore a bundle into a new destination")
    restore.add_argument("bundle", type=Path)
    restore.add_argument("destination", type=Path)
    args = parser.parse_args(argv)
    try:
        if args.action == "create":
            manifest = asyncio.run(create_backup(get_settings(), args.destination))
            outcome = "Created"
        elif args.action == "verify":
            manifest = verify_backup(args.bundle)
            outcome = "Verified"
        else:
            manifest = asyncio.run(restore_backup(args.bundle, args.destination, os.getenv(RESTORE_DATABASE_ENV)))
            outcome = "Restored"
    except BackupError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    except (OSError, sqlite3.Error, asyncpg.PostgresError, AppError, ValidationError, ValueError) as exc:
        # Configuration and driver exceptions can contain connection details.
        print(f"Backup operation failed ({type(exc).__name__}). Check configuration and storage access.", file=sys.stderr)
        return 1
    print(f"{outcome} {manifest.database} backup with {len(manifest.attachments)} attachment records.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
