"""``cert generate``: the Rust cli's layout and PEM form, no server key, the fingerprint."""

from __future__ import annotations

import hashlib
import os
import shutil
import stat
import subprocess
from pathlib import Path

import pytest
from cryptography import x509
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
from ikigai import quic

from ikigai_layers_client import certs
from ikigai_layers_client.cli import main


def mode(path: Path) -> int:
    return stat.S_IMODE(path.stat().st_mode)


def test_the_pair_is_p256_san_ikigai_in_pem_mode_0600(tmp_path):
    d = tmp_path / "actor"
    fp = certs.generate(d)
    assert sorted(p.name for p in d.iterdir()) == ["client.crt", "client.key"]
    assert mode(d) == 0o700
    assert mode(d / "client.crt") == 0o600 and mode(d / "client.key") == 0o600
    crt, key = (d / "client.crt").read_text(), (d / "client.key").read_text()
    assert crt.startswith("-----BEGIN CERTIFICATE-----\n")
    assert key.startswith("-----BEGIN PRIVATE KEY-----\n")  # PKCS#8, as rcgen writes
    cert = x509.load_pem_x509_certificate(crt.encode())
    assert isinstance(cert.public_key(), ec.EllipticCurvePublicKey)
    assert cert.public_key().curve.name == "secp256r1"
    san = cert.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
    assert san.get_values_for_type(x509.DNSName) == ["ikigai"]
    assert cert.issuer == cert.subject  # self-signed
    assert cert.not_valid_before_utc.year == 1975 and cert.not_valid_after_utc.year == 4096
    private = serialization.load_pem_private_key(key.encode(), None)
    assert private.public_key().public_numbers() == cert.public_key().public_numbers()
    assert fp == quic.fingerprint(cert.public_bytes(serialization.Encoding.DER))


def test_no_server_key_is_ever_written(tmp_path):
    d = tmp_path / "actor"
    certs.generate(d)
    certs.generate(d, force=True)
    assert not (d / "server.key").exists() and not (d / "server.crt").exists()


def test_the_fingerprint_is_what_openssl_and_sha256sum_print(tmp_path):
    openssl = shutil.which("openssl")
    summer = shutil.which("sha256sum") or shutil.which("shasum")
    if openssl is None or summer is None:
        pytest.skip("needs openssl and sha256sum (or shasum)")
    d = tmp_path / "actor"
    fp = certs.generate(d)
    summing = [summer] if summer.endswith("sha256sum") else [summer, "-a", "256"]
    der = subprocess.run(
        [openssl, "x509", "-in", str(d / "client.crt"), "-outform", "DER"],
        capture_output=True,
        check=True,
    ).stdout
    printed = subprocess.run(summing, input=der, capture_output=True, check=True).stdout
    assert printed.decode().split()[0] == fp


def test_an_existing_pair_is_refused_whole_and_force_replaces_it(tmp_path):
    d = tmp_path / "actor"
    first = certs.generate(d)
    before = (d / "client.key").read_text()
    with pytest.raises(certs.CertExists, match="nothing was written"):
        certs.generate(d)
    assert (d / "client.key").read_text() == before
    second = certs.generate(d, force=True)
    assert second != first and (d / "client.key").read_text() != before
    assert mode(d / "client.key") == 0o600
    assert [p.name for p in d.iterdir() if p.name.startswith(".")] == []


def test_a_lone_existing_key_refuses_too(tmp_path):
    d = tmp_path / "actor"
    d.mkdir()
    (d / "client.key").write_text("old")
    with pytest.raises(certs.CertExists):
        certs.generate(d)
    assert not (d / "client.crt").exists()


def test_a_link_at_the_path_is_replaced_never_written_through(tmp_path):
    d = tmp_path / "actor"
    d.mkdir()
    victim = tmp_path / "victim"
    victim.write_text("keep me")
    os.symlink(victim, d / "client.key")
    with pytest.raises(certs.CertExists):
        certs.generate(d)
    certs.generate(d, force=True)
    assert victim.read_text() == "keep me" and not (d / "client.key").is_symlink()


def test_an_existing_directory_keeps_its_mode(tmp_path):
    d = tmp_path / "shared"
    d.mkdir(mode=0o755)
    os.chmod(d, 0o755)
    certs.generate(d)
    assert mode(d) == 0o755


def test_the_command_prints_the_fingerprint_and_the_next_steps(tmp_path, capsys):
    assert main(["cert", "generate", "--dir", str(tmp_path / "a")]) == 0
    out = capsys.readouterr().out
    fp = quic.fingerprint_of_pem((tmp_path / "a" / "client.crt").read_text())
    assert f"fingerprint: {fp}" in out
    assert "server.crt" in out and "never client.key" in out
    assert main(["cert", "generate", "--dir", str(tmp_path / "a")]) == 2


