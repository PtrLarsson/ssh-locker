import pytest

import ssh_locker.vault as vault_mod


@pytest.fixture(autouse=True)
def fast_kdf(request, monkeypatch):
    """Use a cheap scrypt cost so the suite stays fast.

    The cost is recorded in each vault header, so files stay self-consistent.
    Tests marked `real_kdf` run with the production cost.
    """
    if "real_kdf" not in request.keywords:
        monkeypatch.setattr(vault_mod, "KDF_LOG2_N", 14)


@pytest.fixture(autouse=True)
def no_real_ssh_config(tmp_path_factory, monkeypatch):
    """Never read the developer's real ~/.ssh/config during tests."""
    import ssh_locker.sshconfig as sshconfig

    monkeypatch.setattr(
        sshconfig, "DEFAULT_CONFIG", tmp_path_factory.mktemp("sshhome") / "config"
    )
