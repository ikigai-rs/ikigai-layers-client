# Release notes

## 0.1.4

- Require the renamed `ikigai-python` distribution and stop with repair instructions if both
  distributions are installed.
- **Upgrade:** Run `python -m pip uninstall ikigai`, then reinstall this client with
  `python -m pip install --force-reinstall 'git+https://github.com/ikigai-rs/ikigai-layers-client'`.
  Reinstalling restores the shared files removed with the old distribution.

## 0.1.3

- `ikigai-layers cert generate --key-algorithm ecdsa-p256|ecdsa-p384` chooses the client key;
  the default, `ecdsa-p256`, is unchanged, and sets written by earlier releases are read as
  before. A P-384 set needs a door that verifies ECDSA P-384 client certificates: confirm with
  the door's operator before switching, and enroll the new fingerprint beside the old one.
