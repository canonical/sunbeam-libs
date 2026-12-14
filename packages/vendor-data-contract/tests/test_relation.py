# SPDX-FileCopyrightText: 2026 - Canonical Ltd
# SPDX-License-Identifier: Apache-2.0

"""Tests for the vendor-data relation glue (ops/charm pieces)."""

import json
from unittest import (
    mock,
)

import pytest
import yaml
from ops import (
    CharmBase,
)
from ops.testing import (
    Harness,
)
from sunbeam_vendor_data_contract import (
    relation as vendor_data_relation,
)
from sunbeam_vendor_data_contract import (
    vendor_data,
)

META = yaml.safe_dump(
    {
        "name": "consumer",
        "requires": {"vendor-data": {"interface": "openstack_vendor_data"}},
    }
)
PROVIDER_META = yaml.safe_dump(
    {
        "name": "provider",
        "provides": {"vendor-data": {"interface": "openstack_vendor_data"}},
    }
)


class _ConsumerCharm(CharmBase):
    def __init__(self, framework):
        super().__init__(framework)
        self.requires = vendor_data_relation.VendorDataRequires(self, "vendor-data")


class _ProviderCharm(CharmBase):
    def __init__(self, framework):
        super().__init__(framework)
        self.provides = vendor_data_relation.VendorDataProvides(self, "vendor-data")


def _provider_config():
    return {
        "version": 1,
        "revision": "rev-1",
        "dynamic": {
            "targets": {"cloud-init": "https://example.net/vendordata"},
            "credential_secret_id": "secret:cred-1",
        },
        "static": {
            "encoding": "gzip+base64",
            "data": vendor_data.serialize_static({"hello": "world"}),
        },
    }


def test_requires_reads_published_provider():
    """Test requires reads published provider."""
    harness = Harness(_ConsumerCharm, meta=META)
    rel_id = harness.add_relation("vendor-data", "provider")
    harness.add_relation_unit(rel_id, "provider/0")
    harness.begin()
    harness.update_relation_data(
        rel_id,
        "provider",
        {"provider": json.dumps(_provider_config())},
    )

    provider = harness.charm.requires.provider
    assert provider["revision"] == "rev-1"
    assert harness.charm.requires.credential_secret_id == "secret:cred-1"
    assert harness.charm.requires.static == {"hello": "world"}
    assert harness.charm.requires.ready


def test_requires_goneaway_event():
    """Test requires goneaway event."""
    events = []

    class Charm(_ConsumerCharm):
        def __init__(self, framework):
            super().__init__(framework)
            self.framework.observe(self.requires.on.goneaway, self._on_goneaway)

        def _on_goneaway(self, event):
            events.append("goneaway")

    harness = Harness(Charm, meta=META)
    rel_id = harness.add_relation("vendor-data", "provider")
    harness.add_relation_unit(rel_id, "provider/0")
    harness.begin()
    harness.remove_relation(rel_id)

    assert events == ["goneaway"]


def test_provides_writes_leader_only():
    """Test provides writes leader only."""
    harness = Harness(_ProviderCharm, meta=PROVIDER_META)
    rel_id = harness.add_relation("vendor-data", "consumer")
    harness.begin()

    harness.charm.provides.set_provider(_provider_config())
    assert "provider" not in harness.get_relation_data(rel_id, "provider")

    harness.set_leader(True)
    harness.charm.provides.set_provider(_provider_config())
    data = harness.get_relation_data(rel_id, "provider")
    assert vendor_data.deserialize_vendor_data(data["provider"])["revision"] == "rev-1"

    harness.charm.provides.clear_provider()
    assert "provider" not in harness.get_relation_data(rel_id, "provider")


def test_read_credential():
    """Test read credential."""
    secret = mock.MagicMock()
    secret.get_content.return_value = {
        "application-credential-id": "id-1",
        "application-credential-secret": "secret-1",
    }
    credential = vendor_data_relation.read_credential(secret)
    assert credential.credential_id == "id-1"
    assert credential.credential_secret == "secret-1"

    secret.get_content.return_value = {"application-credential-id": "id-1"}
    with pytest.raises(vendor_data.VendorDataValidationError):
        vendor_data_relation.read_credential(secret)
