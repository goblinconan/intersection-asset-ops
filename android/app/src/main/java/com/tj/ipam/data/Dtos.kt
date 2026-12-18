package com.tj.ipam.data

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable

/** 分页响应：后端统一返回 items/total/page/page_size/pages。 */
@Serializable
data class PageDto<T>(
    val items: List<T> = emptyList(),
    val total: Int = 0,
    val page: Int = 1,
    @SerialName("page_size") val pageSize: Int = 20,
    val pages: Int = 1,
)

@Serializable
data class StatusCountDto(
    val total: Int = 0,
    @SerialName("by_status") val byStatus: Map<String, Int> = emptyMap(),
)

@Serializable
data class SubnetStatsDto(
    val total: Int = 0,
    @SerialName("by_status") val byStatus: Map<String, Int> = emptyMap(),
    @SerialName("by_type") val byType: Map<String, Int> = emptyMap(),
)

@Serializable
data class PoolStatsDto(
    val total: Int = 0,
    @SerialName("by_status") val byStatus: Map<String, Int> = emptyMap(),
    @SerialName("top_usage") val topUsage: List<PoolDto> = emptyList(),
)

@Serializable
data class DashboardDto(
    val intersections: StatusCountDto = StatusCountDto(),
    val networks: StatusCountDto = StatusCountDto(),
    val subnets: SubnetStatsDto = SubnetStatsDto(),
    val devices: StatusCountDto = StatusCountDto(),
    val vlans: StatusCountDto = StatusCountDto(),
    val pools: PoolStatsDto = PoolStatsDto(),
    @SerialName("recent_subnets") val recentSubnets: List<SubnetDto> = emptyList(),
)

@Serializable
data class UserProfileDto(
    val subject: String = "",
    val username: String = "",
    @SerialName("display_name") val displayName: String = "",
    val email: String? = null,
    val roles: List<String> = emptyList(),
    @SerialName("expires_at") val expiresAt: Long = 0,
)

@Serializable
data class DomainDto(
    val id: String = "",
    val code: String = "",
    val name: String = "",
)

@Serializable
data class RegionDto(
    val id: String = "",
    val code: String = "",
    val name: String = "",
    val level: Int = 0,
)

@Serializable
data class IntersectionRefDto(
    val id: String = "",
    val code: String = "",
    val name: String = "",
    val status: String? = null,
)

@Serializable
data class VlanDto(
    val id: String = "",
    @SerialName("vlan_id") val vlanId: Int = 0,
    @SerialName("vlan_name") val vlanName: String = "",
    val status: String = "",
    val locked: Boolean = false,
)

@Serializable
data class PoolRefDto(
    val id: String = "",
    val code: String = "",
    val cidr: String = "",
)

@Serializable
data class PoolDto(
    val id: String = "",
    val code: String = "",
    val name: String = "",
    val cidr: String = "",
    @SerialName("prefix_length") val prefixLength: Int = 0,
    val status: String = "",
    val description: String? = null,
    @SerialName("network_domain") val networkDomain: DomainDto? = null,
    @SerialName("subnet_count") val subnetCount: Int = 0,
    @SerialName("total_capacity") val totalCapacity: Int = 0,
    @SerialName("used_addresses") val usedAddresses: Int = 0,
    @SerialName("remaining_addresses") val remainingAddresses: Int = 0,
    val utilization: Double = 0.0,
    @SerialName("created_at") val createdAt: String? = null,
    @SerialName("updated_at") val updatedAt: String? = null,
)

@Serializable
data class DeviceTypeDto(
    val id: String = "",
    val code: String = "",
    val name: String = "",
    val category: String? = null,
)

@Serializable
data class ReservationDto(
    val id: String = "",
    @SerialName("ip_address") val ipAddress: String? = null,
    val reason: String = "",
    val status: String = "",
    @SerialName("created_by") val createdBy: String? = null,
    @SerialName("created_at") val createdAt: String? = null,
)

@Serializable
data class BindingDto(
    val id: String = "",
    @SerialName("ip_address") val ipAddress: String? = null,
    @SerialName("binding_status") val bindingStatus: String = "",
    val subnet: PoolRefDto? = null,
    val device: DeviceBriefDto? = null,
    @SerialName("valid_from") val validFrom: String? = null,
    @SerialName("valid_to") val validTo: String? = null,
    @SerialName("created_by") val createdBy: String? = null,
    @SerialName("change_reason") val changeReason: String? = null,
)

