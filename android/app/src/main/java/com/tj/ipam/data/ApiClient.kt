package com.tj.ipam.data

import io.ktor.client.HttpClient
import io.ktor.client.call.body
import io.ktor.client.engine.HttpClientEngine
import io.ktor.client.engine.okhttp.OkHttp
import io.ktor.client.plugins.HttpTimeout
import io.ktor.client.plugins.contentnegotiation.ContentNegotiation
import io.ktor.client.request.header
import io.ktor.client.request.parameter
import io.ktor.client.request.request
import io.ktor.client.request.setBody
import io.ktor.client.statement.HttpResponse
import io.ktor.client.statement.bodyAsText
import io.ktor.http.ContentType
import io.ktor.http.HttpHeaders
import io.ktor.http.HttpMethod
import io.ktor.http.HttpStatusCode
import io.ktor.http.contentType
import io.ktor.http.isSuccess
import io.ktor.serialization.kotlinx.json.json
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive

/** 统一业务异常：与后端 {error:{code,message,details}} 结构一一对应。 */
class ApiException(
    val code: String,
    override val message: String,
    val status: Int,
    val details: String? = null,
) : Exception(message)

/** 令牌提供者：由 AuthManager 实现，负责返回可用访问令牌（必要时刷新）。 */
interface TokenProvider {
    suspend fun accessToken(): String
}

/**
 * 只读查询 API 客户端。
 *
 * - 所有请求携带 Bearer 令牌；
 * - 401 时重新取一次令牌（AppAuth 会按需刷新）后重试一次；
 * - 非 2xx 统一解析后端错误结构并抛出 [ApiException]。
 */
