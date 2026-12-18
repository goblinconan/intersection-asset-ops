"""v1 路由聚合。"""

from fastapi import APIRouter

from app.api.v1 import ipam, subnets, system

api_router = APIRouter()
api_router.include_router(system.router)
api_router.include_router(ipam.router)
api_router.include_router(subnets.router)
