from app.security import totp


def test_totp_window_encryption_and_replay_protection(monkeypatch):
    secret = "JBSWY3DPEHPK3PXP"
    monkeypatch.setattr(totp.time, "time", lambda: 1_800_000_000)
    counter = 1_800_000_000 // 30
    code = totp.code_for(secret, counter)

    assert len(code) == 6
    assert totp.verify_code(secret, code) == counter
    assert totp.verify_code(secret, code, last_counter=counter) is None
    assert totp.verify_code(secret, "00000A") is None

    encrypted = totp.encrypt_secret(secret)
    assert secret not in encrypted
    assert totp.decrypt_secret(encrypted) == secret


def test_totp_accepts_only_the_adjacent_clock_window(monkeypatch):
    secret = "JBSWY3DPEHPK3PXP"
    monkeypatch.setattr(totp.time, "time", lambda: 1_800_000_000)
    counter = 1_800_000_000 // 30
    assert totp.verify_code(secret, totp.code_for(secret, counter - 1)) == counter - 1
    assert totp.verify_code(secret, totp.code_for(secret, counter - 2)) is None