class ApiClient(
    private val baseUrl: String,
    private val tokens: TokenProvider,
    engine: HttpClientEngine = OkHttp.create(),
) {
    private val json = Json {
        ignoreUnknownKeys = true
        explicitNulls = false
        encodeDefaults = false
    }

    private val client = HttpClient(engine) {
        expectSuccess = false
        install(ContentNegotiation) { json(json) }
        install(HttpTimeout) {
            requestTimeoutMillis = 15_000
            connectTimeoutMillis = 10_000
        }
    }

    private fun url(path: String): String = baseUrl.trimEnd('/') + "/" + path.trimStart('/')

    private suspend fun request(
        method: HttpMethod,
        path: String,
        params: Map<String, String> = emptyMap(),
        retried: Boolean = false,
    ): HttpResponse {
        val token = tokens.accessToken()
        val response = client.request(url(path)) {
            this.method = method
            header(HttpHeaders.Authorization, "Bearer $token")
            header(HttpHeaders.Accept, "application/json")
            params.forEach { (key, value) -> parameter(key, value) }
        }
        if (response.status == HttpStatusCode.Unauthorized && !retried) {
            return request(method, path, params, retried = true)
        }
        if (!response.status.isSuccess()) {
            throw response.toApiException()
        }
        return response
    }

    /** 提交 JSON 请求体；401 时刷新令牌重试一次，非 2xx 统一抛出 [ApiException]。 */
    private suspend inline fun <reified B> send(
        method: HttpMethod,
        path: String,
        body: B,
    ): HttpResponse {
        var lastResponse: HttpResponse? = null
        for (attempt in 0..1) {
            val token = tokens.accessToken()
            val response = client.request(url(path)) {
                this.method = method
                header(HttpHeaders.Authorization, "Bearer $token")
                header(HttpHeaders.Accept, "application/json")
                contentType(ContentType.Application.Json)
                setBody(body)
            }
            lastResponse = response
            if (response.status == HttpStatusCode.Unauthorized && attempt == 0) {
                continue
            }
            if (!response.status.isSuccess()) {
                throw response.toApiException()
            }
            return response
        }
        throw lastResponse?.toApiException()
            ?: ApiException("UNAUTHORIZED", "登录状态已失效，请重新登录", 401)
    }

    private suspend inline fun <reified T> get(path: String, params: Map<String, String> = emptyMap()): T {
        val response = request(HttpMethod.Get, path, params)
        return response.body()
    }

    private suspend fun HttpResponse.toApiException(): ApiException {
        val raw = runCatching { bodyAsText() }.getOrDefault("")
        val error = runCatching {
            json.parseToJsonElement(raw).jsonObject["error"]?.jsonObject
        }.getOrNull()
        return ApiException(
            code = error?.get("code")?.jsonPrimitive?.contentOrNull ?: "HTTP_${status.value}",
            message = error?.get("message")?.jsonPrimitive?.contentOrNull
                ?: "请求失败（HTTP ${status.value}）",
            status = status.value,
            details = error?.get("details")?.toString(),
        )
    }

    suspend fun me(): UserProfileDto = get("/auth/me")

    suspend fun dashboard(): DashboardDto = get("/dashboard/summary")

    suspend fun intersections(
        keyword: String? = null,
        page: Int = 1,
        pageSize: Int = 20,
    ): PageDto<IntersectionDto> = get(
        "/intersections",
        buildMap {
            keyword?.takeIf { it.isNotBlank() }?.let { put("keyword", it) }
            put("page", page.toString())
            put("page_size", pageSize.toString())
        },
    )

    suspend fun intersection(id: String): IntersectionDto = get("/intersections/$id")

    suspend fun subnets(
        keyword: String? = null,
        intersectionId: String? = null,
        page: Int = 1,
        pageSize: Int = 20,
    ): PageDto<SubnetDto> = get(
        "/subnets",
        buildMap {
            keyword?.takeIf { it.isNotBlank() }?.let { put("keyword", it) }
            intersectionId?.let { put("intersection_id", it) }
            put("page", page.toString())
            put("page_size", pageSize.toString())
        },
    )

    suspend fun subnet(id: String): SubnetDto = get("/subnets/$id")

    suspend fun devices(
        keyword: String? = null,
        intersectionId: String? = null,
        page: Int = 1,
        pageSize: Int = 20,
    ): PageDto<DeviceDto> = get(
        "/devices",
        buildMap {
            keyword?.takeIf { it.isNotBlank() }?.let { put("keyword", it) }
            intersectionId?.let { put("intersection_id", it) }
            put("page", page.toString())
            put("page_size", pageSize.toString())
        },
    )

    suspend fun device(id: String): DeviceDto = get("/devices/$id")

    suspend fun search(query: String, limit: Int = 20): SearchDto = get(
        "/search",
        mapOf("q" to query, "limit" to limit.toString()),
    )

    // P6 现场巡检与工单处理

    suspend fun inspectionTasks(
        status: String? = null,
        mine: Boolean = false,
        page: Int = 1,
        pageSize: Int = 20,
    ): PageDto<InspectionTaskDto> = get(
        "/inspection/tasks",
        buildMap {
            status?.takeIf { it.isNotBlank() }?.let { put("status", it) }
            if (mine) put("mine", "true")
            put("page", page.toString())
            put("page_size", pageSize.toString())
        },
    )

    suspend fun inspectionTask(id: String): InspectionTaskDto = get("/inspection/tasks/$id")

    suspend fun startInspection(id: String, assignee: String? = null): InspectionTaskDto {
        val response = send(
            HttpMethod.Post,
            "/inspection/tasks/$id/start",
            InspectionStartRequest(assignee),
        )
        return response.body()
    }

    suspend fun completeInspection(id: String, request: InspectionCompleteRequest): InspectionTaskDto {
        val response = send(HttpMethod.Post, "/inspection/tasks/$id/complete", request)
        return response.body()
    }

    suspend fun cancelInspection(id: String, reason: String? = null): InspectionTaskDto {
        val response = send(
            HttpMethod.Post,
            "/inspection/tasks/$id/cancel",
            InspectionCancelRequest(reason),
        )
        return response.body()
    }

    suspend fun workOrders(
        status: String? = null,
        keyword: String? = null,
        page: Int = 1,
        pageSize: Int = 20,
    ): PageDto<WorkOrderDto> = get(
        "/work-orders",
        buildMap {
            status?.takeIf { it.isNotBlank() }?.let { put("status", it) }
            keyword?.takeIf { it.isNotBlank() }?.let { put("keyword", it) }
            put("page", page.toString())
            put("page_size", pageSize.toString())
        },
    )

    suspend fun workOrder(id: String): WorkOrderDto = get("/work-orders/$id")

    suspend fun transitionWorkOrder(
        id: String,
        request: WorkOrderTransitionRequest,
    ): WorkOrderDto {
        val response = send(HttpMethod.Post, "/work-orders/$id/transitions", request)
        return response.body()
    }
}
