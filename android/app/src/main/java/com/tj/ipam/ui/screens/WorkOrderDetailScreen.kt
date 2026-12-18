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
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.tj.ipam.data.ApiClient
import com.tj.ipam.data.WorkOrderDto
import com.tj.ipam.data.WorkOrderTransitionRequest
import com.tj.ipam.ui.common.InfoRow
import com.tj.ipam.ui.common.ResourceContent
import com.tj.ipam.ui.common.ScreenHeaderWithBack
import com.tj.ipam.ui.common.SectionCard
import com.tj.ipam.ui.common.StatusChip
import com.tj.ipam.ui.common.rememberResource
import com.tj.ipam.util.formatDateTime
import com.tj.ipam.util.statusLabel
import kotlinx.coroutines.launch

@Composable
fun WorkOrderDetailScreen(api: ApiClient, orderId: String, onBack: () -> Unit) {
    var reloadKey by remember { mutableIntStateOf(0) }
    var message by remember { mutableStateOf<String?>(null) }
    val resource = rememberResource(orderId to reloadKey) { api.workOrder(orderId) }

    Column(modifier = Modifier.fillMaxSize()) {
        ScreenHeaderWithBack(title = "工单详情", subtitle = "现场处理与验收", onBack = onBack)
        if (!message.isNullOrBlank()) {
            Text(
                message.orEmpty(),
                color = MaterialTheme.colorScheme.error,
                fontSize = 12.5.sp,
                modifier = Modifier.padding(horizontal = 16.dp, vertical = 2.dp),
            )
        }
        ResourceContent(resource, Modifier.weight(1f)) { order ->
            WorkOrderContent(
                order = order,
                api = api,
                onError = { message = it },
                onChanged = {
                    message = null
                    reloadKey++
                },
            )
        }
    }
}

@Composable
private fun WorkOrderContent(
    order: WorkOrderDto,
    api: ApiClient,
    onError: (String) -> Unit,
    onChanged: () -> Unit,
) {
    val scope = rememberCoroutineScope()
    var busy by remember(order.id) { mutableStateOf(false) }
    var showAssign by remember { mutableStateOf(false) }
    var showClose by remember { mutableStateOf(false) }
    var showCancel by remember { mutableStateOf(false) }
    var assigneeInput by remember(order.id) { mutableStateOf(order.assignee.orEmpty()) }
    var resolutionInput by remember(order.id) { mutableStateOf("") }

    fun transition(
        status: String,
        assignee: String? = null,
        resolution: String? = null,
    ) {
        if (busy) {
            return
        }
        busy = true
        scope.launch {
            try {
                api.transitionWorkOrder(
                    order.id,
                    WorkOrderTransitionRequest(
                        status = status,
                        assignee = assignee,
                        resolution = resolution,
                    ),
                )
                showAssign = false
                showClose = false
                showCancel = false
                onChanged()
            } catch (error: Exception) {
                onError(error.message ?: "工单流转失败")
            } finally {
                busy = false
            }
        }
    }

    LazyColumn(
        modifier = Modifier.fillMaxSize(),
        contentPadding = PaddingValues(horizontal = 16.dp, vertical = 4.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        item {
            SectionCard(title = order.title, subtitle = order.code) {
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    StatusChip(order.status)
                    StatusChip(order.priority)
                    Text(
                        statusLabel(order.workOrderType),
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                        fontSize = 12.sp,
                    )
                }
                InfoRow("优先级", statusLabel(order.priority))
                InfoRow("处理人", order.assignee ?: "未指派")
                InfoRow("资产", listOfNotNull(order.assetNo, order.assetName).joinToString(" · ").ifBlank { "—" })
                InfoRow("截止时间", formatDateTime(order.dueAt))
                InfoRow("创建时间", formatDateTime(order.createdAt))
                InfoRow("问题描述", order.description ?: "—")
                if (!order.resolution.isNullOrBlank()) {
                    InfoRow("处理结果", order.resolution.orEmpty())
                }
            }
        }

        item {
            when (order.status) {
                "OPEN" -> Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    Button(
                        onClick = { showAssign = true },
                        enabled = !busy,
                        modifier = Modifier.weight(1f),
                    ) { Text("指派工单") }
                    OutlinedButton(
                        onClick = { showCancel = true },
                        enabled = !busy,
                        modifier = Modifier.weight(1f),
                    ) { Text("取消工单") }
                }

                "ASSIGNED" -> Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    Button(
                        onClick = { transition("IN_PROGRESS") },
                        enabled = !busy,
                        modifier = Modifier.weight(1f),
                    ) { Text("开始处理") }
                    OutlinedButton(
                        onClick = { showCancel = true },
                        enabled = !busy,
                        modifier = Modifier.weight(1f),
                    ) { Text("取消工单") }
                }

                "IN_PROGRESS" -> Button(
                    onClick = { transition("PENDING_VERIFY") },
                    enabled = !busy,
                    modifier = Modifier.fillMaxWidth(),
                ) { Text("提交验收") }

                "PENDING_VERIFY" -> Button(
                    onClick = { showClose = true },
                    enabled = !busy,
                    modifier = Modifier.fillMaxWidth(),
                ) { Text("关闭工单") }
            }
        }
        item { Spacer(Modifier.height(8.dp)) }
    }

    if (showAssign) {
        AlertDialog(
            onDismissRequest = { showAssign = false },
            title = { Text("指派工单") },
            text = {
                OutlinedTextField(
                    value = assigneeInput,
                    onValueChange = { assigneeInput = it },
                    modifier = Modifier.fillMaxWidth(),
                    label = { Text("处理人账号") },
                    singleLine = true,
                )
            },
            confirmButton = {
                TextButton(
                    enabled = !busy,
                    onClick = {
                        if (assigneeInput.isBlank()) {
                            onError("请填写处理人账号")
                        } else {
                            transition("ASSIGNED", assignee = assigneeInput.trim())
                        }
                    },
                ) { Text("确认指派") }
            },
            dismissButton = {
                TextButton(onClick = { showAssign = false }) { Text("取消") }
            },
        )
    }

    if (showClose) {
        AlertDialog(
            onDismissRequest = { showClose = false },
            title = { Text("关闭工单") },
            text = {
                Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    Text("关闭前请填写处理结果。", fontSize = 12.5.sp)
                    OutlinedTextField(
                        value = resolutionInput,
                        onValueChange = { resolutionInput = it },
                        modifier = Modifier.fillMaxWidth(),
                        label = { Text("处理结果") },
                        minLines = 2,
                        maxLines = 4,
                    )
                }
            },
            confirmButton = {
                TextButton(
                    enabled = !busy,
                    onClick = {
                        if (resolutionInput.isBlank()) {
                            onError("关闭工单必须填写处理结果")
                        } else {
                            transition("CLOSED", resolution = resolutionInput.trim())
                        }
                    },
                ) { Text("确认关闭") }
            },
            dismissButton = {
                TextButton(onClick = { showClose = false }) { Text("取消") }
            },
        )
    }

    if (showCancel) {
        AlertDialog(
            onDismissRequest = { showCancel = false },
            title = { Text("取消工单") },
            text = { Text("仅在待处理或已指派状态下可以取消，确认取消？", fontSize = 12.5.sp) },
            confirmButton = {
                TextButton(enabled = !busy, onClick = { transition("CANCELLED") }) {
                    Text("确认取消")
                }
            },
            dismissButton = {
                TextButton(onClick = { showCancel = false }) { Text("返回") }
            },
        )
    }
}
