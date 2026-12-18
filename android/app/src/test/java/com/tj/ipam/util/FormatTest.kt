package com.tj.ipam.util

import java.util.TimeZone
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Before
import org.junit.Test

class FormatTest {

    private lateinit var originalZone: TimeZone

    @Before
    fun setUp() {
        originalZone = TimeZone.getDefault()
        TimeZone.setDefault(TimeZone.getTimeZone("Asia/Shanghai"))
    }

    @After
    fun tearDown() {
        TimeZone.setDefault(originalZone)
    }

    @Test
    fun `date time converts utc to local`() {
        assertEquals("2026-12-18 16:30", formatDateTime("2026-12-18T08:30:00+00:00"))
    }

    @Test
    fun `date time keeps placeholder for blank values`() {
        assertEquals("—", formatDateTime(null))
        assertEquals("—", formatDateTime(""))
    }

    @Test
    fun `percent uses one decimal place`() {
        assertEquals("25.0%", formatPercent(0.25))
        assertEquals("100.0%", formatPercent(1.0))
    }

    @Test
    fun `numbers are grouped`() {
        assertEquals("65,534", formatNumber(65534))
        assertEquals("—", formatNumber(null))
    }

    @Test
    fun `unknown status falls back to raw value`() {
        assertEquals("已启用", statusLabel("ACTIVE"))
        assertEquals("已释放", statusLabel("RELEASED"))
        assertEquals("UNKNOWN", statusLabel("UNKNOWN"))
    }
}