@Serializable
data class DeviceBriefDto(
    val id: String = "",
    @SerialName("device_code") val deviceCode: String = "",
    @SerialName("device_name") val deviceName: String = "",
    val status: String = "",
)

@Serializable
data class IntersectionDto(
    val id: String = "",
    val code: String = "",
    val name: String = "",
    val status: String = "",
    val longitude: Double? = null,
    val latitude: Double? = null,
    val description: String? = null,
    val region: RegionDto? = null,
    @SerialName("network_count") val networkCount: Int = 0,
    @SerialName("subnet_count") val subnetCount: Int = 0,
    @SerialName("device_count") val deviceCount: Int = 0,
    @SerialName("created_at") val createdAt: String? = null,
    @SerialName("updated_at") val updatedAt: String? = null,
    val networks: List<NetworkDto> = emptyList(),
    val devices: List<DeviceDto> = emptyList(),
    @SerialName("device_summary") val deviceSummary: DeviceSummaryDto? = null,
)

@Serializable
data class DeviceSummaryDto(
    val total: Int = 0,
    @SerialName("by_status") val byStatus: Map<String, Int> = emptyMap(),
)

@Serializable
data class NetworkDto(
    val id: String = "",
    val status: String = "",
    val description: String? = null,
    @SerialName("network_domain") val networkDomain: DomainDto? = null,
    val vlan: VlanDto? = null,
    val subnets: List<SubnetDto> = emptyList(),
)

@Serializable
data class SubnetDto(
    val id: String = "",
    @SerialName("subnet_code") val subnetCode: String? = null,
    val cidr: String = "",
    @SerialName("network_address") val networkAddress: String = "",
    @SerialName("subnet_mask") val subnetMask: String = "",
    @SerialName("prefix_length") val prefixLength: Int = 0,
    @SerialName("gateway_ip") val gatewayIp: String = "",
    @SerialName("broadcast_address") val broadcastAddress: String = "",
    @SerialName("usable_start") val usableStart: String = "",
    @SerialName("usable_end") val usableEnd: String = "",
    @SerialName("subnet_type") val subnetType: String = "",
    @SerialName("subnet_sequence") val subnetSequence: Int = 0,
    val status: String = "",
    @SerialName("total_addresses") val totalAddresses: Int = 0,
    @SerialName("usable_count") val usableCount: Int = 0,
    @SerialName("allocated_count") val allocatedCount: Int = 0,
    @SerialName("reserved_count") val reservedCount: Int = 0,
    @SerialName("remaining_capacity") val remainingCapacity: Int = 0,
    val utilization: Double = 0.0,
    val description: String? = null,
    @SerialName("created_by") val createdBy: String? = null,
    @SerialName("created_at") val createdAt: String? = null,
    @SerialName("updated_at") val updatedAt: String? = null,
    val intersection: IntersectionRefDto? = null,
    val network: NetworkRefDto? = null,
    @SerialName("network_domain") val networkDomain: DomainDto? = null,
    val vlan: VlanDto? = null,
    val pool: PoolRefDto? = null,
    val reservations: List<ReservationDto> = emptyList(),
    @SerialName("device_bindings") val deviceBindings: List<BindingDto> = emptyList(),
)

@Serializable
data class NetworkRefDto(
    val id: String = "",
    val status: String = "",
)

@Serializable
data class DeviceDto(
    val id: String = "",
    @SerialName("device_code") val deviceCode: String = "",
    @SerialName("device_name") val deviceName: String = "",
    val status: String = "",
    val manufacturer: String? = null,
    val model: String? = null,
    @SerialName("serial_number") val serialNumber: String? = null,
    @SerialName("mac_address") val macAddress: String? = null,
    val description: String? = null,
    @SerialName("device_type") val deviceType: DeviceTypeDto? = null,
    val intersection: IntersectionRefDto? = null,
    @SerialName("ip_address") val ipAddress: String? = null,
    @SerialName("created_at") val createdAt: String? = null,
    @SerialName("updated_at") val updatedAt: String? = null,
    val bindings: List<BindingDto> = emptyList(),
)

@Serializable
data class SearchDto(
    val query: String = "",
    val intersections: List<IntersectionRefDto> = emptyList(),
    val subnets: List<SearchSubnetDto> = emptyList(),
    val devices: List<DeviceDto> = emptyList(),
    @SerialName("ip_bindings") val ipBindings: List<SearchBindingDto> = emptyList(),
)

