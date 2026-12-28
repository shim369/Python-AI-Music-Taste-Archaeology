from __future__ import annotations

import pytest
from sqlalchemy import Engine, func, select

from music_taste.database import build_session_factory, session_scope
from music_taste.database.models import Tag


def count_tags(engine: Engine) -> int:
    with build_session_factory(engine)() as s:
        return s.scalar(select(func.count()).select_from(Tag)) or 0


def test_session_scope_commits_on_success(engine: Engine) -> None:
    with session_scope(build_session_factory(engine)) as s:
        s.add(Tag(name="メロディー"))

    assert count_tags(engine) == 1


def test_session_scope_rolls_back_on_error(engine: Engine) -> None:
    with pytest.raises(RuntimeError), session_scope(build_session_factory(engine)) as s:
        s.add(Tag(name="メロディー"))
        s.flush()
        raise RuntimeError("boom")

    assert count_tags(engine) == 0
