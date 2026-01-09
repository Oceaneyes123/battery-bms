package com.bms.mobile.ui

import android.app.Application
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import com.bms.mobile.ble.BmsBleClient
import com.bms.mobile.ble.BmsPacket
import com.bms.mobile.model.BatteryCardState
import com.bms.mobile.model.BatteryHistory
import com.bms.mobile.model.BatteryMetrics
import com.bms.mobile.model.BatteryThresholds
import com.bms.mobile.model.BmsSettings
import com.bms.mobile.model.BmsUiState
import com.bms.mobile.model.DeviceInfo
import com.bms.mobile.model.HistoryPoint
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import java.util.Locale

class BmsViewModel(application: Application) : AndroidViewModel(application) {
    private val histories = mutableMapOf<String, BatteryHistory>()
    private val thresholds = mutableMapOf<String, BatteryThresholds>()
    private val alertCooldowns = mutableMapOf<String, MutableMap<String, Long>>()
    private var globalThresholds: BatteryThresholds? = null

    private val _uiState = MutableStateFlow(BmsUiState())
    val uiState: StateFlow<BmsUiState> = _uiState.asStateFlow()

    private val bleClient = BmsBleClient(
        context = application,
        scope = viewModelScope,
        settingsProvider = { _uiState.value.settings },
        onScanStatus = { message ->
            _uiState.update { it.copy(status = message, error = null) }
        },
        onDeviceFound = { device ->
            ensureDevice(device)
        },
        onDeviceStatus = { address, status ->
            ensureBattery(address)
            updateBattery(address) { it.copy(statusText = status) }
        },
        onPacket = { address, packet ->
            handlePacket(address, packet)
        },
        onError = { message ->
            _uiState.update { it.copy(error = message, status = message) }
        },
        onScanStateChange = { scanning ->
            _uiState.update { it.copy(isScanning = scanning) }
        }
    )

    fun updateFilter(text: String) {
        _uiState.update { it.copy(nameFilter = text) }
    }

    fun updateSettings(settings: BmsSettings) {
        _uiState.update { it.copy(settings = settings) }
    }

    fun startScan(autoConnect: Boolean = true) {
        histories.clear()
        alertCooldowns.clear()
        bleClient.disconnectAll()
        _uiState.update {
            it.copy(
                devices = emptyList(),
                batteries = emptyList(),
                status = "Scanning...",
                error = null,
                alertMessage = null
            )
        }
        bleClient.startScan(_uiState.value.nameFilter, autoConnect, _uiState.value.settings.maxConnections)
    }

    fun stopScan() {
        bleClient.stopScan()
    }

    fun connectAll() {
        bleClient.connectAll(_uiState.value.settings.maxConnections)
    }

    fun connect(device: DeviceInfo) {
        ensureDevice(device)
        ensureBattery(device.address)
        bleClient.connect(device.address)
    }

    fun disconnect(address: String) {
        bleClient.disconnect(address)
    }

    fun disconnectAll() {
        bleClient.disconnectAll()
    }

    fun isBluetoothEnabled(): Boolean {
        return bleClient.isBluetoothEnabled()
    }

    fun applyThresholds(address: String, newThresholds: BatteryThresholds, applyToAll: Boolean) {
        if (applyToAll) {
            globalThresholds = newThresholds
            _uiState.update { state ->
                val updated = state.batteries.map { it.copy(thresholds = newThresholds) }
                state.copy(batteries = updated, status = "Alert thresholds updated for all batteries.")
            }
        } else {
            thresholds[address] = newThresholds
            updateBattery(address) { it.copy(thresholds = newThresholds) }
            _uiState.update { it.copy(status = "Alert thresholds updated.") }
        }
    }

    private fun ensureDevice(device: DeviceInfo) {
        _uiState.update { state ->
            if (state.devices.any { it.address == device.address }) {
                state
            } else {
                state.copy(devices = state.devices + device)
            }
        }
        ensureBattery(device.address)
        updateBattery(device.address) { it.copy(name = device.name) }
    }