@Serializable
data class SearchSubnetDto(
    val id: String = "",
    @SerialName("subnet_code") val subnetCode: String? = null,
    val cidr: String = "",
    @SerialName("gateway_ip") val gatewayIp: String = "",
    @SerialName("subnet_type") val subnetType: String = "",
    val status: String = "",
    val intersection: IntersectionRefDto? = null,
    @SerialName("vlan_id") val vlanId: Int = 0,
    @SerialName("network_status") val networkStatus: String = "",
)

@Serializable
data class SearchBindingDto(
    val id: String = "",
    @SerialName("ip_address") val ipAddress: String? = null,
    @SerialName("binding_status") val bindingStatus: String = "",
    val device: DeviceBriefDto? = null,
    val intersection: IntersectionRefDto? = null,
    val subnet: PoolRefDto? = null,
)

// P6 现场巡检与工单处理

@Serializable
data class ChecklistItemDto(
    val key: String = "",
    val label: String = "",
    val required: Boolean = true,
)

@Serializable
data class InspectionPlanDto(
    val id: String = "",
    val code: String = "",
    val name: String = "",
    val description: String? = null,
    @SerialName("scope_type") val scopeType: String = "GENERAL",
    @SerialName("site_name") val siteName: String? = null,
    @SerialName("asset_no") val assetNo: String? = null,
    @SerialName("asset_name") val assetName: String? = null,
    @SerialName("interval_days") val intervalDays: Int = 0,
    val checklist: List<ChecklistItemDto> = emptyList(),
    val enabled: Boolean = true,
)

@Serializable
data class InspectionItemDto(
    val id: String = "",
    @SerialName("item_key") val itemKey: String = "",
    val label: String = "",
    @SerialName("sort_order") val sortOrder: Int = 0,
    val required: Boolean = true,
    val result: String = "PENDING",
    val remark: String? = null,
)

@Serializable
data class InspectionTaskDto(
    val id: String = "",
    val code: String = "",
    @SerialName("plan_id") val planId: String? = null,
    @SerialName("plan_name") val planName: String? = null,
    val title: String = "",
    val description: String? = null,
    @SerialName("site_code") val siteCode: String? = null,
    @SerialName("site_name") val siteName: String? = null,
    @SerialName("asset_no") val assetNo: String? = null,
    @SerialName("asset_name") val assetName: String? = null,
    val assignee: String? = null,
    val status: String = "",
    val result: String? = null,
    @SerialName("due_at") val dueAt: String? = null,
    @SerialName("started_at") val startedAt: String? = null,
    @SerialName("completed_at") val completedAt: String? = null,
    val summary: String? = null,
    @SerialName("work_order_id") val workOrderId: String? = null,
    @SerialName("work_order_code") val workOrderCode: String? = null,
    @SerialName("created_at") val createdAt: String? = null,
    @SerialName("updated_at") val updatedAt: String? = null,
    val items: List<InspectionItemDto> = emptyList(),
)

@Serializable
data class InspectionStartRequest(
    val assignee: String? = null,
)

@Serializable
data class InspectionItemResultRequest(
    @SerialName("item_key") val itemKey: String,
    val result: String,
    val remark: String? = null,
)

@Serializable
data class InspectionCompleteRequest(
    val items: List<InspectionItemResultRequest>,
    val summary: String? = null,
    @SerialName("create_work_order") val createWorkOrder: Boolean = false,
    @SerialName("work_order_title") val workOrderTitle: String? = null,
    val priority: String = "HIGH",
)

@Serializable
data class InspectionCancelRequest(
    val reason: String? = null,
)

@Serializable
data class WorkOrderDto(
    val id: String = "",
    val code: String = "",
    @SerialName("work_order_type") val workOrderType: String = "FAULT",
    val title: String = "",
    val description: String? = null,
    val priority: String = "MEDIUM",
    val status: String = "",
    val assignee: String? = null,
    @SerialName("asset_no") val assetNo: String? = null,
    @SerialName("asset_name") val assetName: String? = null,
    @SerialName("due_at") val dueAt: String? = null,
    val resolution: String? = null,
    @SerialName("created_at") val createdAt: String? = null,
    @SerialName("updated_at") val updatedAt: String? = null,
)

@Serializable
data class WorkOrderTransitionRequest(
    val status: String,
    val assignee: String? = null,
    val resolution: String? = null,
    val note: String? = null,
)
