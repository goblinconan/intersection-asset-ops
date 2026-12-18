package com.tj.ipam.ui.common

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.Stable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.tj.ipam.data.PageDto
import com.tj.ipam.util.statusLabel

sealed interface LoadState<out T> {
    data object Loading : LoadState<Nothing>
    data class Ready<T>(val data: T) : LoadState<T>
    data class Failed(val message: String) : LoadState<Nothing>
}

@Stable
class ResourceState<T> {
    var state by mutableStateOf<LoadState<T>>(LoadState.Loading)
        internal set
    internal var attempt by mutableIntStateOf(0)

    fun reload() {
        attempt++
    }

    internal suspend fun fetch(load: suspend () -> T) {
        state = LoadState.Loading
        state = try {
            LoadState.Ready(load())
        } catch (error: Exception) {
            LoadState.Failed(error.message ?: "加载失败")
        }
    }
}

@Composable
fun <T> rememberResource(key: Any?, load: suspend () -> T): ResourceState<T> {
    val state = remember(key) { ResourceState<T>() }
    LaunchedEffect(state, state.attempt) {
        state.fetch(load)
    }
    return state
}

@Composable
fun <T> ResourceContent(
    state: ResourceState<T>,
    modifier: Modifier = Modifier.fillMaxSize(),
    content: @Composable (T) -> Unit,
) {
    when (val current = state.state) {
        LoadState.Loading -> LoadingView(modifier)
        is LoadState.Failed -> ErrorView(current.message, state::reload, modifier)
        is LoadState.Ready -> content(current.data)
    }
}

@Stable
class PagedState<T> {
    var items by mutableStateOf<List<T>>(emptyList())
        private set
    var total by mutableIntStateOf(0)
        private set
    var page by mutableIntStateOf(0)
        private set
    var pages by mutableIntStateOf(1)
        private set
    var loading by mutableStateOf(false)
        private set
    var error by mutableStateOf<String?>(null)
        private set

    val hasMore: Boolean
        get() = page < pages

    suspend fun refresh(fetch: suspend (Int) -> PageDto<T>) {
        loading = true
        error = null
        try {
            val result = fetch(1)
            items = result.items
            total = result.total
            page = result.page
            pages = result.pages
        } catch (failure: Exception) {
            error = failure.message ?: "加载失败"
        } finally {
            loading = false
        }
    }

    suspend fun loadMore(fetch: suspend (Int) -> PageDto<T>) {
        if (loading || !hasMore) {
            return
        }
        loading = true
        error = null
        try {
            val result = fetch(page + 1)
            items = items + result.items
            total = result.total
            page = result.page
            pages = result.pages
        } catch (failure: Exception) {
            error = failure.message ?: "加载失败"
        } finally {
            loading = false
        }
    }
}

@Composable
fun <T> rememberPaged(key: Any?, fetch: suspend (Int) -> PageDto<T>): PagedState<T> {
    val state = remember(key) { PagedState<T>() }
    LaunchedEffect(state) {
        state.refresh(fetch)
    }
    return state
}

@Composable
fun <T> PagedList(
    state: PagedState<T>,
    onLoadMore: () -> Unit,
    onRetry: () -> Unit,
    emptyTitle: String,
    modifier: Modifier = Modifier,
    itemContent: @Composable (T) -> Unit,
) {
    when {
        state.items.isEmpty() && state.loading -> LoadingView(modifier)
        state.items.isEmpty() && state.error != null ->
            ErrorView(state.error ?: "加载失败", onRetry, modifier)
        state.items.isEmpty() -> EmptyView(emptyTitle, modifier)
        else -> LazyColumn(
            modifier = modifier,
            verticalArrangement = Arrangement.spacedBy(10.dp),
        ) {
            items(state.items) { item ->
                itemContent(item)
            }
            item {
                Column(
                    modifier = Modifier
                        .fillMaxWidth()
                        .padding(vertical = 12.dp),
                    horizontalAlignment = Alignment.CenterHorizontally,
                ) {
                    when {
                        state.loading -> CircularProgressIndicator(modifier = Modifier.height(24.dp))
                        state.error != null -> TextButton(onClick = onRetry) {
                            Text("加载失败，点击重试")
                        }
                        state.hasMore -> Button(onClick = onLoadMore) {
                            Text("加载更多（共 ${state.total} 条）")
                        }
                        else -> Text(
                            "已加载全部 ${state.total} 条",
                            color = MaterialTheme.colorScheme.onSurfaceVariant,
                            fontSize = 12.sp,
                        )
                    }
                }
            }
        }
    }
}

@Composable
fun LoadingView(modifier: Modifier = Modifier) {
    Column(
        modifier = modifier.fillMaxSize(),
        verticalArrangement = Arrangement.Center,
        horizontalAlignment = Alignment.CenterHorizontally,
    ) {
        CircularProgressIndicator()
        Spacer(Modifier.height(10.dp))
        Text("加载中…", color = MaterialTheme.colorScheme.onSurfaceVariant, fontSize = 13.sp)
    }
}

@Composable
fun ErrorView(message: String, onRetry: () -> Unit, modifier: Modifier = Modifier) {
    Column(
        modifier = modifier
            .fillMaxSize()
            .padding(24.dp),
        verticalArrangement = Arrangement.Center,
        horizontalAlignment = Alignment.CenterHorizontally,
    ) {
        Text("加载失败", fontWeight = FontWeight.SemiBold)
        Spacer(Modifier.height(6.dp))
        Text(
            message,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
            fontSize = 13.sp,
            textAlign = TextAlign.Center,
        )
        Spacer(Modifier.height(12.dp))
        Button(onClick = onRetry) { Text("重试") }
    }
}

