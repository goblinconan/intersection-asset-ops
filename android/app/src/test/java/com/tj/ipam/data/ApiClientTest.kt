package com.tj.ipam.data

import io.ktor.client.engine.mock.MockEngine
import io.ktor.client.engine.mock.respond
import io.ktor.client.engine.mock.toByteArray
import io.ktor.http.HttpHeaders
import io.ktor.http.HttpMethod
import io.ktor.http.HttpStatusCode
import io.ktor.http.headersOf
import kotlinx.coroutines.test.runTest
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

class ApiClientTest {

    private val tokens = object : TokenProvider {
        override suspend fun accessToken(): String = "test-token"
    }

    private fun jsonHeaders() = headersOf(HttpHeaders.ContentType, "application/json")

    @Test
    fun `dashboard parses counts and sends bearer token`() = runTest {
        val engine = MockEngine { request ->
            assertEquals("/api/v1/dashboard/summary", request.url.encodedPath)
            assertEquals("Bearer test-token", request.headers[HttpHeaders.Authorization])
            respond(
                """
                {
                  "intersections": {"total": 3, "by_status": {"ACTIVE": 2, "PLANNED": 1}},
                  "networks": {"total": 2, "by_status": {}},
                  "subnets": {"total": 5, "by_status": {"ACTIVE": 4}, "by_type": {"PRIMARY": 5}},
                  "devices": {"total": 8, "by_status": {}},
                  "vlans": {"total": 2, "by_status": {}},
                  "pools": {
                    "total": 1,
                    "by_status": {},
                    "top_usage": [
                      {"id": "p1", "code": "POOL-A", "cidr": "10.10.0.0/16", "total_capacity": 65534, "used_addresses": 128, "utilization": 0.25}
                    ]
                  },
                  "recent_subnets": [
                    {"id": "s1", "cidr": "10.10.0.0/25", "subnet_type": "PRIMARY", "status": "ACTIVE", "intersection": {"id": "i1", "code": "TJ-1", "name": "一号路口"}}
                  ]
                }
                """.trimIndent(),
                HttpStatusCode.OK,
                jsonHeaders(),
            )
        }
        val api = ApiClient("http://localhost/api/v1", tokens, engine)

        val dashboard = api.dashboard()

        assertEquals(3, dashboard.intersections.total)
        assertEquals(2, dashboard.intersections.byStatus["ACTIVE"])
        assertEquals(5, dashboard.subnets.total)
        assertEquals("POOL-A", dashboard.pools.topUsage.first().code)
        assertEquals("TJ-1", dashboard.recentSubnets.first().intersection?.code)
    }

    @Test
    fun `paged list decodes snake case fields`() = runTest {
        val engine = MockEngine {
            respond(
                """
                {
                  "items": [
                    {"id": "s1", "cidr": "10.10.1.0/28", "subnet_code": "TJ-1/VLAN120/PRIMARY",
                     "allocated_count": 3, "reserved_count": 1, "remaining_capacity": 10,
                     "vlan": {"id": "v1", "vlan_id": 120, "vlan_name": "VLAN120", "status": "IN_USE"}}
                  ],
                  "total": 1, "page": 1, "page_size": 20, "pages": 1
                }
                """.trimIndent(),
                HttpStatusCode.OK,
                jsonHeaders(),
            )
        }
        val api = ApiClient("http://localhost/api/v1", tokens, engine)

        val page = api.subnets(keyword = "10.10", page = 1, pageSize = 20)

        assertEquals(1, page.total)
        assertEquals(120, page.items.first().vlan?.vlanId)
        assertEquals(10, page.items.first().remainingCapacity)
    }

