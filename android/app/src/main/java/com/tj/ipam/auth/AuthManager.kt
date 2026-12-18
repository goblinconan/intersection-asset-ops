package com.tj.ipam.auth

import android.app.Activity
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import android.net.Uri
import com.tj.ipam.BuildConfig
import com.tj.ipam.data.ApiException
import com.tj.ipam.data.TokenProvider
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.suspendCancellableCoroutine
import net.openid.appauth.AppAuthConfiguration
import net.openid.appauth.AuthorizationException
import net.openid.appauth.AuthorizationRequest
import net.openid.appauth.AuthorizationResponse
import net.openid.appauth.AuthorizationService
import net.openid.appauth.AuthorizationServiceConfiguration
import net.openid.appauth.ResponseTypeValues
import net.openid.appauth.connectivity.ConnectionBuilder
import java.net.HttpURLConnection
import java.net.URL
import kotlin.coroutines.resume
import kotlin.coroutines.resumeWithException

/**
 * Keycloak OIDC 登录（授权码 + PKCE）。
 *
 * 访问令牌保存在应用私有 SharedPreferences 中，接口调用前通过
 * [performActionWithFreshTokens] 自动刷新；退出登录仅清理本地状态。
 */
class AuthManager(context: Context) : TokenProvider {

    private val appContext = context.applicationContext
    private val prefs = appContext.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)
    private val authService = AuthorizationService(
        appContext,
        // 调试包允许访问模拟器回环地址的 HTTP 认证服务；正式包只接受 HTTPS
        if (BuildConfig.DEBUG) {
            AppAuthConfiguration.Builder().setConnectionBuilder(DevConnectionBuilder).build()
        } else {
            AppAuthConfiguration.DEFAULT
        },
    )

    private val configuration = AuthorizationServiceConfiguration(
        Uri.parse("${BuildConfig.OIDC_ISSUER}/protocol/openid-connect/auth"),
        Uri.parse("${BuildConfig.OIDC_ISSUER}/protocol/openid-connect/token"),
    )

    private val _authState = MutableStateFlow(restore())
    val authState: StateFlow<net.openid.appauth.AuthState?> = _authState.asStateFlow()

    private val _loginError = MutableStateFlow<String?>(null)
    val loginError: StateFlow<String?> = _loginError.asStateFlow()

    val isAuthenticated: Boolean
        get() = _authState.value?.accessToken != null

    fun authorize(activity: Activity) {
        _loginError.value = null
        val request = AuthorizationRequest.Builder(
            configuration,
            BuildConfig.OIDC_CLIENT_ID,
            ResponseTypeValues.CODE,
            Uri.parse(BuildConfig.OIDC_REDIRECT_URI),
        )
            .setScope("openid profile email")
            .build()
        // 结果必须回到当前 Activity，AppAuth 会把授权响应写入该 PendingIntent 的目标 Intent
        val resultIntent = Intent(activity, activity.javaClass).apply {
            addFlags(Intent.FLAG_ACTIVITY_CLEAR_TOP or Intent.FLAG_ACTIVITY_SINGLE_TOP)
        }
        val pendingIntent = PendingIntent.getActivity(
            activity,
            0,
            resultIntent,
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_MUTABLE,
        )
        authService.performAuthorizationRequest(request, pendingIntent)
    }

    /** 处理授权回调；返回 true 表示该 Intent 属于登录回调。 */
    fun handleRedirect(intent: Intent?): Boolean {
        if (intent == null) {
            return false
        }
        val response = AuthorizationResponse.fromIntent(intent)
        val exception = AuthorizationException.fromIntent(intent)
        if (response == null && exception == null) {
            return false
        }
        if (response == null) {
            _loginError.value = exception?.errorDescription ?: "登录未完成，请重试"
            return true
        }
        authService.performTokenRequest(response.createTokenExchangeRequest()) { tokenResponse, tokenError ->
            if (tokenResponse == null) {
                _loginError.value = tokenError?.errorDescription ?: "获取访问令牌失败"
                return@performTokenRequest
            }
            val state = net.openid.appauth.AuthState(response, tokenResponse, null)
            _authState.value = state
            persist(state)
        }
        return true
    }

    override suspend fun accessToken(): String = suspendCancellableCoroutine { continuation ->
        val current = _authState.value
        if (current == null) {
            continuation.resumeWithException(notLoggedIn())
            return@suspendCancellableCoroutine
        }
        current.performActionWithFreshTokens(authService) { accessToken, _, exception ->
            if (exception != null || accessToken.isNullOrBlank()) {
                continuation.resumeWithException(notLoggedIn())
            } else {
                persist(current)
                continuation.resume(accessToken)
            }
        }
    }

    fun clearLoginError() {
        _loginError.value = null
    }

    fun logout() {
        _authState.value = null
        _loginError.value = null
        prefs.edit().clear().apply()
    }

    private fun notLoggedIn(): ApiException =
        ApiException("UNAUTHORIZED", "登录状态已失效，请重新登录", 401)

    private fun persist(state: net.openid.appauth.AuthState) {
        prefs.edit().putString(KEY_AUTH_STATE, state.jsonSerializeString()).apply()
    }

    private fun restore(): net.openid.appauth.AuthState? {
        val raw = prefs.getString(KEY_AUTH_STATE, null) ?: return null
        return runCatching { net.openid.appauth.AuthState.jsonDeserialize(raw) }.getOrNull()
    }

    private companion object {
        const val PREFS_NAME = "ipam.auth"
        const val KEY_AUTH_STATE = "auth_state"
    }
}

/**
 * 调试环境连接器：AppAuth 默认拒绝 HTTP，此处仅对模拟器与本机回环地址放开，
 * 其余地址仍要求 HTTPS，避免正式环境降级传输。
 */
private object DevConnectionBuilder : ConnectionBuilder {

    private val localHosts = setOf("10.0.2.2", "127.0.0.1", "localhost", "::1")

    override fun openConnection(uri: Uri): HttpURLConnection {
        val scheme = uri.scheme?.lowercase()
        val allowed = scheme == "https" || (scheme == "http" && uri.host in localHosts)
        require(allowed) { "只允许 HTTPS，或调试环境下的本机 HTTP 地址" }
        return (URL(uri.toString()).openConnection() as HttpURLConnection).apply {
            connectTimeout = 15_000
            readTimeout = 15_000
            instanceFollowRedirects = false
            setRequestProperty("User-Agent", "IAOMP-Android")
        }
    }
}