@Composable
fun EmptyView(title: String, modifier: Modifier = Modifier) {
    Column(
        modifier = modifier
            .fillMaxSize()
            .padding(24.dp),
        verticalArrangement = Arrangement.Center,
        horizontalAlignment = Alignment.CenterHorizontally,
    ) {
        Text(title, color = MaterialTheme.colorScheme.onSurfaceVariant, fontSize = 13.sp)
    }
}

@Composable
fun ScreenHeader(title: String, subtitle: String? = null, trailing: @Composable (() -> Unit)? = null) {
    Row(
        modifier = Modifier
            .fillMaxWidth()
            .padding(start = 16.dp, end = 16.dp, top = 14.dp, bottom = 10.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Column(modifier = Modifier.weight(1f)) {
            Text(title, fontSize = 21.sp, fontWeight = FontWeight.Bold)
            if (!subtitle.isNullOrBlank()) {
                Text(subtitle, color = MaterialTheme.colorScheme.onSurfaceVariant, fontSize = 12.sp)
            }
        }
        trailing?.invoke()
    }
}

@Composable
fun ScreenHeaderWithBack(
    title: String,
    subtitle: String? = null,
    onBack: () -> Unit,
    trailing: @Composable (() -> Unit)? = null,
) {
    Row(
        modifier = Modifier
            .fillMaxWidth()
            .padding(start = 6.dp, end = 16.dp, top = 10.dp, bottom = 8.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        androidx.compose.material3.IconButton(onClick = onBack) {
            androidx.compose.material3.Icon(
                Icons.AutoMirrored.Filled.ArrowBack,
                contentDescription = "返回",
            )
        }
        Column(modifier = Modifier.weight(1f)) {
            Text(title, fontSize = 18.sp, fontWeight = FontWeight.Bold, maxLines = 1)
            if (!subtitle.isNullOrBlank()) {
                Text(subtitle, color = MaterialTheme.colorScheme.onSurfaceVariant, fontSize = 12.sp)
            }
        }
        trailing?.invoke()
    }
}

@Composable
fun SectionCard(
    title: String,
    subtitle: String? = null,
    modifier: Modifier = Modifier,
    content: @Composable () -> Unit,
) {
    Card(
        modifier = modifier.fillMaxWidth(),
        shape = RoundedCornerShape(14.dp),
        colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surface),
    ) {
        Column(modifier = Modifier.padding(14.dp)) {
            Text(title, fontWeight = FontWeight.SemiBold, fontSize = 15.sp)
            if (!subtitle.isNullOrBlank()) {
                Text(
                    subtitle,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                    fontSize = 12.sp,
                )
            }
            Spacer(Modifier.height(10.dp))
            content()
        }
    }
}

@Composable
fun InfoRow(label: String, value: String) {
    Row(
        modifier = Modifier
            .fillMaxWidth()
            .padding(vertical = 4.dp),
        horizontalArrangement = Arrangement.SpaceBetween,
        verticalAlignment = Alignment.Top,
    ) {
        Text(
            label,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
            fontSize = 12.5.sp,
            modifier = Modifier.weight(1f),
        )
        Text(
            value,
            fontSize = 13.sp,
            textAlign = TextAlign.End,
            modifier = Modifier.weight(1.6f),
        )
    }
}

private fun statusColor(status: String): Color = when (status) {
    "ACTIVE", "ONLINE", "SUCCESS", "IN_USE", "COMPLETED", "CLOSED", "NORMAL", "OK" -> Color(0xFF067647)
    "PLANNED", "PENDING_NETWORK", "PLANNING", "READY", "OPEN", "ASSIGNED", "IN_PROGRESS",
    "PENDING_VERIFY", "PENDING", "HIGH" -> Color(0xFFB54708)
    "FAULT", "FAILED", "ERROR", "ABNORMAL", "URGENT" -> Color(0xFFB42318)
    "RESERVED", "AVAILABLE", "MEDIUM" -> Color(0xFF3538CD)
    "CANCELLED", "SKIPPED", "LOW" -> Color(0xFF667085)
    else -> Color(0xFF667085)
}

@Composable
fun StatusChip(status: String, label: String? = null) {
    val color = statusColor(status)
    Surface(
        color = color.copy(alpha = 0.12f),
        shape = RoundedCornerShape(999.dp),
    ) {
        Text(
            label ?: statusLabel(status),
            color = color,
            fontSize = 11.sp,
            fontWeight = FontWeight.Medium,
            modifier = Modifier.padding(horizontal = 8.dp, vertical = 3.dp),
        )
    }
}

/** 巡检任务状态文案：PLANNED 在巡检语境下表示待开始。 */
fun inspectionStatusText(status: String): String =
    if (status == "PLANNED") "待开始" else statusLabel(status)

@Composable
fun SearchBar(
    value: String,
    placeholder: String,
    onValueChange: (String) -> Unit,
    onSearch: () -> Unit,
) {
    Row(
        modifier = Modifier
            .fillMaxWidth()
            .padding(horizontal = 16.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        androidx.compose.material3.OutlinedTextField(
            value = value,
            onValueChange = onValueChange,
            modifier = Modifier.weight(1f),
            singleLine = true,
            placeholder = { Text(placeholder, fontSize = 13.sp) },
            textStyle = MaterialTheme.typography.bodyMedium,
        )
        TextButton(onClick = onSearch) {
            Text("查询")
        }
    }
}
