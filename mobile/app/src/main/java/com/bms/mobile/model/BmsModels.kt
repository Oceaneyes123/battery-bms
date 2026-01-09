package com.bms.mobile.model

data class DeviceInfo(
    val name: String,
    val address: String,
    val rssi: Int
)

data class BatteryMetrics(
    val packV: Float,
    val packA: Float,
    val soc: Int,
    val remAh: Float,
    val nomAh: Float,
    val cycles: Int,
    val prodDate: String,
    val version: String,
    val cellCount: Int,
    val tempsC: List<Float>
)

data class BatteryThresholds(
    val tempMaxEnabled: Boolean = false,
    val tempMaxC: Float = 60.0f,
    val socMinEnabled: Boolean = true,
    val socMinPct: Float = 50.0f,
    val voltMinEnabled: Boolean = true,
    val voltMinV: Float = 12.9f,
    val voltMaxEnabled: Boolean = true,
    val voltMaxV: Float = 13.8f
)

data class HistoryPoint(
    val timestampSec: Long,
    val voltage: Float,
    val current: Float,
    val soc: Int,
    val tempC: Float?
)

data class BatteryCardState(
    val address: String,
    val name: String,
    val battName: String,
    val statusText: String = "Connecting...",
    val model: String? = null,
    val metrics: BatteryMetrics? = null,
    val cells: List<Float> = emptyList(),
    val tempsC: List<Float> = emptyList(),
    val history: List<HistoryPoint> = emptyList(),
    val thresholds: BatteryThresholds = BatteryThresholds(),
    val lastAlert: String? = null,
    val lastUpdatedSec: Long = 0L
)

data class BmsSettings(
    val scanSeconds: Int = 10,
    val frameIntervalMs: Long = 2000L,
    val pollIntervalMs: Long = 5000L,
    val maxConnections: Int = 4
)

data class BmsUiState(
    val status: String = "Idle",
    val isScanning: Boolean = false,
    val devices: List<DeviceInfo> = emptyList(),
    val batteries: List<BatteryCardState> = emptyList(),
    val nameFilter: String = "",
    val settings: BmsSettings = BmsSettings(),
    val alertMessage: String? = null,
    val error: String? = null
)
