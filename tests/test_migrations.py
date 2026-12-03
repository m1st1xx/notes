from pathlib import Path

from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import create_engine, insert, select, text

import notes
from notes.models import Base, User


HEAD = ScriptDirectory(str(Path(notes.__file__).parent / "migrations")).get_current_head()


def version(url):
    engine = create_engine(url)
    with engine.connect() as c:
        v = c.execute(text("SELECT version_num FROM alembic_version")).scalar_one()
    engine.dispose()
    return v


def test_fresh_db_migrated_to_head_and_matches_models(make_app, tmp_path):
    app = make_app()
    url = app.config["DATABASE_URL"]
    assert version(url) == HEAD
    engine = create_engine(url)
    with engine.connect() as c:
        assert compare_metadata(MigrationContext.configure(c), Base.metadata) == []
    engine.dispose()


def test_create_all_db_is_stamped_and_data_kept(make_app, tmp_path):
    url = f"sqlite:///{tmp_path}/t.db"
    engine = create_engine(url)
    Base.metadata.create_all(engine)
    with engine.begin() as c:
        c.execute(insert(User).values(username="old", password_hash="h"))
    engine.dispose()

    make_app()
    assert version(url) == HEAD
    make_app()  # second start is a no-op
    engine = create_engine(url)
    with engine.connect() as c:
        assert c.scalars(select(User.username)).all() == ["old"]
    engine.dispose()
