package com.tj.ipam.ui.screens

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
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
import com.tj.ipam.data.InspectionTaskDto
import com.tj.ipam.ui.common.PagedList
import com.tj.ipam.ui.common.ScreenHeader
import com.tj.ipam.ui.common.StatusChip
import com.tj.ipam.ui.common.inspectionStatusText
import com.tj.ipam.ui.common.rememberPaged
import com.tj.ipam.util.formatDateTime
import kotlinx.coroutines.launch

private const val PAGE_SIZE = 20

private val FILTERS = listOf(
    "" to "全部",
    "PLANNED" to "待开始",
    "IN_PROGRESS" to "进行中",
    "COMPLETED" to "已完成",
)

@Composable
fun InspectionsScreen(api: ApiClient, onOpen: (String) -> Unit) {
    var status by remember { mutableStateOf("") }
    val state = rememberPaged(status) { page ->
        api.inspectionTasks(status.ifBlank { null }, page = page, pageSize = PAGE_SIZE)
    }
    val scope = rememberCoroutineScope()

    Column(modifier = Modifier.fillMaxSize()) {
        ScreenHeader("现场巡检", "按计划执行巡检，异常可直接转工单")
        Row(
            modifier = Modifier
                .fillMaxWidth()
                .padding(horizontal = 16.dp),
            horizontalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            FILTERS.forEach { (value, label) ->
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
                        api.inspectionTasks(
                            status.ifBlank { null },
                            page = page,
                            pageSize = PAGE_SIZE,
                        )
                    }
                }
            },
            onRetry = {
                scope.launch {
                    state.refresh { page ->
                        api.inspectionTasks(
                            status.ifBlank { null },
                            page = page,
                            pageSize = PAGE_SIZE,
                        )
                    }
                }
            },
            emptyTitle = "暂无巡检任务",
            modifier = Modifier
                .fillMaxWidth()
                .weight(1f)
                .padding(horizontal = 16.dp, vertical = 8.dp),
        ) { task ->
            InspectionTaskCard(task, onClick = { onOpen(task.id) })
        }
    }
}

@Composable
private fun InspectionTaskCard(task: InspectionTaskDto, onClick: () -> Unit) {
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
                        task.title,
                        fontWeight = FontWeight.SemiBold,
                        fontSize = 15.sp,
                        maxLines = 1,
                        overflow = TextOverflow.Ellipsis,
                    )
                    Text(task.code, color = MaterialTheme.colorScheme.onSurfaceVariant, fontSize = 12.sp)
                }
                StatusChip(task.status, inspectionStatusText(task.status))
            }
            Spacer(Modifier.height(6.dp))
            Text(
                listOfNotNull(
                    task.siteName,
                    task.assetNo,
                    task.assignee?.let { "处理人 $it" },
                ).joinToString(" · ").ifBlank { task.planName ?: "未关联计划" },
                color = MaterialTheme.colorScheme.onSurfaceVariant,
                fontSize = 12.sp,
                maxLines = 1,
                overflow = TextOverflow.Ellipsis,
            )
            Spacer(Modifier.height(6.dp))
            Row(verticalAlignment = Alignment.CenterVertically) {
                Text(
                    task.dueAt?.let { "截止 ${formatDateTime(it)}" } ?: "未设置截止时间",
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                    fontSize = 12.sp,
                )
                Spacer(Modifier.weight(1f))
                task.result?.let { StatusChip(it) }
            }
        }
    }
}
