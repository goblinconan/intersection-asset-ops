package com.tj.ipam.util

import java.time.OffsetDateTime
import java.time.ZoneId
import java.time.format.DateTimeFormatter
import java.util.Locale

private val dateTimeFormatter: DateTimeFormatter =
    DateTimeFormatter.ofPattern("yyyy-MM-dd HH:mm", Locale.CHINA)

fun formatDateTime(value: String?): String {
    if (value.isNullOrBlank()) {
        return "—"
    }
    return runCatching {
        OffsetDateTime.parse(value)
            .atZoneSameInstant(ZoneId.systemDefault())
            .format(dateTimeFormatter)
    }.getOrElse { value }
}

fun formatNumber(value: Int?): String =
    if (value == null) "—" else String.format(Locale.CHINA, "%,d", value)

fun formatPercent(value: Double): String =
    String.format(Locale.CHINA, "%.1f%%", value * 100)

private val statusLabels = mapOf(
    "PLANNING" to "规划中",
    "PLANNED" to "待实施",
    "PENDING_NETWORK" to "待网络实施",
    "ACTIVE" to "已启用",
    "SUSPENDED" to "已暂停",
    "DISABLED" to "已停用",
    "AVAILABLE" to "可用",
    "IN_USE" to "使用中",
    "RESERVED" to "保留",
    "RELEASED" to "已释放",
    "ONLINE" to "在线",
    "OFFLINE" to "离线",
    "FAULT" to "故障",
    "RETIRED" to "已退役",
    "PRIMARY" to "主地址段",
    "SUB" to "Sub 扩容段",
    "IN_PROGRESS" to "进行中",
    "COMPLETED" to "已完成",
    "CANCELLED" to "已取消",
    "OPEN" to "待处理",
    "ASSIGNED" to "已指派",
    "PENDING_VERIFY" to "待验收",
    "CLOSED" to "已关闭",
    "NORMAL" to "正常",
    "ABNORMAL" to "异常",
    "PENDING" to "待判定",
    "OK" to "正常",
    "SKIPPED" to "跳过",
    "MAINTENANCE" to "维护",
    "SERVICE_REQUEST" to "服务请求",
    "INSPECTION" to "巡检",
    "LOW" to "低",
    "MEDIUM" to "中",
    "HIGH" to "高",
    "URGENT" to "紧急",
)

fun statusLabel(status: String): String = statusLabels[status] ?: status