    @Test
    fun `error body maps to ApiException`() = runTest {
        val engine = MockEngine {
            respond(
                """
                {"error": {"code": "FORBIDDEN", "message": "当前账号无权执行该操作",
                 "details": {"required_roles": ["SUPER_ADMIN", "OPS"]}, "request_id": "req-1"}}
                """.trimIndent(),
                HttpStatusCode.Forbidden,
                jsonHeaders(),
            )
        }
        val api = ApiClient("http://localhost/api/v1", tokens, engine)

        val failure = runCatching { api.devices() }.exceptionOrNull()

        assertTrue(failure is ApiException)
        val apiError = failure as ApiException
        assertEquals("FORBIDDEN", apiError.code)
        assertEquals(403, apiError.status)
        assertEquals("当前账号无权执行该操作", apiError.message)
        assertTrue(apiError.details.orEmpty().contains("SUPER_ADMIN"))
    }

    @Test
    fun `unauthorized retries once with fresh token`() = runTest {
        var calls = 0
        val engine = MockEngine {
            calls += 1
            if (calls == 1) {
                respond(
                    """{"error": {"code": "UNAUTHORIZED", "message": "令牌过期"}}""",
                    HttpStatusCode.Unauthorized,
                    jsonHeaders(),
                )
            } else {
                respond(
                    """{"subject": "u1", "username": "ops", "display_name": "运维", "roles": ["OPS"]}""",
                    HttpStatusCode.OK,
                    jsonHeaders(),
                )
            }
        }
        val api = ApiClient("http://localhost/api/v1", tokens, engine)

        val profile = api.me()

        assertEquals(2, calls)
        assertEquals("ops", profile.username)
        assertEquals(listOf("OPS"), profile.roles)
    }

    @Test
    fun `complete inspection posts results and parses work order`() = runTest {
        var requestBody = ""
        val engine = MockEngine { request ->
            assertEquals(HttpMethod.Post, request.method)
            assertEquals("/api/v1/inspection/tasks/t1/complete", request.url.encodedPath)
            requestBody = request.body.toByteArray().decodeToString()
            respond(
                """
                {
                  "id": "t1", "code": "INS-20261218-ABC", "title": "月度巡检",
                  "status": "COMPLETED", "result": "ABNORMAL",
                  "work_order_id": "w1", "work_order_code": "WO-1", "items": []
                }
                """.trimIndent(),
                HttpStatusCode.OK,
                jsonHeaders(),
            )
        }
        val api = ApiClient("http://localhost/api/v1", tokens, engine)

        val task = api.completeInspection(
            "t1",
            InspectionCompleteRequest(
                items = listOf(
                    InspectionItemResultRequest(
                        itemKey = "POWER",
                        result = "ABNORMAL",
                        remark = "UPS 电池告警",
                    ),
                ),
                summary = "发现供电异常",
                createWorkOrder = true,
            ),
        )

        assertEquals("COMPLETED", task.status)
        assertEquals("ABNORMAL", task.result)
        assertEquals("WO-1", task.workOrderCode)
        assertTrue(requestBody.contains("\"item_key\":\"POWER\""))
        assertTrue(requestBody.contains("\"result\":\"ABNORMAL\""))
        assertTrue(requestBody.contains("\"create_work_order\":true"))
    }

    @Test
    fun `work order transition posts status and resolution`() = runTest {
        var requestBody = ""
        val engine = MockEngine { request ->
            assertEquals(HttpMethod.Post, request.method)
            assertEquals("/api/v1/work-orders/w1/transitions", request.url.encodedPath)
            requestBody = request.body.toByteArray().decodeToString()
            respond(
                """
                {"id": "w1", "code": "WO-1", "title": "修复交换机",
                 "priority": "HIGH", "status": "CLOSED", "resolution": "已更换电源"}
                """.trimIndent(),
                HttpStatusCode.OK,
                jsonHeaders(),
            )
        }
        val api = ApiClient("http://localhost/api/v1", tokens, engine)

        val order = api.transitionWorkOrder(
            "w1",
            WorkOrderTransitionRequest(status = "CLOSED", resolution = "已更换电源"),
        )

        assertEquals("CLOSED", order.status)
        assertEquals("已更换电源", order.resolution)
        assertTrue(requestBody.contains("\"status\":\"CLOSED\""))
        assertTrue(requestBody.contains("\"resolution\":\"已更换电源\""))
    }
}
