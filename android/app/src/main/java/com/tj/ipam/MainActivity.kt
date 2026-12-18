package com.tj.ipam

import android.content.Intent
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import com.tj.ipam.ui.IpamApp
import com.tj.ipam.ui.theme.IpamTheme

class MainActivity : ComponentActivity() {

    private val container: AppContainer
        get() = (application as IpamApplication).container

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        container.auth.handleRedirect(intent)
        setContent {
            IpamTheme {
                IpamApp(container)
            }
        }
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        container.auth.handleRedirect(intent)
    }
}
