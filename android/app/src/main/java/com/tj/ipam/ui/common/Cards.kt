package com.tj.ipam.ui.common

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.tj.ipam.data.DeviceDto
import com.tj.ipam.data.IntersectionDto
import com.tj.ipam.data.SubnetDto
import com.tj.ipam.util.formatNumber
import com.tj.ipam.util.formatPercent

private val cardColors
    @Composable get() = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surface)

@Composable
fun IntersectionCard(item: IntersectionDto, onClick: () -> Unit) {
    Card(onClick = onClick, modifier = Modifier.fillMaxWidth(), shape = RoundedCornerShape(14.dp), colors = cardColors) {
        Column(modifier = Modifier.padding(14.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Column(modifier = Modifier.weight(1f)) {
                    Text(item.name, fontWeight = FontWeight.SemiBold, fontSize = 15.sp, maxLines = 1, overflow = TextOverflow.Ellipsis)
                    Text(item.code, color = MaterialTheme.colorScheme.onSurfaceVariant, fontSize = 12.sp)
                }
                StatusChip(item.status)
            }
            Spacer(Modifier.height(8.dp))
            Text(
                listOfNotNull(item.region?.name, "网络 ${item.networkCount}", "地址段 ${item.subnetCount}", "设备 ${item.deviceCount}")
                    .joinToString(" · "),
                color = MaterialTheme.colorScheme.onSurfaceVariant,
                fontSize = 12.sp,
            )
        }
    }
}

@Composable
fun SubnetCard(item: SubnetDto, onClick: () -> Unit, showIntersection: Boolean = true) {
    Card(onClick = onClick, modifier = Modifier.fillMaxWidth(), shape = RoundedCornerShape(14.dp), colors = cardColors) {
        Column(modifier = Modifier.padding(14.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Column(modifier = Modifier.weight(1f)) {
                    Text(item.cidr, fontWeight = FontWeight.SemiBold, fontSize = 15.sp)
                    if (showIntersection && item.intersection != null) {
                        Text(
                            "${item.intersection.code} · ${item.intersection.name}",
                            color = MaterialTheme.colorScheme.onSurfaceVariant,
                            fontSize = 12.sp,
                            maxLines = 1,
                            overflow = TextOverflow.Ellipsis,
                        )
                    }
                }
                StatusChip(item.status)
            }
            Spacer(Modifier.height(6.dp))
            Text(
                listOfNotNull(
                    "VLAN ${item.vlan?.vlanId}",
                    item.subnetType.takeIf { it == "SUB" }?.let { "Sub 扩容段" },
                    "已分配 ${formatNumber(item.allocatedCount)}",
                    "剩余 ${formatNumber(item.remainingCapacity)}",
                ).joinToString(" · "),
                color = MaterialTheme.colorScheme.onSurfaceVariant,
                fontSize = 12.sp,
            )
            Spacer(Modifier.height(8.dp))
            LinearProgressIndicator(
                progress = { item.utilization.toFloat().coerceIn(0f, 1f) },
                modifier = Modifier.fillMaxWidth().height(5.dp),
            )
            Text(
                "使用率 ${formatPercent(item.utilization)}",
                color = MaterialTheme.colorScheme.onSurfaceVariant,
                fontSize = 11.sp,
                modifier = Modifier.padding(top = 4.dp),
            )
        }
    }
}

@Composable
fun DeviceCard(item: DeviceDto, onClick: () -> Unit) {
    Card(onClick = onClick, modifier = Modifier.fillMaxWidth(), shape = RoundedCornerShape(14.dp), colors = cardColors) {
        Column(modifier = Modifier.padding(14.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Column(modifier = Modifier.weight(1f)) {
                    Text(item.deviceName, fontWeight = FontWeight.SemiBold, fontSize = 15.sp, maxLines = 1, overflow = TextOverflow.Ellipsis)
                    Text(item.deviceCode, color = MaterialTheme.colorScheme.onSurfaceVariant, fontSize = 12.sp)
                }
                StatusChip(item.status)
            }
            Spacer(Modifier.height(6.dp))
            Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                Text(item.deviceType?.name ?: "未分类", fontSize = 12.sp, color = MaterialTheme.colorScheme.onSurfaceVariant)
                if (item.intersection != null) {
                    Text(
                        "${item.intersection.code}",
                        fontSize = 12.sp,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                    )
                }
                Spacer(Modifier.weight(1f))
                Text(item.ipAddress ?: "未分配 IP", fontSize = 12.sp, fontWeight = FontWeight.Medium)
            }
        }
    }
}
