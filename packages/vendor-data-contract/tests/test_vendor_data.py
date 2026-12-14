# SPDX-FileCopyrightText: 2026 - Canonical Ltd
# SPDX-License-Identifier: Apache-2.0

"""Tests for the Nova vendor-data contract."""

import base64
import gzip
import hashlib
import io
import ssl

import pytest
from sunbeam_vendor_data_contract import vendor_data

CERT = """-----BEGIN CERTIFICATE-----
MIICqjCCAZKgAwIBAgIUAdVcpjzb0WPMjNZdmJVP0/l+nLMwDQYJKoZIhvcNAQEL
BQAwDzENMAsGA1UEAwwEdGVzdDAeFw0yMDAxMDEwMDAwMDBaFw0zMDAxMDEwMDAw
MDBaMA8xDTALBgNVBAMMBHRlc3QwggEiMA0GCSqGSIb3DQEBAQUAA4IBDwAwggEK
AoIBAQDV3t8pyHYmQjUedIKYfOMpe6LCDtl4bvT3G0fXcMkfJaW7e6mDHO660KXS
xzaaHxUi18D6roydX/i0KekNP8Dfs6jfFaVKNN+qIdczfmpQxtFDYZwaxulzClOB
7P2AeBNDDTyE+BopnJrHi3HGLG5kWxymLpax9CFUPJg9c0j0lHF5nCe/lGeV/eA9
6IHBOB87mBsCxb2KBifLhrfxLrBjUH+tZKqRBdTOf+naHpjCtOi/BPCUFDO3S/uc
ESgLNHbtwV3idP+PTMmpM1rivEf5WPp+O0rY+K2GywYk6y+I6M/AxXK7JvS1mSph
r8bo1wtDryrbnMRUJ0kgQdlemDrhAgMBAAEwDQYJKoZIhvcNAQELBQADggEBAJ96
mF7H24BgAWl0aILVrNx9OqDHISuMgub/zZJdCJFJuoEI2bLK4uVNGbQ/g2lB0VtI
9n/0ZEdLUSMoyvhn5kE+u4NVcQg404nOMOqPb8BIfHtCaSKLxsO6RHpVxf5c2vsQ
Z7H0Fj+WFhPs6L24B+i/L6aD3qDvgNqtus1A2HEAdBKpXj3O2l4VMifbrmmh0K8i
UV5muXmNW7SsaTsm99IvhnjXJRxSdugs7RO1ZufjbQ2/5Ti1Ggu/8w579tkzfFs6
HPlaNKYzcf4bwAvU+KUF2mTNLX+H+CmswJo3NY/zHFYzwNnlCYV3fee6f95VNAPs
JfLpDWv2AZvRoZ+aSYE=
-----END CERTIFICATE-----
"""

FINGERPRINT = hashlib.sha256(ssl.PEM_cert_to_DER_cert(CERT)).hexdigest()


def _config(**overrides):
    config = {
        "version": 1,
        "revision": "provider-7",
        "dynamic": {
            "targets": {"cloud-init": "https://provisioning.example.net/vendordata"},
            "credential_secret_id": "secret:provider-example",
        },
        "static": None,
    }
    config.update(overrides)
    return config


def test_contract_version():
    """The wire contract version is exposed and stable."""
    assert vendor_data.CONTRACT_VERSION == 1
    assert vendor_data.PROVIDER_VERSION == 1


def test_static_codec_roundtrip():
    """Static data survives an encode/decode round trip."""
    value = {"a": 1, "nested": {"z": [True, None]}}
    encoded = vendor_data.serialize_static(value)
    assert vendor_data.deserialize_static(encoded) == value


def test_static_codec_deterministic():
    """Static encoding is deterministic (sorted keys, fixed mtime)."""
    assert vendor_data.serialize_static(
        {"b": 2, "a": 1}
    ) == vendor_data.serialize_static({"a": 1, "b": 2})


def test_static_rejects_trailing_data():
    """Trailing data after the gzip member is rejected."""
    buffer = io.BytesIO()
    with gzip.GzipFile(fileobj=buffer, mode="wb", mtime=0) as stream:
        stream.write(b'{"a": 1}')
    encoded = base64.b64encode(buffer.getvalue() + b"junk").decode()
    with pytest.raises(vendor_data.VendorDataValidationError):
        vendor_data.deserialize_static(encoded)


def test_static_rejects_oversized_decompressed():
    """Decompressed static data over the limit is rejected."""
    value = {"a": "x" * (vendor_data.MAX_STATIC_BYTES + 1)}
    with pytest.raises(vendor_data.VendorDataLimitError):
        vendor_data.serialize_static(value)


def test_static_rejects_non_object():
    """Static data must decode to a JSON object."""
    buffer = io.BytesIO()
    with gzip.GzipFile(fileobj=buffer, mode="wb", mtime=0) as stream:
        stream.write(b"[1, 2, 3]")
    encoded = base64.b64encode(buffer.getvalue()).decode()
    with pytest.raises(vendor_data.VendorDataValidationError):
        vendor_data.deserialize_static(encoded)


