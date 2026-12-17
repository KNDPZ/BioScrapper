import pytest
from app import config,db

@pytest.fixture(autouse=True)
def fresh_storage(tmp_path,monkeypatch):
    monkeypatch.setattr(config,'DATA_DIR',tmp_path)
    monkeypatch.setenv('BIOSCRAPPER_ADMIN_PASSWORD','test-admin-password-1234')
    db.init_db()
    yield tmp_path