def test_name_writes_under_the_default_root(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    assert main(["cert", "generate", "--name", "someone"]) == 0
    assert (tmp_path / ".ikigai/layers-client/someone/client.crt").exists()


def pair(d: Path):
    cert = x509.load_pem_x509_certificate((d / "client.crt").read_bytes())
    key = serialization.load_pem_private_key((d / "client.key").read_bytes(), None)
    return cert, key


def test_the_flagless_command_and_ecdsa_p256_write_the_same_kind_of_pair(tmp_path, capsys):
    assert main(["cert", "generate", "--dir", str(tmp_path / "plain")]) == 0
    argv = ["cert", "generate", "--dir", str(tmp_path / "named"), "--key-algorithm", "ecdsa-p256"]
    assert main(argv) == 0
    capsys.readouterr()
    for d in (tmp_path / "plain", tmp_path / "named"):
        cert, key = pair(d)
        assert cert.public_key().curve.name == "secp256r1"
        assert key.curve.name == "secp256r1"
        assert cert.signature_hash_algorithm.name == "sha256"
        assert (d / "client.key").read_text().startswith("-----BEGIN PRIVATE KEY-----\n")
        assert mode(d) == 0o700 and mode(d / "client.key") == mode(d / "client.crt") == 0o600


def test_ecdsa_p384_is_the_same_layout_signed_over_sha384(tmp_path, capsys):
    d = tmp_path / "actor"
    assert main(["cert", "generate", "--dir", str(d), "--key-algorithm", "ecdsa-p384"]) == 0
    out = capsys.readouterr().out
    assert sorted(p.name for p in d.iterdir()) == ["client.crt", "client.key"]
    assert mode(d) == 0o700
    assert mode(d / "client.crt") == 0o600 and mode(d / "client.key") == 0o600
    crt, key_pem = (d / "client.crt").read_text(), (d / "client.key").read_text()
    assert crt.startswith("-----BEGIN CERTIFICATE-----\n")
    assert key_pem.startswith("-----BEGIN PRIVATE KEY-----\n")  # PKCS#8
    cert, key = pair(d)
    assert isinstance(key, ec.EllipticCurvePrivateKey) and key.curve.name == "secp384r1"
    assert cert.public_key().curve.name == "secp384r1"
    assert cert.signature_hash_algorithm.name == "sha384"
    cert.public_key().verify(
        cert.signature, cert.tbs_certificate_bytes, ec.ECDSA(cert.signature_hash_algorithm)
    )
    assert key.public_key().public_numbers() == cert.public_key().public_numbers()
    san = cert.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
    assert san.get_values_for_type(x509.DNSName) == ["ikigai"]
    assert cert.issuer == cert.subject
    assert cert.not_valid_before_utc.year == 1975 and cert.not_valid_after_utc.year == 4096
    der = cert.public_bytes(serialization.Encoding.DER)
    assert f"fingerprint: {hashlib.sha256(der).hexdigest()}\n" in out


def test_the_library_takes_the_algorithm_as_a_keyword(tmp_path):
    cert_pem, key_pem, fp = certs.identity(key_algorithm="ecdsa-p384")
    cert = x509.load_pem_x509_certificate(cert_pem.encode())
    assert cert.public_key().curve.name == "secp384r1"
    assert fp == quic.fingerprint_of_pem(cert_pem)
    cert_pem, _, _ = certs.identity()
    assert x509.load_pem_x509_certificate(cert_pem.encode()).public_key().curve.key_size == 256
    fp = certs.generate(tmp_path / "a", key_algorithm="ecdsa-p384")
    assert fp == quic.fingerprint_of_pem((tmp_path / "a" / "client.crt").read_text())


@pytest.mark.parametrize("value", ["ecdsa-p521", "rsa", ""])
@pytest.mark.parametrize("where", ["new", "existing"])
def test_an_unknown_algorithm_is_refused_with_2_and_nothing_written(tmp_path, capsys, value, where):
    d = tmp_path / "actor"
    if where == "existing":
        certs.generate(d)
    before = {p.name: p.read_bytes() for p in d.iterdir()} if d.exists() else None
    argv = ["cert", "generate", "--dir", str(d), "--key-algorithm", value]
    for force in ([], ["--force"]):
        assert main(argv + force) == 2
        out, err = capsys.readouterr()
        assert out == ""
        assert err.startswith("ikigai-layers: unknown key algorithm ")
        assert "ecdsa-p256" in err and "ecdsa-p384" in err and "nothing was written" in err
        after = {p.name: p.read_bytes() for p in d.iterdir()} if d.exists() else None
        assert after == before
    with pytest.raises(certs.UnknownKeyAlgorithm):
        certs.identity(key_algorithm=value)


def test_force_replaces_a_p256_pair_whole_with_a_p384_one(tmp_path, capsys):
    d = tmp_path / "actor"
    old = certs.generate(d)
    argv = ["cert", "generate", "--dir", str(d), "--key-algorithm", "ecdsa-p384"]
    assert main(argv) == 2  # refused without --force, the pair kept
    assert pair(d)[0].public_key().curve.name == "secp256r1"
    assert main([*argv, "--force"]) == 0
    capsys.readouterr()
    cert, key = pair(d)
    assert cert.public_key().curve.name == key.curve.name == "secp384r1"
    assert key.public_key().public_numbers() == cert.public_key().public_numbers()
    assert quic.fingerprint_of_pem((d / "client.crt").read_text()) != old
    assert sorted(p.name for p in d.iterdir()) == ["client.crt", "client.key"]
    assert mode(d / "client.crt") == mode(d / "client.key") == 0o600


@pytest.mark.parametrize("flag", [[], ["--key-algorithm", "ecdsa-p384"]])
def test_a_set_loads_as_the_transport_reads_it(tmp_path, capsys, flag):
    """Upgrade: a set written with the flag absent is read as before (and a P-384 one too)."""
    d = tmp_path / "actor"
    assert main(["cert", "generate", "--dir", str(d), *flag]) == 0
    capsys.readouterr()
    other = tmp_path / "door"
    certs.generate(other)  # any certificate stands in for the door's, to pin
    shutil.copy(other / "client.crt", d / "server.crt")
    quic.CertSet.from_dir(d).load()  # raises CertSetError naming a bad file