def test_validate_defaults_applied():
    """Defaults are applied and unknown fields are ignored."""
    config = _config(unknown="value")
    config["dynamic"]["unknown"] = "value"
    normalised = vendor_data.validate_vendor_data(config)
    assert "unknown" not in normalised
    assert "unknown" not in normalised["dynamic"]
    assert normalised["dynamic"]["connect_timeout"] == 5
    assert normalised["dynamic"]["read_timeout"] == 5
    assert normalised["dynamic"]["failure_fatal"] is False


def test_validate_rejects_unsupported_version():
    """Unsupported contract versions are rejected."""
    with pytest.raises(vendor_data.VendorDataValidationError):
        vendor_data.validate_vendor_data(_config(version=2))


def test_validate_rejects_non_https_target():
    """Targets must be HTTPS URLs."""
    config = _config()
    config["dynamic"]["targets"] = {"a": "http://example.net/v"}
    with pytest.raises(vendor_data.VendorDataValidationError):
        vendor_data.validate_vendor_data(config)


def test_validate_rejects_malformed_target_url():
    """A malformed URL is a validation error, not an exception."""
    config = _config()
    config["dynamic"]["targets"] = {"a": "https://[::1"}
    with pytest.raises(vendor_data.VendorDataValidationError):
        vendor_data.validate_vendor_data(config)


def test_validate_rejects_embedded_credentials():
    """Targets must not embed credentials."""
    config = _config()
    config["dynamic"]["targets"] = {"a": "https://user:pass@example.net/v"}
    with pytest.raises(vendor_data.VendorDataValidationError):
        vendor_data.validate_vendor_data(config)


def test_validate_rejects_reserved_target_name():
    """The target name 'static' is reserved."""
    config = _config()
    config["dynamic"]["targets"] = {"static": "https://example.net/v"}
    with pytest.raises(vendor_data.VendorDataValidationError):
        vendor_data.validate_vendor_data(config)


def test_validate_rejects_bad_secret_reference():
    """The credential must be a 'secret:<id>' reference."""
    config = _config()
    config["dynamic"]["credential_secret_id"] = "provider-example"
    with pytest.raises(vendor_data.VendorDataValidationError):
        vendor_data.validate_vendor_data(config)


def test_validate_timeout_bounds():
    """Timeout minimums are enforced."""
    config = _config()
    config["dynamic"]["connect_timeout"] = 2
    with pytest.raises(vendor_data.VendorDataValidationError):
        vendor_data.validate_vendor_data(config)
    config = _config()
    config["dynamic"]["read_timeout"] = 0
    with pytest.raises(vendor_data.VendorDataValidationError):
        vendor_data.validate_vendor_data(config)


def test_validate_ca_fingerprints():
    """CA fingerprints must be unique SHA-256 hex strings."""
    config = _config()
    config["dynamic"]["ca_fingerprints"] = ["abc"]
    with pytest.raises(vendor_data.VendorDataValidationError):
        vendor_data.validate_vendor_data(config)
    config = _config()
    config["dynamic"]["ca_fingerprints"] = ["a" * 64, "a" * 64]
    with pytest.raises(vendor_data.VendorDataValidationError):
        vendor_data.validate_vendor_data(config)
    config = _config()
    config["dynamic"]["ca_fingerprints"] = ["a" * 64]
    assert vendor_data.validate_vendor_data(config)["dynamic"]["ca_fingerprints"] == [
        "a" * 64
    ]


def test_validate_static_section():
    """The static section requires gzip+base64 and valid payload."""
    config = _config(
        static={
            "encoding": "base64",
            "data": vendor_data.serialize_static({"a": 1}),
        }
    )
    with pytest.raises(vendor_data.VendorDataValidationError):
        vendor_data.validate_vendor_data(config)
    config = _config(static={"encoding": "gzip+base64", "data": "bad!"})
    with pytest.raises(vendor_data.VendorDataValidationError):
        vendor_data.validate_vendor_data(config)


def test_serialized_size_limit():
    """The complete encoded value is limited on publish and receipt."""
    config = _config(revision="x" * vendor_data.MAX_ENCODED_BYTES)
    with pytest.raises(vendor_data.VendorDataLimitError):
        vendor_data.serialize_vendor_data(config)
    with pytest.raises(vendor_data.VendorDataLimitError):
        vendor_data.deserialize_vendor_data(" " * (vendor_data.MAX_ENCODED_BYTES + 1))


def test_roundtrip_serialisation():
    """A full configuration survives serialisation."""
    payload = vendor_data.serialize_vendor_data(_config())
    assert vendor_data.deserialize_vendor_data(payload)["revision"] == "provider-7"


def test_bundle_has_fingerprints():
    """Bundle fingerprint matching is exact."""
    assert vendor_data.bundle_has_fingerprints(CERT, [FINGERPRINT])
    assert not vendor_data.bundle_has_fingerprints(CERT, ["0" * 64])
    assert vendor_data.bundle_has_fingerprints("", [])


def test_credential_from_dict():
    """Credential parsing requires both keys."""
    credential = vendor_data.credential_from_dict(
        {
            "application-credential-id": "id-1",
            "application-credential-secret": "secret-1",
        }
    )
    assert credential.credential_id == "id-1"
    assert credential.credential_secret == "secret-1"
    with pytest.raises(vendor_data.VendorDataValidationError):
        vendor_data.credential_from_dict({"application-credential-id": "id-1"})
