package com.tj.ipam.ui.screens

import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import com.tj.ipam.data.ApiClient
import com.tj.ipam.ui.common.DeviceCard
import com.tj.ipam.ui.common.PagedList
import com.tj.ipam.ui.common.ScreenHeader
import com.tj.ipam.ui.common.SearchBar
import com.tj.ipam.ui.common.rememberPaged
import kotlinx.coroutines.launch

private const val PAGE_SIZE = 20

@Composable
fun DevicesScreen(api: ApiClient, onOpen: (String) -> Unit) {
    var input by remember { mutableStateOf("") }
    var keyword by remember { mutableStateOf("") }
    val state = rememberPaged(keyword) { page -> api.devices(keyword, page = page, pageSize = PAGE_SIZE) }
    val scope = rememberCoroutineScope()

    Column(modifier = Modifier.fillMaxSize()) {
        ScreenHeader("设备", "设备台账、所属路口与当前在用地址")
        SearchBar(
            value = input,
            placeholder = "设备编号或名称",
            onValueChange = { input = it },
            onSearch = { keyword = input.trim() },
        )
        PagedList(
            state = state,
            onLoadMore = {
                scope.launch {
                    state.loadMore { page -> api.devices(keyword, page = page, pageSize = PAGE_SIZE) }
                }
            },
            onRetry = {
                scope.launch {
                    state.refresh { page -> api.devices(keyword, page = page, pageSize = PAGE_SIZE) }
                }
            },
            emptyTitle = "没有匹配的设备",
            modifier = Modifier
                .fillMaxWidth()
                .weight(1f)
                .padding(horizontal = 16.dp, vertical = 8.dp),
        ) { item ->
            DeviceCard(item, onClick = { onOpen(item.id) })
        }
    }
}
