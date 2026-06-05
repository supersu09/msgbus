"""加密模块测试"""
from msgbus.crypto import encrypt_field, decrypt_field, is_encrypted, encrypt_config, decrypt_config


def test_encrypt_decrypt_roundtrip():
    original = "my-secret-value"
    encrypted = encrypt_field(original)
    assert encrypted != original
    assert is_encrypted(encrypted)
    decrypted = decrypt_field(encrypted)
    assert decrypted == original


def test_encrypt_empty_string():
    assert encrypt_field("") == ""
    assert decrypt_field("") == ""


def test_encrypt_none_like():
    assert encrypt_field("") == ""
    assert decrypt_field("not-encrypted") == "not-encrypted"


def test_is_encrypted():
    enc = encrypt_field("test")
    assert is_encrypted(enc)
    assert not is_encrypted("plain-text")
    assert not is_encrypted("")


def test_config_encrypt_decrypt():
    config = {
        "webhook": "https://example.com/hook",
        "secret": "my-secret",
        "msg_type": "text",
        "password": "p@ssw0rd",
    }
    encrypted = encrypt_config(config)
    assert is_encrypted(encrypted["secret"])
    assert is_encrypted(encrypted["password"])
    assert is_encrypted(encrypted["webhook"])
    assert not is_encrypted(encrypted["msg_type"])

    decrypted = decrypt_config(encrypted)
    assert decrypted["secret"] == "my-secret"
    assert decrypted["password"] == "p@ssw0rd"
    assert decrypted["webhook"] == "https://example.com/hook"
    assert decrypted["msg_type"] == "text"


def test_key_derivation_consistency():
    encrypted1 = encrypt_field("same-value")
    decrypted1 = decrypt_field(encrypted1)
    encrypted2 = encrypt_field("same-value")
    decrypted2 = decrypt_field(encrypted2)
    assert decrypted1 == decrypted2 == "same-value"
