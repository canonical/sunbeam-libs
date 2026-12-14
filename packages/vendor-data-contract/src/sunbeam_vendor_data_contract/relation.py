# SPDX-FileCopyrightText: 2026 - Canonical Ltd
# SPDX-License-Identifier: Apache-2.0

"""ops/charm relation glue for the Nova vendor-data contract.

This module contains the ``ops``-dependent pieces of the ``vendor-data``
relation: provider and consumer event handling plus Juju secret reading.
It requires ``ops``; install the package with the ``charm`` extra::

    sunbeam-vendor-data-contract[charm]

The pure contract (validation, codec, limits) lives in
:mod:`sunbeam_vendor_data_contract.vendor_data` and has no ``ops``
dependency, so the snap can use it directly.
"""

import logging
from typing import (
    Any,
)

from ops.charm import (
    CharmBase,
    RelationBrokenEvent,
    RelationChangedEvent,
    RelationEvent,
)
from ops.framework import (
    EventSource,
    Object,
    ObjectEvents,
)
from ops.model import (
    ModelError,
    Relation,
    Secret,
)

from sunbeam_vendor_data_contract.vendor_data import (
    VendorDataCredential,
    VendorDataError,
    VendorDataValidationError,
    credential_from_dict,
    deserialize_static,
    deserialize_vendor_data,
    serialize_vendor_data,
)

logger = logging.getLogger(__name__)

DEFAULT_RELATION_NAME = "vendor-data"
PROVIDER_DATABAG_KEY = "provider"


def read_credential(secret: Secret) -> VendorDataCredential:
    """Read and validate a credential from a Juju secret."""
    try:
        content = secret.get_content(refresh=True)
    except (ModelError, TypeError) as exc:
        raise VendorDataValidationError(
            f"unable to read vendor-data credential secret: {exc}"
        ) from exc
    return credential_from_dict(content)


class VendorDataProviderChangedEvent(RelationEvent):
    """Emitted when the provider configuration on the relation changes."""


class VendorDataGoneAwayEvent(RelationEvent):
    """Emitted when the provider relation is removed."""


class VendorDataRequiresEvents(ObjectEvents):
    """Events emitted by :class:`VendorDataRequires`."""

    provider_changed = EventSource(VendorDataProviderChangedEvent)
    goneaway = EventSource(VendorDataGoneAwayEvent)


class VendorDataRequires(Object):
    """Consumer side of the ``openstack_vendor_data`` relation."""

    on = VendorDataRequiresEvents()

    def __init__(
        self, charm: CharmBase, relation_name: str = DEFAULT_RELATION_NAME
    ) -> None:
        """Observe the vendor-data relation events."""
        super().__init__(charm, relation_name)
        self.charm = charm
        self.relation_name = relation_name
        self.framework.observe(
            charm.on[relation_name].relation_changed,
            self._on_relation_changed,
        )
        self.framework.observe(
            charm.on[relation_name].relation_broken,
            self._on_relation_broken,
        )

    def _on_relation_changed(self, event: RelationChangedEvent) -> None:
        self.on.provider_changed.emit(event.relation)

    def _on_relation_broken(self, event: RelationBrokenEvent) -> None:
        self.on.goneaway.emit(event.relation)

    @property
    def relation(self) -> Relation | None:
        """Return the vendor-data relation, if present."""
        return self.model.get_relation(self.relation_name)

    def get_remote_app_data(self, key: str) -> str | None:
        """Return a value from the remote application databag."""
        relation = self.relation
        if relation is None or relation.app is None:
            return None
        return relation.data[relation.app].get(key)

    @property
    def raw_provider(self) -> str | None:
        """Return the raw provider value from the relation."""
        return self.get_remote_app_data(PROVIDER_DATABAG_KEY)

    @property
    def provider(self) -> dict[str, Any] | None:
        """Return the validated provider configuration, if any."""
        raw = self.raw_provider
        if not raw:
            return None
        return deserialize_vendor_data(raw)

    @property
    def dynamic(self) -> dict[str, Any] | None:
        """Return the dynamic section of the provider configuration."""
        provider = self.provider
        if not provider:
            return None
        return provider.get("dynamic")

    @property
    def credential_secret_id(self) -> str | None:
        """Return the provider credential secret reference, if any."""
        dynamic = self.dynamic
        if not dynamic:
            return None
        return dynamic.get("credential_secret_id")

    def get_credential(self) -> VendorDataCredential | None:
        """Read the provider credential from its Juju secret."""
        secret_id = self.credential_secret_id
        if not secret_id:
            return None
        secret = self.model.get_secret(id=secret_id)
        return read_credential(secret)

    @property
    def static(self) -> dict[str, Any] | None:
        """Return the decoded static vendor data, if any."""
        provider = self.provider
        if not provider:
            return None
        static = provider.get("static")
        if not static:
            return None
        return deserialize_static(static["data"])

    @property
    def ready(self) -> bool:
        """Return whether a valid provider configuration is available."""
        try:
            return self.provider is not None
        except VendorDataError:
            return False


class VendorDataProvides(Object):
    """Provider side of the ``openstack_vendor_data`` relation."""

    def __init__(
        self, charm: CharmBase, relation_name: str = DEFAULT_RELATION_NAME
    ) -> None:
        """Prepare the provider side of the relation."""
        super().__init__(charm, relation_name)
        self.charm = charm
        self.relation_name = relation_name

    def set_provider(
        self,
        config: dict[str, Any],
        relation: Relation | None = None,
    ) -> None:
        """Validate and publish a provider configuration.

        Only the leader unit writes the provider value.

        :raises VendorDataValidationError: if the configuration is invalid.
        """
        if not self.model.unit.is_leader():
            logger.debug("Not a leader unit, skipping provider publication")
            return
        payload = serialize_vendor_data(config)
        if relation is None:
            relations = list(self.model.relations[self.relation_name])
        else:
            relations = [relation]
        for rel in relations:
            rel.data[self.model.app][PROVIDER_DATABAG_KEY] = payload

    def clear_provider(self, relation: Relation | None = None) -> None:
        """Remove the provider configuration from the relation."""
        if not self.model.unit.is_leader():
            logger.debug("Not a leader unit, skipping provider withdrawal")
            return
        if relation is None:
            relations = list(self.model.relations[self.relation_name])
        else:
            relations = [relation]
        for rel in relations:
            rel.data[self.model.app].pop(PROVIDER_DATABAG_KEY, None)
