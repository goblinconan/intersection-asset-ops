package com.tj.ipam.ui.screens

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.FilterChip
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.tj.ipam.data.ApiClient
import com.tj.ipam.data.WorkOrderDto
import com.tj.ipam.ui.common.PagedList
import com.tj.ipam.ui.common.ScreenHeader
import com.tj.ipam.ui.common.StatusChip
import com.tj.ipam.ui.common.rememberPaged
import com.tj.ipam.util.formatDateTime
import com.tj.ipam.util.statusLabel
import kotlinx.coroutines.launch

private const val PAGE_SIZE = 20

private val FILTERS = listOf(
    "" to "全部",
    "OPEN" to "待处理",
    "ASSIGNED" to "已指派",
    "IN_PROGRESS" to "处理中",
    "PENDING_VERIFY" to "待验收",
    "CLOSED" to "已关闭",
)

@Composable
fun WorkOrdersScreen(api: ApiClient, onOpen: (String) -> Unit) {
    var status by remember { mutableStateOf("") }
    val state = rememberPaged(status) { page ->
        api.workOrders(status.ifBlank { null }, page = page, pageSize = PAGE_SIZE)
    }
    val scope = rememberCoroutineScope()

    Column(modifier = Modifier.fillMaxSize()) {
        ScreenHeader("运维工单", "现场处理与验收闭环")
        LazyRow(
            modifier = Modifier.fillMaxWidth(),
            contentPadding = androidx.compose.foundation.layout.PaddingValues(horizontal = 16.dp),
            horizontalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            items(FILTERS) { (value, label) ->
                FilterChip(
                    selected = status == value,
                    onClick = { status = value },
                    label = { Text(label, fontSize = 12.sp) },
                )
            }
        }
        Spacer(Modifier.height(6.dp))
        PagedList(
            state = state,
            onLoadMore = {
                scope.launch {
                    state.loadMore { page ->
                        api.workOrders(status.ifBlank { null }, page = page, pageSize = PAGE_SIZE)
                    }
                }
            },
            onRetry = {
                scope.launch {
                    state.refresh { page ->
                        api.workOrders(status.ifBlank { null }, page = page, pageSize = PAGE_SIZE)
                    }
                }
            },
            emptyTitle = "暂无工单",
            modifier = Modifier
                .fillMaxWidth()
                .weight(1f)
                .padding(horizontal = 16.dp, vertical = 8.dp),
        ) { order ->
            WorkOrderCard(order, onClick = { onOpen(order.id) })
        }
    }
}

@Composable
private fun WorkOrderCard(order: WorkOrderDto, onClick: () -> Unit) {
    Card(
        onClick = onClick,
        modifier = Modifier.fillMaxWidth(),
        shape = RoundedCornerShape(14.dp),
        colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surface),
    ) {
        Column(modifier = Modifier.padding(14.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Column(modifier = Modifier.weight(1f)) {
                    Text(
                        order.title,
                        fontWeight = FontWeight.SemiBold,
                        fontSize = 15.sp,
                        maxLines = 1,
                        overflow = TextOverflow.Ellipsis,
                    )
                    Text(order.code, color = MaterialTheme.colorScheme.onSurfaceVariant, fontSize = 12.sp)
                }
                StatusChip(order.status)
            }
            Spacer(Modifier.height(6.dp))
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalAlignment = Alignment.CenterVertically) {
                StatusChip(order.priority)
                Text(
                    statusLabel(order.workOrderType),
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                    fontSize = 12.sp,
                )
                if (!order.assignee.isNullOrBlank()) {
                    Text(
                        "处理人 ${order.assignee}",
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                        fontSize = 12.sp,
                    )
                }
            }
            Spacer(Modifier.height(6.dp))
            Text(
                listOfNotNull(order.assetNo, order.assetName).joinToString(" · ").ifBlank {
                    order.dueAt?.let { "截止 ${formatDateTime(it)}" } ?: "未关联资产"
                },
                color = MaterialTheme.colorScheme.onSurfaceVariant,
                fontSize = 12.sp,
                maxLines = 1,
                overflow = TextOverflow.Ellipsis,
            )
        }
    }
}
