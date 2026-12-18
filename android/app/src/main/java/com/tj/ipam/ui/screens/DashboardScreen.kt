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
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.tj.ipam.data.ApiClient
import com.tj.ipam.data.DashboardDto
import com.tj.ipam.ui.common.ResourceContent
import com.tj.ipam.ui.common.ScreenHeader
import com.tj.ipam.ui.common.SectionCard
import com.tj.ipam.ui.common.SubnetCard
import com.tj.ipam.ui.common.rememberResource
import com.tj.ipam.util.formatNumber
import com.tj.ipam.util.formatPercent

@Composable
fun DashboardScreen(
    api: ApiClient,
    onLogout: () -> Unit,
    onOpenSubnet: (String) -> Unit,
) {
    val resource = rememberResource("dashboard") { api.dashboard() }
    Column(modifier = Modifier.fillMaxSize()) {
        ScreenHeader(
            title = "平台概览",
            subtitle = "路口地址规划与运维态势",
            trailing = {
                TextButton(onClick = onLogout) { Text("退出") }
            },
        )
        ResourceContent(resource, Modifier.weight(1f)) { data ->
            DashboardContent(data, onOpenSubnet)
        }
    }
}

@Composable
private fun DashboardContent(data: DashboardDto, onOpenSubnet: (String) -> Unit) {
    LazyColumn(
        modifier = Modifier.fillMaxSize(),
        contentPadding = PaddingValues(horizontal = 16.dp, vertical = 4.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        item {
            Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                StatCard("路口总数", data.intersections.total, Modifier.weight(1f))
                StatCard("设备总数", data.devices.total, Modifier.weight(1f))
            }
        }
        item {
            Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                StatCard("地址段", data.subnets.total, Modifier.weight(1f))
                StatCard("VLAN", data.vlans.total, Modifier.weight(1f))
            }
        }
        item {
            SectionCard(title = "地址池使用率", subtitle = "按使用率倒序，最多展示前 5 个") {
                if (data.pools.topUsage.isEmpty()) {
                    Text(
                        "暂无地址池数据",
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                        fontSize = 12.5.sp,
                    )
                } else {
                    data.pools.topUsage.forEach { pool ->
                        Column(modifier = Modifier.padding(vertical = 5.dp)) {
                            Row(modifier = Modifier.fillMaxWidth()) {
                                Text(
                                    "${pool.code} · ${pool.cidr}",
                                    fontSize = 13.sp,
                                    modifier = Modifier.weight(1f),
                                )
                                Text(formatPercent(pool.utilization), fontSize = 12.sp)
                            }
                            LinearProgressIndicator(
                                progress = { pool.utilization.toFloat().coerceIn(0f, 1f) },
                                modifier = Modifier
                                    .fillMaxWidth()
                                    .height(5.dp)
                                    .padding(top = 4.dp),
                            )
                            Text(
                                "已占用 ${formatNumber(pool.usedAddresses)} / 容量 ${formatNumber(pool.totalCapacity)}",
                                color = MaterialTheme.colorScheme.onSurfaceVariant,
                                fontSize = 11.sp,
                            )
                        }
                    }
                }
            }
        }
        item {
            Text(
                "最近新增地址段",
                fontWeight = FontWeight.SemiBold,
                fontSize = 15.sp,
                modifier = Modifier.padding(top = 4.dp),
            )
        }
        if (data.recentSubnets.isEmpty()) {
            item {
                Text(
                    "暂无地址段",
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                    fontSize = 12.5.sp,
                )
            }
        } else {
            items(data.recentSubnets.take(10)) { subnet ->
                SubnetCard(subnet, onClick = { onOpenSubnet(subnet.id) })
            }
        }
        item { Spacer(Modifier.height(8.dp)) }
    }
}

@Composable
private fun StatCard(label: String, value: Int, modifier: Modifier = Modifier) {
    Card(
        modifier = modifier,
        shape = RoundedCornerShape(14.dp),
        colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surface),
    ) {
        Column(modifier = Modifier.padding(14.dp)) {
            Text(label, color = MaterialTheme.colorScheme.onSurfaceVariant, fontSize = 12.sp)
            Spacer(Modifier.height(4.dp))
            Text(formatNumber(value), fontSize = 24.sp, fontWeight = FontWeight.Bold)
        }
    }
}
