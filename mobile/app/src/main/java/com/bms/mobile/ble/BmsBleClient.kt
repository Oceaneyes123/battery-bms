package com.bms.mobile.ble

import android.bluetooth.BluetoothAdapter
import android.bluetooth.BluetoothDevice
import android.bluetooth.BluetoothGatt
import android.bluetooth.BluetoothGattCallback
import android.bluetooth.BluetoothGattCharacteristic
import android.bluetooth.BluetoothGattDescriptor
import android.bluetooth.BluetoothManager
import android.bluetooth.BluetoothProfile
import android.bluetooth.le.ScanCallback
import android.bluetooth.le.ScanResult
import android.content.Context
import android.os.Build
import com.bms.mobile.model.BmsSettings
import com.bms.mobile.model.DeviceInfo
import java.util.UUID
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.isActive
import kotlinx.coroutines.launch
import kotlin.math.min

private val CLIENT_CONFIG_UUID: UUID = UUID.fromString("00002902-0000-1000-8000-00805f9b34fb")

class BmsBleClient(
    private val context: Context,
    private val scope: CoroutineScope,
    private val settingsProvider: () -> BmsSettings,
    private val onScanStatus: (String) -> Unit,
    private val onDeviceFound: (DeviceInfo) -> Unit,
    private val onDeviceStatus: (String, String) -> Unit,
    private val onPacket: (String, BmsPacket) -> Unit,
    private val onError: (String) -> Unit,
    private val onScanStateChange: (Boolean) -> Unit
) {
    private val bluetoothManager = context.getSystemService(Context.BLUETOOTH_SERVICE) as BluetoothManager
    private val bluetoothAdapter: BluetoothAdapter? = bluetoothManager.adapter
    private val foundDevices = mutableMapOf<String, BluetoothDevice>()
    private val connections = mutableMapOf<String, BmsConnection>()

    private var scanJob: Job? = null
    private var scanning = false
    private var nameFilters: List<String> = emptyList()
    private var scanAutoConnect = false
    private var scanMaxConnections = 4

    private val scanCallback = object : ScanCallback() {
        override fun onScanResult(callbackType: Int, result: ScanResult) {
            val device = result.device
            val name = device.name ?: ""
            if (!matchesName(name, nameFilters)) {
                return
            }
            val existing = foundDevices.putIfAbsent(device.address, device)
            if (existing == null) {
                onDeviceFound(DeviceInfo(name = name, address = device.address, rssi = result.rssi))
            }
        }

        override fun onScanFailed(errorCode: Int) {
            onError("Scan failed: $errorCode")
            stopScan()
        }
    }

    fun startScan(filterText: String, autoConnect: Boolean, maxConnections: Int) {
        nameFilters = parseNameFilters(filterText)
        scanAutoConnect = autoConnect
        scanMaxConnections = maxConnections
        if (!ensureAdapterReady()) {
            return
        }
        if (scanning) {
            return
        }
        val scanner = bluetoothAdapter?.bluetoothLeScanner
        if (scanner == null) {
            onError("BLE scanner unavailable")
            return
        }
        foundDevices.clear()
        onScanStatus("Scanning for ${settingsProvider().scanSeconds}s...")
        setScanning(true)
        scanJob?.cancel()
        scanJob = scope.launch {
            delay(settingsProvider().scanSeconds * 1000L)
            stopScan()
            onScanStatus("Scan complete")
            if (scanAutoConnect) {
                connectAll(scanMaxConnections)
            }
        }
        try {
            scanner.startScan(scanCallback)
        } catch (exc: SecurityException) {
            onError("Missing Bluetooth permission")
            stopScan()
        }
    }

    fun stopScan() {
        if (!scanning) {
            return
        }
        val scanner = bluetoothAdapter?.bluetoothLeScanner
        try {
            scanner?.stopScan(scanCallback)
        } catch (exc: SecurityException) {
            onError("Missing Bluetooth permission")
        }
        scanJob?.cancel()
        scanJob = null
        setScanning(false)
    }

    fun connectAll(maxConnections: Int) {
        if (!ensureAdapterReady()) {
            return
        }
        stopScan()
        val devices = foundDevices.values.toList()
        if (devices.isEmpty()) {
            onScanStatus("No matching devices")
            return
        }
        val limit = if (maxConnections < 1) devices.size else min(maxConnections, devices.size)
        for (device in devices.take(limit)) {
            connect(device.address)
        }
        if (devices.size > limit) {
            onScanStatus("Connecting $limit of ${devices.size} devices")
        }
    }

    fun connect(address: String) {
        if (!ensureAdapterReady()) {
            return
        }
        stopScan()
        val device = foundDevices[address] ?: bluetoothAdapter?.getRemoteDevice(address)
        if (device == null) {
            onError("Device not found")
            return
        }
        val connection = connections.getOrPut(address) { BmsConnection(device) }
        connection.connect()
    }

    fun disconnect(address: String) {
        connections[address]?.disconnect(manual = true)
    }

    fun disconnectAll() {
        for (connection in connections.values) {
            connection.disconnect(manual = true)
        }
    }

    fun isBluetoothEnabled(): Boolean {
        return try {
            bluetoothAdapter?.isEnabled == true
        } catch (exc: SecurityException) {
            false
        }
    }

    private fun setScanning(active: Boolean) {
        scanning = active
        onScanStateChange(active)
    }

    private fun ensureAdapterReady(): Boolean {
        if (bluetoothAdapter == null) {
            onError("Bluetooth not supported")
            return false
        }
        val enabled = try {
            bluetoothAdapter.isEnabled
        } catch (exc: SecurityException) {
            onError("Missing Bluetooth permission")
            return false
        }
        if (!enabled) {
            onError("Enable Bluetooth")
            return false
        }
        return true
    }

    private fun parseNameFilters(text: String): List<String> {
        return text.split(",").map { it.trim() }.filter { it.isNotEmpty() }
    }

    private fun matchesName(name: String, filters: List<String>): Boolean {
        if (filters.isEmpty()) {
            return true
        }
        val n = name.lowercase()
        return filters.any { n.contains(it.lowercase()) }
    }

    private inner class BmsConnection(private val device: BluetoothDevice) {
        private val address = device.address
        private val assembler = FrameAssembler()
        private var gatt: BluetoothGatt? = null
        private var notifyChar: BluetoothGattCharacteristic? = null
        private var writeChar: BluetoothGattCharacteristic? = null
        private var pollJob: Job? = null
        private var reconnectJob: Job? = null
        private var backoffMs = 2000L
        private var shouldReconnect = true

        private val gattCallback = object : BluetoothGattCallback() {
            override fun onConnectionStateChange(g: BluetoothGatt, status: Int, newState: Int) {
                if (status != BluetoothGatt.GATT_SUCCESS) {
                    onDeviceStatus(address, "Error")
                    scheduleReconnect()
                    closeGatt()
                    return
                }
                if (newState == BluetoothProfile.STATE_CONNECTED) {
                    onDeviceStatus(address, "Connected")
                    backoffMs = 2000L
                    g.discoverServices()
                } else if (newState == BluetoothProfile.STATE_DISCONNECTED) {
                    onDeviceStatus(address, "Disconnected")
                    stopPolling()
                    closeGatt()
                    scheduleReconnect()
                }
            }

            override fun onServicesDiscovered(g: BluetoothGatt, status: Int) {
                if (status != BluetoothGatt.GATT_SUCCESS) {
                    onDeviceStatus(address, "Service error")
                    scheduleReconnect()
                    return
                }
                notifyChar = findCharacteristic(g, CHAR_NOTIFY_UUID)
                writeChar = findCharacteristic(g, CHAR_WRITE_UUID)
                if (notifyChar == null || writeChar == null) {
                    onDeviceStatus(address, "Unsupported")
                    shouldReconnect = false
                    closeGatt()
                    return
                }
                enableNotifications(g, notifyChar)
            }

            override fun onDescriptorWrite(g: BluetoothGatt, descriptor: BluetoothGattDescriptor, status: Int) {
                if (descriptor.uuid == CLIENT_CONFIG_UUID) {
                    if (status == BluetoothGatt.GATT_SUCCESS) {
                        startPolling()
                    } else {
                        onDeviceStatus(address, "Notify error")
                    }
                }
            }

            override fun onCharacteristicChanged(g: BluetoothGatt, characteristic: BluetoothGattCharacteristic) {
                val payload = characteristic.value ?: return
                val frames = assembler.feed(payload)
                for (frame in frames) {
                    val parsed = parseFrame(frame) ?: continue
                    val packet = decode(parsed.first, parsed.second)
                    onPacket(address, packet)
                }
            }
        }

        fun connect() {
            reconnectJob?.cancel()
            shouldReconnect = true
            onDeviceStatus(address, "Connecting...")
            closeGatt()
            try {
                gatt = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.M) {
                    device.connectGatt(context, false, gattCallback, BluetoothDevice.TRANSPORT_LE)
                } else {
                    device.connectGatt(context, false, gattCallback)
                }
            } catch (exc: SecurityException) {
                onError("Missing Bluetooth permission")
            }
        }

        fun disconnect(manual: Boolean) {
            shouldReconnect = !manual
            reconnectJob?.cancel()
            stopPolling()
            try {
                gatt?.disconnect()
            } catch (exc: SecurityException) {
                onError("Missing Bluetooth permission")
            }
            closeGatt()
            onDeviceStatus(address, "Disconnected")
        }

        private fun scheduleReconnect() {
            if (!shouldReconnect) {
                return
            }
            reconnectJob?.cancel()
            reconnectJob = scope.launch {
                delay(backoffMs)
                if (isActive) {
                    onDeviceStatus(address, "Reconnecting...")
                    connect()
                    backoffMs = min(backoffMs * 2, 60000L)
                }
            }
        }

        private fun startPolling() {
            stopPolling()
            pollJob = scope.launch {
                while (isActive) {
                    val settings = settingsProvider()
                    for (frame in POLL_FRAMES) {
                        writeFrame(frame)
                        delay(settings.frameIntervalMs)
                    }
                    delay(settings.pollIntervalMs)
                }
            }
        }

        private fun stopPolling() {
            pollJob?.cancel()
            pollJob = null
        }

        private fun writeFrame(frame: ByteArray) {
            val g = gatt ?: return
            val characteristic = writeChar ?: return
            characteristic.writeType = BluetoothGattCharacteristic.WRITE_TYPE_NO_RESPONSE
            characteristic.value = frame
            try {
                g.writeCharacteristic(characteristic)
            } catch (exc: SecurityException) {
                onError("Missing Bluetooth permission")
            }
        }

        private fun enableNotifications(g: BluetoothGatt, characteristic: BluetoothGattCharacteristic?) {
            if (characteristic == null) {
                return
            }
            try {
                g.setCharacteristicNotification(characteristic, true)
                val descriptor = characteristic.getDescriptor(CLIENT_CONFIG_UUID)
                if (descriptor != null) {
                    descriptor.value = BluetoothGattDescriptor.ENABLE_NOTIFICATION_VALUE
                    g.writeDescriptor(descriptor)
                } else {
                    startPolling()
                }
            } catch (exc: SecurityException) {
                onError("Missing Bluetooth permission")
            }
        }

        private fun closeGatt() {
            try {
                gatt?.close()
            } catch (exc: SecurityException) {
                onError("Missing Bluetooth permission")
            }
            gatt = null
            notifyChar = null
            writeChar = null
        }

        private fun findCharacteristic(g: BluetoothGatt, uuid: String): BluetoothGattCharacteristic? {
            val target = UUID.fromString(uuid)
            for (service in g.services) {
                val characteristic = service.getCharacteristic(target)
                if (characteristic != null) {
                    return characteristic
                }
            }
            return null
        }
    }
}
