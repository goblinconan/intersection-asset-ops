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
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.tj.ipam.data.ApiClient
import com.tj.ipam.data.IntersectionRefDto
import com.tj.ipam.data.SearchDto
import com.tj.ipam.data.SearchSubnetDto
import com.tj.ipam.ui.common.DeviceCard
import com.tj.ipam.ui.common.EmptyView
import com.tj.ipam.ui.common.ErrorView
import com.tj.ipam.ui.common.LoadingView
import com.tj.ipam.ui.common.LoadState
import com.tj.ipam.ui.common.ScreenHeader
import com.tj.ipam.ui.common.SearchBar
import com.tj.ipam.ui.common.StatusChip
import com.tj.ipam.ui.common.rememberResource

@Composable
fun SearchScreen(
    api: ApiClient,
    onOpenIntersection: (String) -> Unit,
    onOpenSubnet: (String) -> Unit,
    onOpenDevice: (String) -> Unit,
) {
    var input by remember { mutableStateOf("") }
    var query by remember { mutableStateOf("") }
    val resource = rememberResource(query) {
        if (query.isBlank()) null else api.search(query)
    }

    Column(modifier = Modifier.fillMaxSize()) {
        ScreenHeader("全局搜索", "支持路口编号/名称、CIDR、设备与 IP 地址")
        SearchBar(
            value = input,
            placeholder = "如 TJ-HP-0001、10.10.0.0/25 或 10.10.0.2",
            onValueChange = { input = it },
            onSearch = { query = input.trim() },
        )
        when (val current = resource.state) {
            LoadState.Loading -> if (query.isNotBlank()) {
                LoadingView(Modifier.weight(1f))
            } else {
                EmptyView("输入关键字后开始搜索", Modifier.weight(1f))
            }
            is LoadState.Failed -> ErrorView(current.message, resource::reload, Modifier.weight(1f))
            is LoadState.Ready -> {
                val data = current.data
                if (data == null) {
                    EmptyView("输入关键字后开始搜索", Modifier.weight(1f))
                } else if (data.isEmpty()) {
                    EmptyView("没有匹配“$query”的结果", Modifier.weight(1f))
                } else {
                    SearchResultList(data, onOpenIntersection, onOpenSubnet, onOpenDevice, Modifier.weight(1f))
                }
            }
        }
    }
}

private fun SearchDto.isEmpty(): Boolean =
    intersections.isEmpty() && subnets.isEmpty() && devices.isEmpty() && ipBindings.isEmpty()

@Composable
private fun SearchResultList(
    data: SearchDto,
    onOpenIntersection: (String) -> Unit,
    onOpenSubnet: (String) -> Unit,
    onOpenDevice: (String) -> Unit,
    modifier: Modifier = Modifier,
) {
    LazyColumn(
        modifier = modifier.fillMaxSize(),
        contentPadding = PaddingValues(horizontal = 16.dp, vertical = 8.dp),
        verticalArrangement = Arrangement.spacedBy(10.dp),
    ) {
        if (data.intersections.isNotEmpty()) {
            item { ResultTitle("路口", data.intersections.size) }
            items(data.intersections) { item ->
                SearchIntersectionCard(item, onClick = { onOpenIntersection(item.id) })
            }
        }
        if (data.subnets.isNotEmpty()) {
            item { ResultTitle("地址段", data.subnets.size) }
            items(data.subnets) { item ->
                SearchSubnetCard(item, onClick = { onOpenSubnet(item.id) })
            }
        }
        if (data.devices.isNotEmpty()) {
            item { ResultTitle("设备", data.devices.size) }
            items(data.devices) { item ->
                DeviceCard(item, onClick = { onOpenDevice(item.id) })
            }
        }
        if (data.ipBindings.isNotEmpty()) {
            item { ResultTitle("IP 绑定", data.ipBindings.size) }
            items(data.ipBindings) { binding ->
                Card(
                    modifier = Modifier.fillMaxWidth(),
                    shape = RoundedCornerShape(14.dp),
                    colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surface),
                ) {
                    Column(modifier = Modifier.padding(14.dp)) {
                        Row {
                            Text(
                                binding.ipAddress ?: "—",
                                fontWeight = FontWeight.SemiBold,
                                fontSize = 15.sp,
                                modifier = Modifier.weight(1f),
                            )
                            StatusChip(binding.bindingStatus)
                        }
                        Spacer(Modifier.height(4.dp))
                        Text(
                            listOfNotNull(
                                binding.device?.deviceCode,
                                binding.device?.deviceName,
                                binding.intersection?.code,
                                binding.subnet?.cidr,
                            ).joinToString(" · "),
                            color = MaterialTheme.colorScheme.onSurfaceVariant,
                            fontSize = 12.sp,
                        )
                    }
                }
            }
        }
        item { Spacer(Modifier.height(8.dp)) }
    }
}

@Composable
private fun ResultTitle(title: String, count: Int) {
    Row(modifier = Modifier.fillMaxWidth()) {
        Text("$title（$count）", fontWeight = FontWeight.SemiBold, fontSize = 15.sp)
        Spacer(Modifier.weight(1f))
    }
}

@Composable
private fun SearchIntersectionCard(item: IntersectionRefDto, onClick: () -> Unit) {
    Card(
        onClick = onClick,
        modifier = Modifier.fillMaxWidth(),
        shape = RoundedCornerShape(14.dp),
        colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surface),
    ) {
        Column(modifier = Modifier.padding(14.dp)) {
            Row {
                Text(item.code, fontWeight = FontWeight.SemiBold, fontSize = 15.sp, modifier = Modifier.weight(1f))
                item.status?.let { StatusChip(it) }
            }
            Spacer(Modifier.height(4.dp))
            Text(
                item.name,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
                fontSize = 12.sp,
            )
        }
    }
}

@Composable
private fun SearchSubnetCard(item: SearchSubnetDto, onClick: () -> Unit) {
    Card(
        onClick = onClick,
        modifier = Modifier.fillMaxWidth(),
        shape = RoundedCornerShape(14.dp),
        colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surface),
    ) {
        Column(modifier = Modifier.padding(14.dp)) {
            Row {
                Text(item.cidr, fontWeight = FontWeight.SemiBold, fontSize = 15.sp, modifier = Modifier.weight(1f))
                StatusChip(item.status)
            }
            Spacer(Modifier.height(4.dp))
            Text(
                listOfNotNull(
                    item.intersection?.let { "${it.code} · ${it.name}" },
                    "VLAN ${item.vlanId}",
                    "网关 ${item.gatewayIp}",
                ).joinToString(" · "),
                color = MaterialTheme.colorScheme.onSurfaceVariant,
                fontSize = 12.sp,
            )
        }
    }
}
