"""ORM 模型统一导出，供 Alembic 与应用层导入。"""

from app.models.asset import (
    ASSET_STATUSES,
    ASSET_TRANSITIONS,
    Asset,
    AssetAssignment,
    AssetCategory,
    AssetLifecycleEvent,
    DeviceModel,
)
from app.models.device import Device, DeviceIp, DeviceType
from app.models.intersection import Intersection
from app.models.network import (
    IntersectionNetwork,
    IpPool,
    IpReservation,
    NetworkDomain,
    Subnet,
    Vlan,
)
from app.models.operations import (
    AuditLog,
    BackupRecord,
    ChangeRequest,
    ImportError,
    ImportJob,
    SystemConfig,
)
from app.models.org import OrgOrganization, OrgRegion
from app.models.organization import Organization, Region
from app.models.site import Rack, Room, Site

__all__ = [
    "ASSET_STATUSES",
    "ASSET_TRANSITIONS",
    "Asset",
    "AssetAssignment",
    "AssetCategory",
    "AssetLifecycleEvent",
    "AuditLog",
    "BackupRecord",
    "ChangeRequest",
    "Device",
    "DeviceIp",
    "DeviceModel",
    "DeviceType",
    "ImportError",
    "ImportJob",
    "Intersection",
    "IntersectionNetwork",
    "IpPool",
    "IpReservation",
    "NetworkDomain",
    "OrgOrganization",
    "OrgRegion",
    "Organization",
    "Rack",
    "Region",
    "Room",
    "Site",
    "Subnet",
    "SystemConfig",
    "Vlan",
]
