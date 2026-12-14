# SPDX-FileCopyrightText: 2026 - Canonical Ltd
# SPDX-License-Identifier: Apache-2.0

"""Vendor data contract shared by the Sunbeam snap and charms."""

from sunbeam_vendor_data_contract.vendor_data import (
    CONTRACT_VERSION,
    MAX_ENCODED_BYTES,
    MAX_STATIC_BYTES,
    PROVIDER_VERSION,
    STATIC_ENCODING,
    VendorDataCredential,
    VendorDataError,
    VendorDataLimitError,
    VendorDataValidationError,
    bundle_has_fingerprints,
    certificate_fingerprints,
    credential_from_dict,
    deserialize_static,
    deserialize_vendor_data,
    serialize_static,
    serialize_vendor_data,
    validate_vendor_data,
)

__all__ = [
    "CONTRACT_VERSION",
    "MAX_ENCODED_BYTES",
    "MAX_STATIC_BYTES",
    "PROVIDER_VERSION",
    "STATIC_ENCODING",
    "VendorDataCredential",
    "VendorDataError",
    "VendorDataLimitError",
    "VendorDataValidationError",
    "bundle_has_fingerprints",
    "certificate_fingerprints",
    "credential_from_dict",
    "deserialize_static",
    "deserialize_vendor_data",
    "serialize_static",
    "serialize_vendor_data",
    "validate_vendor_data",
]
