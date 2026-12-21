import pytest
from textual.widgets import DataTable, Input

from ssh_locker.app import SshLockerApp
from ssh_locker.connect import build_launch
from ssh_locker.models import Connection
from ssh_locker.vault import Vault

SIZE = (100, 40)

CONFIG = """\
Host web
  HostName web.example.com
  Port 2222
  User deploy
Host db
  HostName db.example.com
"""


@pytest.fixture
def vault(tmp_path, monkeypatch):
    monkeypatch.setenv("SSH_LOCKER_HOME", str(tmp_path / "home"))
    return Vault.create("pw")


@pytest.fixture
def config(tmp_path):
    path = tmp_path / "ssh_config"
    path.write_text(CONFIG)
    return path


def persisted(vault):
    return Vault.open_with_key(vault.key).connections


def cells(app, row):
    return [c.plain for c in app.query_one(DataTable).get_row_at(row)]


async def test_config_aliases_listed_without_vault_write(vault, config):
    app = SshLockerApp(vault, ssh_config_path=config)
    async with app.run_test(size=SIZE):
        assert app.query_one(DataTable).row_count == 2
    assert persisted(vault) == []


async def test_alias_column_for_saved_connection(vault, config):
    vault.connections.append(Connection("prod", "web.example.com", 2222, "deploy"))
    app = SshLockerApp(vault, ssh_config_path=config)
    async with app.run_test(size=SIZE):
        assert app.query_one(DataTable).row_count == 3
        assert cells(app, 0)[1] == "web"


async def test_saved_name_suppresses_config_row(vault, config):
    vault.connections.append(Connection("web", "web.example.com", 2222, "deploy"))
    app = SshLockerApp(vault, ssh_config_path=config)
    async with app.run_test(size=SIZE):
        assert app.query_one(DataTable).row_count == 2


async def test_missing_config_shows_only_vault(vault, tmp_path):
    vault.connections.append(Connection("a", "a.example"))
    app = SshLockerApp(vault, ssh_config_path=tmp_path / "nope")
    async with app.run_test(size=SIZE):
        assert app.query_one(DataTable).row_count == 1


async def test_refresh_picks_up_edits(vault, config):
    app = SshLockerApp(vault, ssh_config_path=config)
    async with app.run_test(size=SIZE) as pilot:
        table = app.query_one(DataTable)
        config.write_text(CONFIG + "Host new\n  HostName n.example\n")
        await pilot.press("r")
        assert table.row_count == 3
        config.write_text("Host web\n  HostName web.example.com\n")
        await pilot.press("r")
        assert [cells(app, i)[0].strip() for i in range(table.row_count)] == ["web"]


async def test_markup_alias_renders_literally(vault, tmp_path):
    path = tmp_path / "cfg"
    path.write_text("Host [/x]\n  HostName h.example\n")
    app = SshLockerApp(vault, ssh_config_path=path)
    async with app.run_test(size=SIZE):
        assert "[/x]" in cells(app, 0)[0]


async def test_enter_on_config_row_connects_by_alias(vault, config):
    app = SshLockerApp(vault, ssh_config_path=config)
    async with app.run_test(size=SIZE) as pilot:
        await pilot.press("enter")
    conn = app.return_value
    assert conn.name == "web" and conn.imported
    assert build_launch(conn)[0][-2:] == ["--", "web"]


# -- edit promotes, delete refuses -----------------------------------------------


async def test_edit_config_row_adds_password_and_saves(vault, config):
    app = SshLockerApp(vault, ssh_config_path=config)
    async with app.run_test(size=SIZE) as pilot:
        await pilot.press("e")
        app.screen.query_one("#password", Input).value = "s3cret"
        await pilot.click("#save")
        await pilot.pause()
        assert len(app.screen_stack) == 1
        assert app.query_one(DataTable).row_count == 2
    assert persisted(vault) == [
        Connection("web", "web.example.com", 2222, "deploy", "s3cret", imported=True)
    ]


async def test_edit_config_row_cancel_leaves_vault_empty(vault, config):
    app = SshLockerApp(vault, ssh_config_path=config)
    async with app.run_test(size=SIZE) as pilot:
        await pilot.press("e")
        await pilot.click("#cancel")
        await pilot.pause()
        assert app.query_one(DataTable).row_count == 2
    assert persisted(vault) == []


async def test_delete_config_row_refused(vault, config):
    app = SshLockerApp(vault, ssh_config_path=config)
    async with app.run_test(size=SIZE) as pilot:
        await pilot.press("d")
        await pilot.pause()
        assert len(app.screen_stack) == 1
        assert app.query_one(DataTable).row_count == 2
        assert any("~/.ssh/config" in n.message for n in app._notifications)
    assert persisted(vault) == []


async def test_delete_saved_row_still_works(vault, config):
    vault.connections.append(Connection("mine", "m.example"))
    vault.save()
    app = SshLockerApp(vault, ssh_config_path=config)
    async with app.run_test(size=SIZE) as pilot:
        await pilot.press("d")
        await pilot.pause()
        assert len(app.screen_stack) == 2
        await pilot.press("y")
        await pilot.pause()
        assert app.query_one(DataTable).row_count == 2
    assert persisted(vault) == []
