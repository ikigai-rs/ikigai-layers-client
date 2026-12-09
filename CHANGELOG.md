# Release notes

## 0.1.3

- `ikigai-layers cert generate --key-algorithm ecdsa-p256|ecdsa-p384` chooses the client key;
  the default, `ecdsa-p256`, is unchanged, and sets written by earlier releases are read as
  before. A P-384 set needs a door that verifies ECDSA P-384 client certificates: confirm with
  the door's operator before switching, and enroll the new fingerprint beside the old one.
