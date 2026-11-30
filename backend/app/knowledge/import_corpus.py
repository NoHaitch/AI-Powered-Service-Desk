"""Import reviewed Markdown files using the migration role."""

import argparse
import hashlib
import re
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from sqlalchemy import create_engine, select, text
from sqlalchemy.orm import Session

from app.core.config import load_migration_settings
from app.knowledge.models import Article, Category, Revision

CORPUS = Path(__file__).with_name("corpus")
SLUG = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
FIELDS = {"title": 160, "summary": 500, "category": 80, "updated": 10, "service": 100}


@dataclass(frozen=True)
class Source:
    slug: str
    fields: dict[str, str]
    updated: date
    body: str
    digest: str


def read_source(path: Path) -> Source:
    raw = path.read_bytes()
    if len(raw) > 128 * 1024 or not SLUG.fullmatch(path.stem) or len(path.stem) > 100:
        raise ValueError(f"Invalid article source: {path.name}")
    source = raw.decode("utf-8").replace("\r\n", "\n")
    if "\x00" in source:
        raise ValueError(f"Invalid article text: {path.name}")
    header = re.match(r"^---\n(.+?)\n---\n", source, re.DOTALL)
    if header is None:
        raise ValueError(f"Missing article metadata: {path.name}")
    fields: dict[str, str] = {}
    for line in header[1].splitlines():
        key, separator, value = line.partition(":")
        value = value.strip()
        if key in fields or not separator or key not in FIELDS or not 0 < len(value) <= FIELDS[key]:
            raise ValueError(f"Invalid article metadata: {path.name}")
        fields[key] = value
    body = source[header.end() :].strip()
    if not FIELDS.keys() - {"service"} <= fields.keys() or not body:
        raise ValueError(f"Incomplete article: {path.name}")
    if "service" in fields and not SLUG.fullmatch(fields["service"]):
        raise ValueError(f"Invalid service slug: {path.name}")
    updated = date.fromisoformat(fields["updated"])
    if updated.isoformat() != fields["updated"]:
        raise ValueError(f"Invalid article date: {path.name}")
    return Source(path.stem, fields, updated, body, hashlib.sha256(raw).hexdigest())


def import_corpus(session: Session, path: Path = CORPUS) -> int:
    sources = [read_source(file) for file in sorted(path.glob("*.md"))]
    if not sources:
        raise ValueError("No Markdown sources found.")
    session.execute(text("SELECT pg_advisory_xact_lock(8230714)"))
    changed = 0
    for source in sources:
        article = session.scalar(select(Article).where(Article.slug == source.slug))
        if article is None:
            article = Article(slug=source.slug)
            session.add(article)
            session.flush()
        previous = session.scalar(
            select(Revision)
            .where(Revision.article_id == article.id)
            .order_by(Revision.number.desc())
            .limit(1)
        )
        if previous and previous.source_sha256 == source.digest:
            continue
        category = source.fields["category"]
        if session.get(Category, category) is None:
            session.add(Category(name=category))
            session.flush()
        session.add(
            Revision(
                article_id=article.id,
                number=previous.number + 1 if previous else 1,
                category=category,
                title=source.fields["title"],
                summary=source.fields["summary"],
                updated=source.updated,
                service=source.fields.get("service"),
                body=source.body,
                source_sha256=source.digest,
            )
        )
        changed += 1
    return changed


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=CORPUS)
    args = parser.parse_args()
    config = load_migration_settings()
    if config.db_user != "desk_migrator":
        parser.error("Use the migration role for a corpus import.")
    engine = create_engine(config.database_url(config.db_user), hide_parameters=True)
    try:
        with Session(engine) as session, session.begin():
            changed = import_corpus(session, args.source)
    finally:
        engine.dispose()
    print(f"Imported {changed} article revision(s).")


if __name__ == "__main__":
    main()
