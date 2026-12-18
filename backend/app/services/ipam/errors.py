"""IPAM 领域异常：沿用统一错误模型，由全局异常处理器转换为标准错误响应。"""

from app.core.errors import ConflictError, ValidationAppError


class IpamInvalidRequest(ValidationAppError):
    """规划参数或地址校验不通过（422）。"""

    code = "IPAM_INVALID_REQUEST"


class IpamConflict(ConflictError):
    """资源已被占用、状态不允许当前操作（409）。"""

    code = "IPAM_CONFLICT"


class IpamInsufficientCapacity(ConflictError):
    """地址池、VLAN 区间或地址段容量不足（409）。"""

    code = "IPAM_INSUFFICIENT_CAPACITY"
