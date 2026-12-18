package com.tj.ipam

import android.app.Application
import android.content.Context
import com.tj.ipam.auth.AuthManager
import com.tj.ipam.data.ApiClient

/** 手动依赖容器：认证、API 客户端与构建配置。 */
class AppContainer(context: Context) {
    val auth: AuthManager = AuthManager(context)
    val api: ApiClient = ApiClient(BuildConfig.API_BASE_URL, auth)
    val issuer: String = BuildConfig.OIDC_ISSUER
}

class IpamApplication : Application() {
    lateinit var container: AppContainer
        private set

    override fun onCreate() {
        super.onCreate()
        container = AppContainer(this)
    }
}
