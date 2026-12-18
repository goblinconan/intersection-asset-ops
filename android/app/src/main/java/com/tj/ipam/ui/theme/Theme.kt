package com.tj.ipam.ui.theme

import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.graphics.Color

private val Brand = Color(0xFF1D4ED8)
private val BrandDark = Color(0xFF93B4FF)
private val Ink = Color(0xFF101828)
private val SurfaceTint = Color(0xFFF5F7FB)

private val LightColors = lightColorScheme(
    primary = Brand,
    onPrimary = Color.White,
    secondary = Color(0xFF475467),
    background = SurfaceTint,
    onBackground = Ink,
    surface = Color.White,
    onSurface = Ink,
)

private val DarkColors = darkColorScheme(
    primary = BrandDark,
    onPrimary = Color(0xFF0B1220),
    secondary = Color(0xFF98A2B3),
    background = Color(0xFF0B1220),
    onBackground = Color(0xFFE4E7EC),
    surface = Color(0xFF111A2C),
    onSurface = Color(0xFFE4E7EC),
)

@Composable
fun IpamTheme(
    darkTheme: Boolean = isSystemInDarkTheme(),
    content: @Composable () -> Unit,
) {
    MaterialTheme(
        colorScheme = if (darkTheme) DarkColors else LightColors,
        content = content,
    )
}
