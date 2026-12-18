"""资产主数据服务包：组织、区域、路口、机房、机柜、分类、型号、资产台账。"""

from app.services.asset_master import assets, catalog, organizations, sites

__all__ = ["assets", "catalog", "organizations", "sites"]
