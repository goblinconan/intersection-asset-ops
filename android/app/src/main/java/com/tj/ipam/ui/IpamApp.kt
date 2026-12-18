package com.tj.ipam.ui

import android.app.Activity
import androidx.compose.foundation.layout.padding
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.outlined.Assignment
import androidx.compose.material.icons.automirrored.outlined.FactCheck
import androidx.compose.material.icons.outlined.Devices
import androidx.compose.material.icons.outlined.Home
import androidx.compose.material.icons.outlined.Place
import androidx.compose.material.icons.outlined.Search
import androidx.compose.material3.Icon
import androidx.compose.material3.NavigationBar
import androidx.compose.material3.NavigationBarItem
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.sp
import androidx.navigation.NavGraph.Companion.findStartDestination
import androidx.navigation.compose.NavHost
import androidx.navigation.compose.composable
import androidx.navigation.compose.currentBackStackEntryAsState
import androidx.navigation.compose.rememberNavController
import com.tj.ipam.AppContainer
import com.tj.ipam.ui.screens.DashboardScreen
import com.tj.ipam.ui.screens.DeviceDetailScreen
import com.tj.ipam.ui.screens.DevicesScreen
import com.tj.ipam.ui.screens.InspectionDetailScreen
import com.tj.ipam.ui.screens.InspectionsScreen
import com.tj.ipam.ui.screens.IntersectionDetailScreen
import com.tj.ipam.ui.screens.IntersectionsScreen
import com.tj.ipam.ui.screens.LoginScreen
import com.tj.ipam.ui.screens.SearchScreen
import com.tj.ipam.ui.screens.SubnetDetailScreen
import com.tj.ipam.ui.screens.SubnetsScreen
import com.tj.ipam.ui.screens.WorkOrderDetailScreen
import com.tj.ipam.ui.screens.WorkOrdersScreen

private data class Tab(val route: String, val label: String, val icon: ImageVector)

private val tabs = listOf(
    Tab("dashboard", "总览", Icons.Outlined.Home),
    Tab("inspections", "巡检", Icons.AutoMirrored.Outlined.FactCheck),
    Tab("work-orders", "工单", Icons.AutoMirrored.Outlined.Assignment),
    Tab("intersections", "路口", Icons.Outlined.Place),
    Tab("devices", "设备", Icons.Outlined.Devices),
    Tab("search", "搜索", Icons.Outlined.Search),
)

@Composable
fun IpamApp(container: AppContainer) {
    val authState by container.auth.authState.collectAsState()
    val loginError by container.auth.loginError.collectAsState()
    val context = LocalContext.current

    if (authState == null) {
        LoginScreen(
            issuer = container.issuer,
            error = loginError,
            onLogin = { (context as? Activity)?.let(container.auth::authorize) },
        )
        return
    }

    val navController = rememberNavController()
    Scaffold(
        bottomBar = {
            val backStack by navController.currentBackStackEntryAsState()
            val current = backStack?.destination?.route
            NavigationBar {
                tabs.forEach { tab ->
                    NavigationBarItem(
                        selected = current?.startsWith(tab.route) == true,
                        onClick = {
                            navController.navigate(tab.route) {
                                popUpTo(navController.graph.findStartDestination().id) { saveState = true }
                                launchSingleTop = true
                                restoreState = true
                            }
                        },
                        icon = { Icon(tab.icon, contentDescription = tab.label) },
                        label = { Text(tab.label, fontSize = 11.sp) },
                    )
                }
            }
        },
    ) { padding ->
        NavHost(
            navController = navController,
            startDestination = "dashboard",
            modifier = Modifier.padding(padding),
        ) {
            composable("dashboard") {
                DashboardScreen(
                    api = container.api,
                    onLogout = container.auth::logout,
                    onOpenSubnet = { navController.navigate("subnets/$it") },
                )
            }
            composable("intersections") {
                IntersectionsScreen(
                    api = container.api,
                    onOpen = { navController.navigate("intersections/$it") },
                )
            }
            composable("intersections/{id}") { entry ->
                IntersectionDetailScreen(
                    api = container.api,
                    intersectionId = entry.arguments?.getString("id").orEmpty(),
                    onBack = { navController.popBackStack() },
                    onOpenSubnet = { navController.navigate("subnets/$it") },
                    onOpenDevice = { navController.navigate("devices/$it") },
                )
            }
            composable("subnets") {
                SubnetsScreen(
                    api = container.api,
                    onOpen = { navController.navigate("subnets/$it") },
                )
            }
            composable("subnets/{id}") { entry ->
                SubnetDetailScreen(
                    api = container.api,
                    subnetId = entry.arguments?.getString("id").orEmpty(),
                    onBack = { navController.popBackStack() },
                )
            }
            composable("devices") {
                DevicesScreen(
                    api = container.api,
                    onOpen = { navController.navigate("devices/$it") },
                )
            }
            composable("devices/{id}") { entry ->
                DeviceDetailScreen(
                    api = container.api,
                    deviceId = entry.arguments?.getString("id").orEmpty(),
                    onBack = { navController.popBackStack() },
                )
            }
            composable("search") {
                SearchScreen(
                    api = container.api,
                    onOpenIntersection = { navController.navigate("intersections/$it") },
                    onOpenSubnet = { navController.navigate("subnets/$it") },
                    onOpenDevice = { navController.navigate("devices/$it") },
                )
            }
            composable("inspections") {
                InspectionsScreen(
                    api = container.api,
                    onOpen = { navController.navigate("inspections/$it") },
                )
            }
            composable("inspections/{id}") { entry ->
                InspectionDetailScreen(
                    api = container.api,
                    taskId = entry.arguments?.getString("id").orEmpty(),
                    onBack = { navController.popBackStack() },
                )
            }
            composable("work-orders") {
                WorkOrdersScreen(
                    api = container.api,
                    onOpen = { navController.navigate("work-orders/$it") },
                )
            }
            composable("work-orders/{id}") { entry ->
                WorkOrderDetailScreen(
                    api = container.api,
                    orderId = entry.arguments?.getString("id").orEmpty(),
                    onBack = { navController.popBackStack() },
                )
            }
        }
    }
}
