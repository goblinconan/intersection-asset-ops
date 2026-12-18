"""网络资源服务包：网络域、地址池、VLAN、网段、IP 地址。"""

from app.services.network import addresses, domains, pools, prefixes, vlans

__all__ = ["addresses", "domains", "pools", "prefixes", "vlans"]
