import os
import pytest
from app.adapters.connector_sql import sqlite_path


def test_extra_source_keeps_primary_scope_and_rejects_escape(tmp_path, monkeypatch):
    primary=tmp_path/'uploads'; published=tmp_path/'published'; outside=tmp_path/'outside'
    for directory in (primary,published,outside):directory.mkdir()
    for directory in (primary,published,outside):(directory/'source.sqlite').touch()
    monkeypatch.setenv('TRAIN_DATA_ROOT',str(primary))
    monkeypatch.delenv('DRILLING_SQLITE_ROOT',raising=False)
    monkeypatch.setenv('DRILLING_SQLITE_EXTRA_ROOTS',str(published))
    for directory in (primary,published):
        assert sqlite_path('sqlite://'+str(directory/'source.sqlite'))==directory/'source.sqlite'
    (published/'escaped.sqlite').symlink_to(outside/'source.sqlite')
    for path in (outside/'source.sqlite',published/'escaped.sqlite',published/'../outside/source.sqlite',published/'source.txt'):
        with pytest.raises(ValueError,match='授权目录'):sqlite_path('sqlite://'+str(path))


def test_empty_extra_scope_does_not_authorize_working_directory(tmp_path, monkeypatch):
    monkeypatch.delenv('DRILLING_SQLITE_ROOT',raising=False)
    monkeypatch.delenv('TRAIN_DATA_ROOT',raising=False)
    monkeypatch.setenv('DRILLING_SQLITE_EXTRA_ROOTS',os.pathsep)
    with pytest.raises(ValueError,match='配置'):sqlite_path('sqlite://'+str(tmp_path/'source.sqlite'))
