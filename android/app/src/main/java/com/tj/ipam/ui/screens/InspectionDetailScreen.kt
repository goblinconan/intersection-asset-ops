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
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.FilterChip
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateMapOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.tj.ipam.data.ApiClient
import com.tj.ipam.data.InspectionCompleteRequest
import com.tj.ipam.data.InspectionItemDto
import com.tj.ipam.data.InspectionItemResultRequest
import com.tj.ipam.data.InspectionTaskDto
import com.tj.ipam.ui.common.InfoRow
import com.tj.ipam.ui.common.ResourceContent
import com.tj.ipam.ui.common.ScreenHeaderWithBack
import com.tj.ipam.ui.common.SectionCard
import com.tj.ipam.ui.common.StatusChip
import com.tj.ipam.ui.common.inspectionStatusText
import com.tj.ipam.ui.common.rememberResource
import com.tj.ipam.util.formatDateTime
import kotlinx.coroutines.launch

@Composable
fun InspectionDetailScreen(api: ApiClient, taskId: String, onBack: () -> Unit) {
    var reloadKey by remember { mutableIntStateOf(0) }
    var message by remember { mutableStateOf<String?>(null) }
    val resource = rememberResource(taskId to reloadKey) { api.inspectionTask(taskId) }

    Column(modifier = Modifier.fillMaxSize()) {
        ScreenHeaderWithBack(title = "巡检任务", subtitle = "现场逐项判定并提交", onBack = onBack)
        if (!message.isNullOrBlank()) {
            Text(
                message.orEmpty(),
                color = MaterialTheme.colorScheme.error,
                fontSize = 12.5.sp,
                modifier = Modifier.padding(horizontal = 16.dp, vertical = 2.dp),
            )
        }
        ResourceContent(resource, Modifier.weight(1f)) { task ->
            InspectionTaskContent(
                task = task,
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
private fun InspectionTaskContent(
    task: InspectionTaskDto,
    api: ApiClient,
    onError: (String) -> Unit,
    onChanged: () -> Unit,
) {
    val scope = rememberCoroutineScope()
    var busy by remember(task.id) { mutableStateOf(false) }
    var showComplete by remember { mutableStateOf(false) }
    var showCancel by remember { mutableStateOf(false) }
    var summaryInput by remember(task.id) { mutableStateOf("") }
    var cancelReason by remember(task.id) { mutableStateOf("") }

    val results = remember(task.id, task.updatedAt) {
        mutableStateMapOf<String, String>().also { map ->
            task.items.forEach { item ->
                map[item.itemKey] = if (item.result == "PENDING") "" else item.result
            }
        }
    }
    val remarks = remember(task.id, task.updatedAt) {
        mutableStateMapOf<String, String>().also { map ->
            task.items.forEach { item -> map[item.itemKey] = item.remark.orEmpty() }
        }
    }
    val abnormalCount = task.items.count { results[it.itemKey] == "ABNORMAL" }
    val editable = task.status == "IN_PROGRESS"

    fun start() {
        if (busy) {
            return
        }
        busy = true
        scope.launch {
            try {
                api.startInspection(task.id)
                onChanged()
            } catch (error: Exception) {
                onError(error.message ?: "开始巡检失败")
            } finally {
                busy = false
            }
        }
    }

    fun cancel() {
        if (busy) {
            return
        }
        busy = true
        scope.launch {
            try {
                api.cancelInspection(task.id, cancelReason.takeIf { it.isNotBlank() })
                showCancel = false
                onChanged()
            } catch (error: Exception) {
                onError(error.message ?: "取消巡检失败")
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
            SectionCard(title = task.title, subtitle = task.code) {
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    StatusChip(task.status, inspectionStatusText(task.status))
                    task.result?.let { StatusChip(it) }
                }
                InfoRow("巡检计划", task.planName ?: "—")
                InfoRow("站点", task.siteName ?: "—")
                InfoRow("资产", listOfNotNull(task.assetNo, task.assetName).joinToString(" · ").ifBlank { "—" })
                InfoRow("处理人", task.assignee ?: "未指派")
                InfoRow("截止时间", formatDateTime(task.dueAt))
                InfoRow("开始时间", formatDateTime(task.startedAt))
                InfoRow("完成时间", formatDateTime(task.completedAt))
                if (!task.description.isNullOrBlank()) {
                    InfoRow("说明", task.description.orEmpty())
                }
            }
        }

        item {
            Text(
                "检查项（${task.items.size}）",
                fontWeight = FontWeight.SemiBold,
                fontSize = 15.sp,
            )
        }
        items(task.items) { item ->
            InspectionItemCard(
                item = item,
                selected = results[item.itemKey].orEmpty(),
                remark = remarks[item.itemKey].orEmpty(),
                editable = editable,
                onSelect = { results[item.itemKey] = it },
                onRemarkChange = { remarks[item.itemKey] = it },
            )
        }

        if (!task.summary.isNullOrBlank()) {
            item {
                SectionCard(title = "巡检结论") {
                    Text(task.summary.orEmpty(), fontSize = 13.sp)
                }
            }
        }
        if (!task.workOrderCode.isNullOrBlank()) {
            item {
                SectionCard(title = "关联工单", subtitle = "异常项已转运维工单") {
                    InfoRow("工单号", task.workOrderCode.orEmpty())
                }
            }
        }

        item {
            when (task.status) {
                "PLANNED" -> Button(
                    onClick = { start() },
                    enabled = !busy,
                    modifier = Modifier.fillMaxWidth(),
                ) { Text(if (busy) "处理中…" else "开始巡检") }

                "IN_PROGRESS" -> Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    Button(
                        onClick = { showComplete = true },
                        enabled = !busy,
                        modifier = Modifier.fillMaxWidth(),
                    ) { Text("提交巡检结果") }
                    OutlinedButton(
                        onClick = { showCancel = true },
                        enabled = !busy,
                        modifier = Modifier.fillMaxWidth(),
                    ) { Text("取消任务") }
                }
            }
        }
        item { Spacer(Modifier.height(8.dp)) }
    }

    if (showComplete) {
        AlertDialog(
            onDismissRequest = { showComplete = false },
            title = { Text("提交巡检结果") },
            text = {
                Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    Text(
                        if (abnormalCount > 0) "检测到 $abnormalCount 个异常项" else "当前未发现异常项",
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                        fontSize = 12.5.sp,
                    )
                    OutlinedTextField(
                        value = summaryInput,
                        onValueChange = { summaryInput = it },
                        modifier = Modifier.fillMaxWidth(),
                        label = { Text("巡检结论（可选）") },
                        minLines = 2,
                        maxLines = 4,
                    )
                    if (abnormalCount > 0) {
                        Text(
                            "提交后将自动为异常项创建运维工单",
                            color = MaterialTheme.colorScheme.error,
                            fontSize = 12.5.sp,
                        )
                    }
                }
            },
            confirmButton = {
                TextButton(
                    enabled = !busy,
                    onClick = {
                        val missing = task.items.filter {
                            it.required && results[it.itemKey].isNullOrBlank()
                        }
                        if (missing.isNotEmpty()) {
                            onError("还有必填检查项未判定：" + missing.joinToString("、") { it.label })
                            return@TextButton
                        }
                        val payload = InspectionCompleteRequest(
                            items = task.items.mapNotNull { item ->
                                val result = results[item.itemKey].orEmpty()
                                if (result.isBlank()) {
                                    null
                                } else {
                                    InspectionItemResultRequest(
                                        itemKey = item.itemKey,
                                        result = result,
                                        remark = remarks[item.itemKey]?.takeIf { it.isNotBlank() },
                                    )
                                }
                            },
                            summary = summaryInput.takeIf { it.isNotBlank() },
                            createWorkOrder = abnormalCount > 0,
                        )
                        showComplete = false
                        busy = true
                        scope.launch {
                            try {
                                api.completeInspection(task.id, payload)
                                onChanged()
                            } catch (error: Exception) {
                                onError(error.message ?: "提交巡检失败")
                            } finally {
                                busy = false
                            }
                        }
                    },
                ) { Text("提交") }
            },
            dismissButton = {
                TextButton(onClick = { showComplete = false }) { Text("取消") }
            },
        )
    }

    if (showCancel) {
        AlertDialog(
            onDismissRequest = { showCancel = false },
            title = { Text("取消巡检任务") },
            text = {
                Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    Text("取消后任务不可继续执行，请填写原因。", fontSize = 12.5.sp)
                    OutlinedTextField(
                        value = cancelReason,
                        onValueChange = { cancelReason = it },
                        modifier = Modifier.fillMaxWidth(),
                        label = { Text("取消原因") },
                        maxLines = 3,
                    )
                }
            },
            confirmButton = {
                TextButton(enabled = !busy, onClick = { cancel() }) { Text("确认取消") }
            },
            dismissButton = {
                TextButton(onClick = { showCancel = false }) { Text("返回") }
            },
        )
    }
}

@Composable
private fun InspectionItemCard(
    item: InspectionItemDto,
    selected: String,
    remark: String,
    editable: Boolean,
    onSelect: (String) -> Unit,
    onRemarkChange: (String) -> Unit,
) {
    Card(
        modifier = Modifier.fillMaxWidth(),
        shape = RoundedCornerShape(14.dp),
        colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surface),
    ) {
        Column(modifier = Modifier.padding(12.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Column(modifier = Modifier.weight(1f)) {
                    Text(item.label, fontSize = 14.sp, fontWeight = FontWeight.Medium)
                    Text(
                        (if (item.required) "必填" else "选填") + " · " + item.itemKey,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                        fontSize = 11.sp,
                    )
                }
                if (!editable && selected.isNotBlank()) {
                    StatusChip(selected)
                }
            }
            if (editable) {
                Row(
                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                    modifier = Modifier.padding(top = 8.dp),
                ) {
                    listOf("OK" to "正常", "ABNORMAL" to "异常", "SKIPPED" to "跳过").forEach { (value, label) ->
                        FilterChip(
                            selected = selected == value,
                            onClick = { onSelect(value) },
                            label = { Text(label, fontSize = 12.sp) },
                        )
                    }
                }
                if (selected == "ABNORMAL") {
                    OutlinedTextField(
                        value = remark,
                        onValueChange = onRemarkChange,
                        modifier = Modifier
                            .fillMaxWidth()
                            .padding(top = 6.dp),
                        label = { Text("异常说明（建议填写）", fontSize = 12.sp) },
                        maxLines = 3,
                    )
                }
            } else if (remark.isNotBlank()) {
                Text(
                    remark,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                    fontSize = 12.sp,
                    modifier = Modifier.padding(top = 4.dp),
                )
            }
        }
    }
}
