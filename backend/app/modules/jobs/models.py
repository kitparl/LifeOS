from datetime import date, datetime

from sqlalchemy import Date, DateTime, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, new_id
from app.core.timezone import utc_now

# Starting suggestions. Users and bots can use any other name.
SUGGESTED_SOURCES: tuple[str, ...] = ("LinkedIn", "Naukri", "Job portal", "Company site", "Referral", "Other")
SUGGESTED_SEARCHED_BY: tuple[str, ...] = ("manual", "dot", "muse", "duet")

REQUIREMENT_PREVIEW = 300


class JobApplication(Base):
    # Startup drops "job_applications", the table of a removed module (see _TABLES_TO_DROP).
    __tablename__ = "tracked_jobs"
    __table_args__ = (
        Index("ix_tracked_jobs_user_posted", "user_id", "posted_date"),
        Index("ix_tracked_jobs_user_status", "user_id", "status"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id"), nullable=False)
    company: Mapped[str] = mapped_column(String(200), nullable=False)
    role: Mapped[str] = mapped_column(String(200), nullable=False)
    requirement: Mapped[str | None] = mapped_column(Text, nullable=True)
    job_url: Mapped[str | None] = mapped_column(String(2048), nullable=True)
    source: Mapped[str] = mapped_column(String(64), nullable=False, default="Other")
    searched_by: Mapped[str] = mapped_column(String(64), nullable=False, default="manual")
    posted_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="saved")
    match_score: Mapped[int | None] = mapped_column(Integer, nullable=True)  # 0 to 100
    bot_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    resume_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    resume_url: Mapped[str | None] = mapped_column(String(2048), nullable=True)
    cover_letter_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    cover_letter_url: Mapped[str | None] = mapped_column(String(2048), nullable=True)
    # The PDFs a bot sent. A file the user removed later is ignored when the job is read.
    resume_file_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    cover_letter_file_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now)

    @property
    def requirement_preview(self) -> str | None:
        """The start of the requirement, enough for a table row."""
        text = self.requirement
        return f"{text[:REQUIREMENT_PREVIEW]}…" if text and len(text) > REQUIREMENT_PREVIEW else text


class JobUploadLink(Base):
    """Permission to send one PDF for one document of one job."""

    __tablename__ = "job_upload_links"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id"), index=True, nullable=False)
    job_id: Mapped[str] = mapped_column(String(36), ForeignKey("tracked_jobs.id"), index=True, nullable=False)
    document: Mapped[str] = mapped_column(String(16), nullable=False)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    file_id: Mapped[str | None] = mapped_column(String(36), nullable=True)  # set once used
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
