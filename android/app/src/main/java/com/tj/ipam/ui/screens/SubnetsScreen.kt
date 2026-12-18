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
import com.tj.ipam.ui.common.PagedList
import com.tj.ipam.ui.common.ScreenHeader
import com.tj.ipam.ui.common.SearchBar
import com.tj.ipam.ui.common.SubnetCard
import com.tj.ipam.ui.common.rememberPaged
import kotlinx.coroutines.launch

private const val PAGE_SIZE = 20

@Composable
fun SubnetsScreen(api: ApiClient, onOpen: (String) -> Unit) {
    var input by remember { mutableStateOf("") }
    var keyword by remember { mutableStateOf("") }
    val state = rememberPaged(keyword) { page -> api.subnets(keyword, page = page, pageSize = PAGE_SIZE) }
    val scope = rememberCoroutineScope()

    Column(modifier = Modifier.fillMaxSize()) {
        ScreenHeader("地址段", "CIDR、网关与容量使用情况")
        SearchBar(
            value = input,
            placeholder = "CIDR 或地址段编号",
            onValueChange = { input = it },
            onSearch = { keyword = input.trim() },
        )
        PagedList(
            state = state,
            onLoadMore = {
                scope.launch {
                    state.loadMore { page -> api.subnets(keyword, page = page, pageSize = PAGE_SIZE) }
                }
            },
            onRetry = {
                scope.launch {
                    state.refresh { page -> api.subnets(keyword, page = page, pageSize = PAGE_SIZE) }
                }
            },
            emptyTitle = "没有匹配的地址段",
            modifier = Modifier
                .fillMaxWidth()
                .weight(1f)
                .padding(horizontal = 16.dp, vertical = 8.dp),
        ) { item ->
            SubnetCard(item, onClick = { onOpen(item.id) })
        }
    }
}
