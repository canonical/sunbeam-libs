# Sunbeam vendor data contract

Wire contract shared by the Sunbeam snap and charms for Nova dynamic and
static vendor data (OS133).

The `vendor-data` relation between a provider charm and `nova-k8s`, and the
`nova-service` relation between `nova-k8s` and the hypervisor charm, carry
the same JSON configuration document:

```json
{
  "version": 1,
  "revision": "provider-7",
  "dynamic": {
    "targets": {"cloud-init": "https://provisioning.example.net/vendordata"},
    "credential_secret_id": "secret:provider-example"
  },
  "static": {"encoding": "gzip+base64", "data": "H4sI..."}
}
```

This package validates and (de)serializes that document on both hops,
independently of any `ops` or snap dependency. The
`sunbeam_vendor_data_contract.relation` module adds the `ops`-based
provider/consumer glue and Juju secret reading for charms; install it
with the `charm` extra (`sunbeam-vendor-data-contract[charm]`).

The pure contract covers:

- schema v1 validation with defaults applied and unknown fields ignored
- HTTPS target rules: hostname required, no embedded credentials, `static`
  target name reserved, lexicographic rendering by the consumers
- SHA-256 CA fingerprint validation and bundle matching
- deterministic `gzip+base64` static codec (fixed mtime, bounded
  decompression, trailing data rejected)
- limits: 64 KiB for the complete encoded configuration, 128 KiB for the
  decompressed static document
- application credential parsing from secret content

The wire contract version (`CONTRACT_VERSION`) is versioned independently
of the package version, which follows the `YEAR.CYCLE.PATCH` Sunbeam
release line.
