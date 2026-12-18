package com.tj.ipam.ui.screens

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.tj.ipam.data.ApiClient
import com.tj.ipam.data.BindingDto
import com.tj.ipam.data.ReservationDto
import com.tj.ipam.data.SubnetDto
import com.tj.ipam.ui.common.InfoRow
import com.tj.ipam.ui.common.ResourceContent
import com.tj.ipam.ui.common.ScreenHeaderWithBack
import com.tj.ipam.ui.common.SectionCard
import com.tj.ipam.ui.common.StatusChip
import com.tj.ipam.ui.common.rememberResource
import com.tj.ipam.util.formatDateTime
import com.tj.ipam.util.formatNumber
import com.tj.ipam.util.formatPercent

@Composable
fun SubnetDetailScreen(api: ApiClient, subnetId: String, onBack: () -> Unit) {
    val resource = rememberResource(subnetId) { api.subnet(subnetId) }
    Column(modifier = Modifier.fillMaxSize()) {
        ScreenHeaderWithBack(title = "地址段详情", subtitle = "只读查询", onBack = onBack)
        ResourceContent(resource, Modifier.weight(1f)) { data ->
            SubnetDetailContent(data)
        }
    }
}

@Composable
private fun SubnetDetailContent(data: SubnetDto) {
    LazyColumn(
        modifier = Modifier.fillMaxSize(),
        contentPadding = PaddingValues(horizontal = 16.dp, vertical = 4.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        item {
            SectionCard(
                title = data.cidr,
                subtitle = data.subnetCode ?: "地址段编号未生成",
            ) {
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    StatusChip(data.status)
                    Text(
                        if (data.subnetType == "SUB") "Sub 扩容段" else "主地址段",
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                        fontSize = 12.sp,
                    )
                    Text(
                        data.intersection?.let { "${it.code} · ${it.name}" } ?: "—",
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                        fontSize = 12.sp,
                    )
                }
                InfoRow("网关地址", data.gatewayIp)
                InfoRow("可用范围", "${data.usableStart} ~ ${data.usableEnd}")
                InfoRow("子网掩码", "${data.subnetMask}（/${data.prefixLength}）")
                InfoRow("VLAN", data.vlan?.let { "${it.vlanId}（${it.vlanName.ifBlank { "未命名" }}）" } ?: "—")
                InfoRow("地址池", data.pool?.let { "${it.code} · ${it.cidr}" } ?: "—")
                InfoRow("创建时间", formatDateTime(data.createdAt))
            }
        }

        item {
            SectionCard(title = "容量与使用率", subtitle = "网关与保留地址不参与设备分配") {
                LinearProgressIndicator(
                    progress = { data.utilization.toFloat().coerceIn(0f, 1f) },
                    modifier = Modifier
                        .fillMaxWidth()
                        .height(6.dp),
                )
                Spacer(Modifier.height(8.dp))
                InfoRow("可分配地址", formatNumber(data.usableCount))
                InfoRow("已分配 / 保留", "${formatNumber(data.allocatedCount)} / ${formatNumber(data.reservedCount)}")
                InfoRow("剩余可分配", formatNumber(data.remainingCapacity))
                InfoRow("使用率", formatPercent(data.utilization))
            }
        }

        item {
            Text("保留地址（${data.reservations.size}）", fontWeight = FontWeight.SemiBold, fontSize = 15.sp)
        }
        if (data.reservations.isEmpty()) {
            item {
                Text("暂无保留地址", color = MaterialTheme.colorScheme.onSurfaceVariant, fontSize = 12.5.sp)
            }
        } else {
            items(data.reservations) { reservation ->
                ReservationRow(reservation)
            }
        }

        item {
            Text("设备 IP 绑定（${data.deviceBindings.size}）", fontWeight = FontWeight.SemiBold, fontSize = 15.sp)
        }
        if (data.deviceBindings.isEmpty()) {
            item {
                Text("暂无设备绑定", color = MaterialTheme.colorScheme.onSurfaceVariant, fontSize = 12.5.sp)
            }
        } else {
            items(data.deviceBindings) { binding ->
                BindingRow(binding)
            }
        }
        item { Spacer(Modifier.height(8.dp)) }
    }
}

@Composable
private fun ReservationRow(item: ReservationDto) {
    SectionCard(title = item.ipAddress ?: "—", subtitle = item.reason) {
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            StatusChip(item.status)
            Text(
                "创建人 ${item.createdBy ?: "—"} · ${formatDateTime(item.createdAt)}",
                color = MaterialTheme.colorScheme.onSurfaceVariant,
                fontSize = 12.sp,
            )
        }
    }
}

@Composable
private fun BindingRow(binding: BindingDto) {
    SectionCard(
        title = binding.ipAddress ?: "—",
        subtitle = "${binding.device?.deviceCode ?: "—"} · ${binding.device?.deviceName ?: ""}",
    ) {
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            StatusChip(binding.bindingStatus)
            Text(
                binding.changeReason ?: "—",
                color = MaterialTheme.colorScheme.onSurfaceVariant,
                fontSize = 12.sp,
            )
        }
        HorizontalDivider(modifier = Modifier.padding(vertical = 6.dp))
        Text(
            "生效 ${formatDateTime(binding.validFrom)} · 失效 ${formatDateTime(binding.validTo)}",
            color = MaterialTheme.colorScheme.onSurfaceVariant,
            fontSize = 12.sp,
        )
    }
}
