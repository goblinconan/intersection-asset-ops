package com.tj.ipam.ui.screens

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.tj.ipam.data.ApiClient
import com.tj.ipam.data.IntersectionDto
import com.tj.ipam.ui.common.DeviceCard
import com.tj.ipam.ui.common.InfoRow
import com.tj.ipam.ui.common.ResourceContent
import com.tj.ipam.ui.common.ScreenHeaderWithBack
import com.tj.ipam.ui.common.SectionCard
import com.tj.ipam.ui.common.StatusChip
import com.tj.ipam.ui.common.SubnetCard
import com.tj.ipam.ui.common.rememberResource
import com.tj.ipam.util.formatDateTime
import com.tj.ipam.util.formatNumber

@Composable
fun IntersectionDetailScreen(
    api: ApiClient,
    intersectionId: String,
    onBack: () -> Unit,
    onOpenSubnet: (String) -> Unit,
    onOpenDevice: (String) -> Unit,
) {
    val resource = rememberResource(intersectionId) { api.intersection(intersectionId) }
    Column(modifier = Modifier.fillMaxSize()) {
        ScreenHeaderWithBack(
            title = "路口详情",
            subtitle = "只读查询",
            onBack = onBack,
        )
        ResourceContent(resource, Modifier.weight(1f)) { data ->
            IntersectionDetailContent(data, onOpenSubnet, onOpenDevice)
        }
    }
}

@Composable
private fun IntersectionDetailContent(
    data: IntersectionDto,
    onOpenSubnet: (String) -> Unit,
    onOpenDevice: (String) -> Unit,
) {
    LazyColumn(
        modifier = Modifier.fillMaxSize(),
        contentPadding = PaddingValues(horizontal = 16.dp, vertical = 4.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        item {
            SectionCard(
                title = "${data.code} · ${data.name}",
                subtitle = data.description ?: "路口网络与设备台账",
            ) {
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    StatusChip(data.status)
                    Text(
                        data.region?.name ?: "未归属区域",
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                        fontSize = 12.sp,
                    )
                }
                InfoRow("网络 / 地址段 / 设备", "${data.networkCount} / ${data.subnetCount} / ${data.deviceCount}")
                if (data.longitude != null && data.latitude != null) {
                    InfoRow("经纬度", "${data.longitude}, ${data.latitude}")
                }
                InfoRow("创建时间", formatDateTime(data.createdAt))
            }
        }

        item {
            Text("网络与地址段", fontWeight = FontWeight.SemiBold, fontSize = 15.sp)
        }
        if (data.networks.isEmpty()) {
            item {
                Text("暂无网络", color = MaterialTheme.colorScheme.onSurfaceVariant, fontSize = 12.5.sp)
            }
        } else {
            data.networks.forEach { network ->
                item(key = "network-${network.id}") {
                    SectionCard(
                        title = network.networkDomain?.name ?: "路口网络",
                        subtitle = "VLAN ${network.vlan?.vlanId ?: "—"} · 网络状态 ${network.status}",
                    ) {
                        if (network.subnets.isEmpty()) {
                            Text(
                                "该网络下暂无地址段",
                                color = MaterialTheme.colorScheme.onSurfaceVariant,
                                fontSize = 12.5.sp,
                            )
                        } else {
                            Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                                network.subnets.forEach { subnet ->
                                    SubnetCard(
                                        item = subnet,
                                        onClick = { onOpenSubnet(subnet.id) },
                                        showIntersection = false,
                                    )
                                }
                            }
                        }
                    }
                }
            }
        }

        item {
            Text(
                "设备（${formatNumber(data.deviceSummary?.total ?: data.devices.size)}）",
                fontWeight = FontWeight.SemiBold,
                fontSize = 15.sp,
            )
        }
        if (data.devices.isEmpty()) {
            item {
                Text("暂无设备", color = MaterialTheme.colorScheme.onSurfaceVariant, fontSize = 12.5.sp)
            }
        } else {
            items(data.devices) { device ->
                DeviceCard(device, onClick = { onOpenDevice(device.id) })
            }
        }
    }
}
