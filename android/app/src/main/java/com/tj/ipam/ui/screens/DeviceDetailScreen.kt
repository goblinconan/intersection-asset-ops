package com.tj.ipam.ui.screens

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.height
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
import com.tj.ipam.data.BindingDto
import com.tj.ipam.data.DeviceDto
import com.tj.ipam.ui.common.InfoRow
import com.tj.ipam.ui.common.ResourceContent
import com.tj.ipam.ui.common.ScreenHeaderWithBack
import com.tj.ipam.ui.common.SectionCard
import com.tj.ipam.ui.common.StatusChip
import com.tj.ipam.ui.common.rememberResource
import com.tj.ipam.util.formatDateTime

@Composable
fun DeviceDetailScreen(api: ApiClient, deviceId: String, onBack: () -> Unit) {
    val resource = rememberResource(deviceId) { api.device(deviceId) }
    Column(modifier = Modifier.fillMaxSize()) {
        ScreenHeaderWithBack(title = "设备详情", subtitle = "只读查询", onBack = onBack)
        ResourceContent(resource, Modifier.weight(1f)) { data ->
            DeviceDetailContent(data)
        }
    }
}

@Composable
private fun DeviceDetailContent(data: DeviceDto) {
    LazyColumn(
        modifier = Modifier.fillMaxSize(),
        contentPadding = PaddingValues(horizontal = 16.dp, vertical = 4.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        item {
            SectionCard(
                title = data.deviceName,
                subtitle = data.deviceCode,
            ) {
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    StatusChip(data.status)
                    Text(
                        data.deviceType?.name ?: "未分类设备",
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                        fontSize = 12.sp,
                    )
                }
                InfoRow("当前 IP", data.ipAddress ?: "未分配")
                InfoRow(
                    "所属路口",
                    data.intersection?.let { "${it.code} · ${it.name}" } ?: "—",
                )
                InfoRow("厂商 / 型号", listOfNotNull(data.manufacturer, data.model).joinToString(" / ").ifBlank { "—" })
                InfoRow("序列号", data.serialNumber ?: "—")
                InfoRow("MAC 地址", data.macAddress ?: "—")
                InfoRow("说明", data.description ?: "—")
            }
        }

        item {
            Text("IP 绑定历史（${data.bindings.size}）", fontWeight = FontWeight.SemiBold, fontSize = 15.sp)
        }
        if (data.bindings.isEmpty()) {
            item {
                Text("暂无绑定记录", color = MaterialTheme.colorScheme.onSurfaceVariant, fontSize = 12.5.sp)
            }
        } else {
            items(data.bindings) { binding ->
                BindingCard(binding)
            }
        }
        item { Spacer(Modifier.height(8.dp)) }
    }
}

@Composable
private fun BindingCard(binding: BindingDto) {
    SectionCard(
        title = binding.ipAddress ?: "—",
        subtitle = binding.subnet?.let { "${it.cidr} · ${it.code}" } ?: "地址段未知",
    ) {
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            StatusChip(binding.bindingStatus)
            Text(
                binding.changeReason ?: "—",
                color = MaterialTheme.colorScheme.onSurfaceVariant,
                fontSize = 12.sp,
            )
        }
        Spacer(Modifier.height(4.dp))
        Text(
            "生效 ${formatDateTime(binding.validFrom)} · 失效 ${formatDateTime(binding.validTo)}",
            color = MaterialTheme.colorScheme.onSurfaceVariant,
            fontSize = 12.sp,
        )
    }
}