    private fun ensureBattery(address: String) {
        val name = _uiState.value.devices.firstOrNull { it.address == address }?.name ?: ""
        _uiState.update { state ->
            if (state.batteries.any { it.address == address }) {
                state
            } else {
                val battName = formatBattName(address)
                val thresholds = thresholds[address] ?: globalThresholds ?: BatteryThresholds()
                val battery = BatteryCardState(
                    address = address,
                    name = name,
                    battName = battName,
                    statusText = "Found",
                    thresholds = thresholds
                )
                state.copy(batteries = state.batteries + battery)
            }
        }
    }

    private fun updateBattery(address: String, updater: (BatteryCardState) -> BatteryCardState) {
        _uiState.update { state ->
            val updated = state.batteries.map { battery ->
                if (battery.address == address) updater(battery) else battery
            }
            state.copy(batteries = updated)
        }
    }

    private fun handlePacket(address: String, packet: BmsPacket) {
        when (packet) {
            is BmsPacket.Model -> {
                ensureBattery(address)
                updateBattery(address) { it.copy(model = packet.text.trim()) }
            }
            is BmsPacket.Cells -> {
                ensureBattery(address)
                updateBattery(address) { it.copy(cells = packet.cellsV) }
            }
            is BmsPacket.Basic -> {
                ensureBattery(address)
                val data = packet.data
                val metrics = BatteryMetrics(
                    packV = data.packV,
                    packA = data.packA,
                    soc = data.soc,
                    remAh = data.remAh,
                    nomAh = data.nomAh,
                    cycles = data.cycles,
                    prodDate = data.prodDate,
                    version = data.version,
                    cellCount = data.cellCount,
                    tempsC = data.tempsC
                )
                val nowSec = System.currentTimeMillis() / 1000L
                val history = histories.getOrPut(address) { BatteryHistory() }
                history.add(
                    HistoryPoint(
                        timestampSec = nowSec,
                        voltage = data.packV,
                        current = data.packA,
                        soc = data.soc,
                        tempC = data.tempsC.maxOrNull()
                    )
                )
                val snapshot = history.snapshot()
                updateBattery(address) {
                    it.copy(
                        metrics = metrics,
                        tempsC = data.tempsC,
                        history = snapshot,
                        lastUpdatedSec = nowSec
                    )
                }
                val alertMessage = checkAlerts(address, metrics)
                if (alertMessage != null) {
                    updateBattery(address) { it.copy(lastAlert = alertMessage) }
                    _uiState.update { it.copy(alertMessage = alertMessage, status = alertMessage) }
                }
            }
            is BmsPacket.Unknown -> Unit
        }
    }

    private fun checkAlerts(address: String, metrics: BatteryMetrics): String? {
        val thresholds = thresholds[address] ?: globalThresholds ?: return null
        val nowSec = System.currentTimeMillis() / 1000L

        fun shouldAlert(key: String, cooldownSec: Long = 120): Boolean {
            val map = alertCooldowns.getOrPut(address) { mutableMapOf() }
            val last = map[key] ?: 0L
            return if (nowSec - last >= cooldownSec) {
                map[key] = nowSec
                true
            } else {
                false
            }
        }

        val temps = metrics.tempsC
        if (thresholds.tempMaxEnabled && temps.isNotEmpty()) {
            val maxTemp = temps.maxOrNull() ?: 0f
            if (maxTemp >= thresholds.tempMaxC && shouldAlert("temp")) {
                return "Alert: ${formatBattName(address)} high temp ${String.format(Locale.US, "%.1f", maxTemp)} C"
            }
        }

        if (thresholds.socMinEnabled) {
            if (metrics.soc <= thresholds.socMinPct && shouldAlert("soc")) {
                return "Alert: ${formatBattName(address)} low SOC ${metrics.soc}%"
            }
        }

        if (thresholds.voltMinEnabled) {
            if (metrics.packV <= thresholds.voltMinV && shouldAlert("volt_min")) {
                return "Alert: ${formatBattName(address)} low voltage ${String.format(Locale.US, "%.2f", metrics.packV)} V"
            }
        }

        if (thresholds.voltMaxEnabled) {
            if (metrics.packV >= thresholds.voltMaxV && shouldAlert("volt_max")) {
                return "Alert: ${formatBattName(address)} high voltage ${String.format(Locale.US, "%.2f", metrics.packV)} V"
            }
        }

        return null
    }

    private fun formatBattName(address: String): String {
        val suffix = address.replace(":", "").takeLast(4).uppercase()
        return "BATT_$suffix"
    }
}
