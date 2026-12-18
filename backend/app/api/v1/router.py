"""v1 路由聚合。"""

from fastapi import APIRouter

from app.api.v1 import (
    ai,
    alerts,
    assets,
    audit,
    auth,
    automation,
    change_requests,
    devices,
    gis,
    imports,
    insights,
    inspection,
    intersections,
    inventory,
    ipam,
    models,
    monitoring,
    network_resources,
    options,
    orgs,
    pools,
    sites,
    subnets,
    system,
    topology,
    vlans,
    work_orders,
)

api_router = APIRouter()
api_router.include_router(system.router)
api_router.include_router(system.settings_router)
api_router.include_router(auth.router)
api_router.include_router(options.router)
api_router.include_router(intersections.router)
api_router.include_router(pools.router)
api_router.include_router(vlans.router)
api_router.include_router(subnets.router)
api_router.include_router(devices.router)
api_router.include_router(audit.router)
api_router.include_router(change_requests.router)
api_router.include_router(imports.router)
api_router.include_router(insights.search_router)
api_router.include_router(insights.dashboard_router)
api_router.include_router(ipam.router)
api_router.include_router(orgs.router)
api_router.include_router(sites.router)
api_router.include_router(models.router)
api_router.include_router(assets.router)
api_router.include_router(network_resources.router)
api_router.include_router(topology.router)
api_router.include_router(monitoring.router)
api_router.include_router(alerts.router)
api_router.include_router(work_orders.router)
api_router.include_router(automation.router)
api_router.include_router(inventory.router)
api_router.include_router(ai.router)
api_router.include_router(gis.router)
api_router.include_router(inspection.router)
