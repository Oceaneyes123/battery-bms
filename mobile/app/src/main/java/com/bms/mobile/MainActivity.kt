
package com.bms.mobile

import android.Manifest
import android.content.Context
import android.content.pm.PackageManager
import android.os.Build
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.compose.setContent
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.grid.GridCells
import androidx.compose.foundation.lazy.grid.LazyVerticalGrid
import androidx.compose.foundation.lazy.grid.itemsIndexed
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.AlertDialog
import androidx.compose.material.Button
import androidx.compose.material.ButtonDefaults
import androidx.compose.material.Checkbox
import androidx.compose.material.CircularProgressIndicator
import androidx.compose.material.MaterialTheme
import androidx.compose.material.OutlinedTextField
import androidx.compose.material.Surface
import androidx.compose.material.Tab
import androidx.compose.material.TabRow
import androidx.compose.material.Text
import androidx.compose.material.TextButton
import androidx.compose.material.darkColors
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.shadow
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.StrokeJoin
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.core.content.ContextCompat
import androidx.lifecycle.viewmodel.compose.viewModel
import com.bms.mobile.ble.classifyStatus
import com.bms.mobile.ble.fmtEta
import com.bms.mobile.model.BatteryCardState
import com.bms.mobile.model.BatteryThresholds
import com.bms.mobile.model.BmsSettings
import com.bms.mobile.model.BmsUiState
import com.bms.mobile.model.DeviceInfo
import com.bms.mobile.model.HistoryPoint
import com.bms.mobile.ui.BmsViewModel
import java.util.Locale
import kotlin.math.max
import kotlin.math.min

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContent {
            BmsTheme {
                val vm: BmsViewModel = viewModel()
                val state by vm.uiState.collectAsState()
                val context = LocalContext.current
                val runtimePermissions = remember { runtimePermissions() }
                var hasPermissions by remember { mutableStateOf(hasBlePermissions(context)) }
                val launcher = rememberLauncherForActivityResult(
                    ActivityResultContracts.RequestMultiplePermissions()
                ) { result ->
                    hasPermissions = runtimePermissions.all { result[it] == true }
                }
                var showSettings by remember { mutableStateOf(false) }
                var selectedBattery by remember { mutableStateOf<BatteryCardState?>(null) }

                LaunchedEffect(Unit) {
                    hasPermissions = hasBlePermissions(context)
                }

                BmsScreen(
                    state = state,
                    permissionsGranted = hasPermissions,
                    bluetoothEnabled = vm.isBluetoothEnabled(),
                    onRequestPermissions = { launcher.launch(runtimePermissions) },
                    onScan = {
                        if (hasPermissions) {
                            vm.startScan(autoConnect = true)
                        }
                    },
                    onStopScan = { vm.stopScan() },
                    onConnectAll = { vm.connectAll() },
                    onDisconnectAll = { vm.disconnectAll() },
                    onConnectDevice = { device ->
                        if (hasPermissions) {
                            vm.connect(device)
                        }
                    },
                    onDisconnectDevice = { address -> vm.disconnect(address) },
                    onFilterChange = { vm.updateFilter(it) },
                    onOpenSettings = { showSettings = true },
                    onBatteryClick = { battery -> selectedBattery = battery }
                )

                if (showSettings) {
                    SettingsDialog(
                        settings = state.settings,
                        onDismiss = { showSettings = false },
                        onSave = { newSettings ->
                            vm.updateSettings(newSettings)
                            showSettings = false
                        }
                    )
                }

                if (selectedBattery != null) {
                    BatteryDetailDialog(
                        battery = selectedBattery,
                        onDismiss = { selectedBattery = null },
                        onApplyThresholds = { thresholds, applyToAll ->
                            vm.applyThresholds(selectedBattery!!.address, thresholds, applyToAll)
                            selectedBattery = null
                        }
                    )
                }
            }
        }
    }
}

@Composable
private fun BmsScreen(
    state: BmsUiState,
    permissionsGranted: Boolean,
    bluetoothEnabled: Boolean,
    onRequestPermissions: () -> Unit,
    onScan: () -> Unit,
    onStopScan: () -> Unit,
    onConnectAll: () -> Unit,
    onDisconnectAll: () -> Unit,
    onConnectDevice: (DeviceInfo) -> Unit,
    onDisconnectDevice: (String) -> Unit,
    onFilterChange: (String) -> Unit,
    onOpenSettings: () -> Unit,
    onBatteryClick: (BatteryCardState) -> Unit
) {
    val gradient = Brush.linearGradient(listOf(Color(0xFF1A1D29), Color(0xFF2D1B3D)))

    Box(
        modifier = Modifier
            .fillMaxSize()
            .background(gradient)
            .padding(16.dp)
    ) {
        Column(verticalArrangement = Arrangement.spacedBy(14.dp)) {
            HeaderBar(
                trackingCount = state.batteries.size,
                onOpenSettings = onOpenSettings
            )

            if (!bluetoothEnabled) {
                InfoBanner(text = "Bluetooth is disabled. Enable it to scan.")
            }

            if (!permissionsGranted) {
                PermissionCard(onRequestPermissions)
            }

            FilterField(
                value = state.nameFilter,
                onValueChange = onFilterChange
            )

            ControlRow(
                isScanning = state.isScanning,
                onScan = onScan,
                onStopScan = onStopScan,
                onConnectAll = onConnectAll,
                onDisconnectAll = onDisconnectAll
            )

            StatusRow(state)

            if (state.isScanning && state.devices.isEmpty()) {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    CircularProgressIndicator(modifier = Modifier.size(18.dp), strokeWidth = 2.dp)
                    Spacer(modifier = Modifier.width(8.dp))
                    Text("Scanning...", color = Color(0xFFE0E0E0))
                }
            }

            if (state.batteries.isEmpty() && state.devices.isEmpty()) {
                EmptyState()
            }

            if (state.batteries.isNotEmpty()) {
                BatteryList(
                    batteries = state.batteries,
                    onBatteryClick = onBatteryClick,
                    onDisconnect = onDisconnectDevice,
                    modifier = Modifier.weight(1f)
                )
            } else if (state.devices.isNotEmpty()) {
                DeviceList(
                    devices = state.devices,
                    onConnect = onConnectDevice,
                    modifier = Modifier.weight(1f)
                )
            }
        }
    }
}

@Composable
private fun HeaderBar(trackingCount: Int, onOpenSettings: () -> Unit) {
    BoxWithConstraints {
        val compact = maxWidth < 520.dp
        if (compact) {
            Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                TitleText()
                Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                    TrackingPill(trackingCount)
                    SettingsButton(onOpenSettings)
                }
            }
        } else {
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically
            ) {
                TitleText()
                Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                    TrackingPill(trackingCount)
                    SettingsButton(onOpenSettings)
                }
            }
        }
    }
}

@Composable
private fun TitleText() {
    val gradient = Brush.linearGradient(listOf(Color(0xFF667EEA), Color(0xFF764BA2)))
    Text(
        text = "Battery Monitor",
        style = TextStyle(
            brush = gradient,
            fontSize = 28.sp,
            fontWeight = FontWeight.Bold,
            fontFamily = FontFamily.Serif
        )
    )
}

@Composable
private fun TrackingPill(count: Int) {
    val text = if (count == 0) "Tracking --" else "Tracking $count battery(s)"
    Surface(
        shape = RoundedCornerShape(20.dp),
        color = Color(0x14FFFFFF),
        border = androidx.compose.foundation.BorderStroke(1.dp, Color(0x22FFFFFF))
    ) {
        Text(
            text = text,
            modifier = Modifier.padding(horizontal = 16.dp, vertical = 8.dp),
            fontSize = 12.sp,
            color = Color(0xFFE0E0E0)
        )
    }
}

@Composable
private fun SettingsButton(onOpenSettings: () -> Unit) {
    Button(
        onClick = onOpenSettings,
        colors = ButtonDefaults.buttonColors(backgroundColor = Color(0x1A667EEA)),
        contentPadding = androidx.compose.foundation.layout.PaddingValues(horizontal = 16.dp, vertical = 8.dp),
        shape = RoundedCornerShape(20.dp)
    ) {
        Text("Settings", color = Color(0xFF667EEA), fontWeight = FontWeight.SemiBold)
    }
}

@Composable
private fun FilterField(value: String, onValueChange: (String) -> Unit) {
    OutlinedTextField(
        value = value,
        onValueChange = onValueChange,
        modifier = Modifier.fillMaxWidth(),
        label = { Text("Name filters (comma separated)") }
    )
}

@Composable
private fun ControlRow(
    isScanning: Boolean,
    onScan: () -> Unit,
    onStopScan: () -> Unit,
    onConnectAll: () -> Unit,
    onDisconnectAll: () -> Unit
) {
    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        Button(
            onClick = onScan,
            enabled = !isScanning,
            colors = ButtonDefaults.buttonColors(backgroundColor = Color(0xFF4C5FE6))
        ) {
            Text("Scan", color = Color.White)
        }
        Button(
            onClick = onStopScan,
            enabled = isScanning,
            colors = ButtonDefaults.buttonColors(backgroundColor = Color(0xFF3A3F58))
        ) {
            Text("Stop", color = Color.White)
        }
        Button(
            onClick = onConnectAll,
            colors = ButtonDefaults.buttonColors(backgroundColor = Color(0xFF2E3B4E))
        ) {
            Text("Track All", color = Color.White)
        }
        Button(
            onClick = onDisconnectAll,
            colors = ButtonDefaults.buttonColors(backgroundColor = Color(0xFF3A3F58))
        ) {
            Text("Disconnect", color = Color.White)
        }
    }
}

@Composable
private fun StatusRow(state: BmsUiState) {
    val status = state.error ?: state.alertMessage ?: state.status
    if (status.isBlank()) {
        return
    }
    val color = when {
        state.error != null -> Color(0xFFEF4444)
        state.alertMessage != null -> Color(0xFFF59E0B)
        else -> Color(0xFF94A3B8)
    }
    Surface(
        shape = RoundedCornerShape(16.dp),
        color = color.copy(alpha = 0.12f),
        border = androidx.compose.foundation.BorderStroke(1.dp, color.copy(alpha = 0.4f))
    ) {
        Text(
            text = status,
            modifier = Modifier.padding(horizontal = 14.dp, vertical = 8.dp),
            fontSize = 12.sp,
            color = color,
            maxLines = 2,
            overflow = TextOverflow.Ellipsis
        )
    }
}

@Composable
private fun PermissionCard(onRequestPermissions: () -> Unit) {
    Surface(
        shape = RoundedCornerShape(16.dp),
        color = Color(0x1AEF4444),
        border = androidx.compose.foundation.BorderStroke(1.dp, Color(0x33EF4444))
    ) {
        Column(modifier = Modifier.padding(14.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            Text("Bluetooth permissions required", fontWeight = FontWeight.SemiBold)
            Text("Grant permissions to scan and connect.", fontSize = 12.sp)
            Button(onClick = onRequestPermissions) {
                Text("Grant Permissions")
            }
        }
    }
}

@Composable
private fun InfoBanner(text: String) {
    Surface(
        shape = RoundedCornerShape(16.dp),
        color = Color(0x14667EEA),
        border = androidx.compose.foundation.BorderStroke(1.dp, Color(0x33667EEA))
    ) {
        Text(
            text = text,
            modifier = Modifier.padding(horizontal = 14.dp, vertical = 8.dp),
            fontSize = 12.sp,
            color = Color(0xFFCBD5F5)
        )
    }
}

@Composable
private fun EmptyState() {
    Surface(
        shape = RoundedCornerShape(18.dp),
        color = Color(0x10FFFFFF),
        border = androidx.compose.foundation.BorderStroke(1.dp, Color(0x22FFFFFF))
    ) {
        Column(
            modifier = Modifier
                .fillMaxWidth()
                .padding(18.dp),
            verticalArrangement = Arrangement.spacedBy(6.dp)
        ) {
            Text("No batteries yet", fontWeight = FontWeight.SemiBold)
            Text("Tap Scan to discover nearby BMS devices.", fontSize = 12.sp, color = Color(0xFFA3AED0))
        }
    }
}
@Composable
private fun BatteryList(
    batteries: List<BatteryCardState>,
    onBatteryClick: (BatteryCardState) -> Unit,
    onDisconnect: (String) -> Unit,
    modifier: Modifier = Modifier
) {
    LazyColumn(
        modifier = modifier.fillMaxWidth(),
        verticalArrangement = Arrangement.spacedBy(16.dp)
    ) {
        items(batteries) { battery ->
            BatteryCard(battery, onClick = { onBatteryClick(battery) }, onDisconnect = onDisconnect)
        }
    }
}

@Composable
private fun BatteryCard(
    battery: BatteryCardState,
    onClick: () -> Unit,
    onDisconnect: (String) -> Unit
) {
    val metrics = battery.metrics
    val powerW = metrics?.let { it.packV * it.packA } ?: 0f
    val status = metrics?.let { classifyStatus(it.packA) } ?: "--"
    val eta = if (metrics != null && metrics.packA < -0.15f) {
        fmtEta(metrics.remAh / (-metrics.packA).toDouble())
    } else {
        "--"
    }

    Box(
        modifier = Modifier
            .fillMaxWidth()
            .shadow(12.dp, RoundedCornerShape(24.dp))
            .clip(RoundedCornerShape(24.dp))
            .background(Color(0x14000000))
            .border(1.dp, Color(0x22FFFFFF), RoundedCornerShape(24.dp))
            .clickable { onClick() }
            .padding(18.dp)
    ) {
        Column(verticalArrangement = Arrangement.spacedBy(12.dp)) {
            Row(horizontalArrangement = Arrangement.SpaceBetween, modifier = Modifier.fillMaxWidth()) {
                Column {
                    Text(
                        text = battery.battName,
                        fontSize = 20.sp,
                        fontWeight = FontWeight.Bold,
                        color = Color.White
                    )
                    val modelLine = when {
                        !battery.model.isNullOrBlank() -> "Model: ${battery.model}"
                        battery.name.isNotBlank() -> "Advertised: ${battery.name}"
                        else -> "Model: --"
                    }
                    Text(
                        text = modelLine,
                        fontSize = 12.sp,
                        color = Color(0xFF9CA3AF)
                    )
                }
                StatusBadge(text = battery.statusText)
            }

            Box(modifier = Modifier.fillMaxWidth(), contentAlignment = Alignment.Center) {
                SocGauge(percent = metrics?.soc ?: 0)
            }

            Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                MetricBox(
                    value = metrics?.let { formatValue(it.packV, 2) + " V" } ?: "--",
                    label = "Voltage",
                    modifier = Modifier.weight(1f)
                )
                MetricBox(
                    value = metrics?.let { formatValue(it.packA, 2) + " A" } ?: "--",
                    label = "Current",
                    modifier = Modifier.weight(1f)
                )
            }

            DetailRow(label = "Net Power", value = if (metrics != null) formatValue(powerW, 2) + " W" else "--")
            DetailRow(label = "Battery Status", value = status)
            DetailRow(label = "Remaining Capacity", value = metrics?.let { formatValue(it.remAh, 2) + " Ah" } ?: "--")
            DetailRow(label = "Remaining Time", value = eta)
            DetailRow(
                label = "Temperature",
                value = if (metrics != null && metrics.tempsC.isNotEmpty()) {
                    metrics.tempsC.joinToString(" / ") { formatValue(it, 1) + " C" }
                } else {
                    "--"
                }
            )
            DetailRow(
                label = "Cells",
                value = if (battery.cells.isNotEmpty()) {
                    battery.cells.joinToString(" | ") { "${formatValue(it, 3)}V" }
                } else {
                    "--"
                },
                small = true
            )

            Row(horizontalArrangement = Arrangement.End, modifier = Modifier.fillMaxWidth()) {
                TextButton(onClick = { onDisconnect(battery.address) }) {
                    Text("Disconnect", color = Color(0xFF94A3B8))
                }
            }
        }
    }
}

@Composable
private fun StatusBadge(text: String) {
    val normalized = text.lowercase(Locale.US)
    val color = when {
        normalized.contains("error") -> Color(0xFFEF4444)
        normalized.contains("connected") -> Color(0xFF10B981)
        normalized.contains("reconnecting") -> Color(0xFFF59E0B)
        normalized.contains("connecting") -> Color(0xFF667EEA)
        else -> Color(0xFF94A3B8)
    }
    Surface(
        shape = RoundedCornerShape(12.dp),
        color = color.copy(alpha = 0.15f)
    ) {
        Text(
            text = text,
            modifier = Modifier.padding(horizontal = 10.dp, vertical = 6.dp),
            fontSize = 11.sp,
            color = color,
            fontWeight = FontWeight.SemiBold
        )
    }
}

@Composable
private fun MetricBox(value: String, label: String, modifier: Modifier = Modifier) {
    Surface(
        shape = RoundedCornerShape(14.dp),
        color = Color(0x14FFFFFF),
        border = androidx.compose.foundation.BorderStroke(1.dp, Color(0x22FFFFFF)),
        modifier = modifier
    ) {
        Column(modifier = Modifier.padding(14.dp)) {
            Text(value, fontSize = 20.sp, fontWeight = FontWeight.Bold, color = Color.White)
            Text(label, fontSize = 11.sp, color = Color(0xFF9CA3AF))
        }
    }
}

@Composable
private fun DetailRow(label: String, value: String, small: Boolean = false) {
    Row(
        modifier = Modifier
            .fillMaxWidth()
            .padding(vertical = 6.dp)
            .border(0.5.dp, Color(0x14FFFFFF), RoundedCornerShape(10.dp))
            .padding(horizontal = 10.dp, vertical = 8.dp),
        horizontalArrangement = Arrangement.SpaceBetween
    ) {
        Text(label, fontSize = 12.sp, color = Color(0xFF9CA3AF))
        Text(
            value,
            fontSize = if (small) 11.sp else 12.sp,
            color = Color.White,
            maxLines = 2,
            overflow = TextOverflow.Ellipsis
        )
    }
}

@Composable
private fun SocGauge(percent: Int) {
    val progress = percent.coerceIn(0, 100) / 100f
    val strokeWidth = 14.dp
    val baseColor = Color(0x22FFFFFF)
    val gradient = Brush.sweepGradient(
        listOf(Color(0xFFF093FB), Color(0xFF667EEA), Color(0xFF10B981))
    )

    Box(contentAlignment = Alignment.Center, modifier = Modifier.size(180.dp)) {
        Canvas(modifier = Modifier.size(180.dp)) {
            val diameter = size.minDimension
            val topLeft = Offset((size.width - diameter) / 2, (size.height - diameter) / 2)
            val arcSize = Size(diameter, diameter)
            val startAngle = 135f
            val sweep = 270f
            drawArc(
                color = baseColor,
                startAngle = startAngle,
                sweepAngle = sweep,
                useCenter = false,
                topLeft = topLeft,
                size = arcSize,
                style = Stroke(width = strokeWidth.toPx(), cap = StrokeCap.Round)
            )
            drawArc(
                brush = gradient,
                startAngle = startAngle,
                sweepAngle = sweep * progress,
                useCenter = false,
                topLeft = topLeft,
                size = arcSize,
                style = Stroke(width = strokeWidth.toPx(), cap = StrokeCap.Round)
            )
        }
        Text(
            text = "$percent%",
            fontSize = 32.sp,
            fontWeight = FontWeight.Bold,
            color = Color.White
        )
    }
}

@Composable
private fun DeviceList(
    devices: List<DeviceInfo>,
    onConnect: (DeviceInfo) -> Unit,
    modifier: Modifier = Modifier
) {
    LazyColumn(
        modifier = modifier.fillMaxWidth(),
        verticalArrangement = Arrangement.spacedBy(8.dp)
    ) {
        items(devices) { device ->
            DeviceRow(device, onConnect)
        }
    }
}

@Composable
private fun DeviceRow(device: DeviceInfo, onConnect: (DeviceInfo) -> Unit) {
    Row(
        modifier = Modifier
            .fillMaxWidth()
            .background(Color(0x14FFFFFF), RoundedCornerShape(12.dp))
            .border(1.dp, Color(0x22FFFFFF), RoundedCornerShape(12.dp))
            .padding(12.dp),
        horizontalArrangement = Arrangement.SpaceBetween,
        verticalAlignment = Alignment.CenterVertically
    ) {
        Column {
            Text(text = if (device.name.isBlank()) "(unnamed)" else device.name)
            Text(text = device.address, fontSize = 12.sp, color = Color(0xFF9CA3AF))
        }
        Button(
            onClick = { onConnect(device) },
            colors = ButtonDefaults.buttonColors(backgroundColor = Color(0xFF4C5FE6))
        ) {
            Text("Connect", color = Color.White)
        }
    }
}
@Composable
private fun BatteryDetailDialog(
    battery: BatteryCardState?,
    onDismiss: () -> Unit,
    onApplyThresholds: (BatteryThresholds, Boolean) -> Unit
) {
    if (battery == null) {
        return
    }
    var selectedTab by remember(battery.address) { mutableStateOf(0) }
    val tabs = listOf("History", "Cells", "Alerts")

    AlertDialog(
        onDismissRequest = onDismiss,
        title = {
            Text("${battery.battName} Details", fontWeight = FontWeight.Bold)
        },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(12.dp)) {
                TabRow(selectedTabIndex = selectedTab) {
                    tabs.forEachIndexed { index, title ->
                        Tab(
                            selected = selectedTab == index,
                            onClick = { selectedTab = index },
                            text = { Text(title) }
                        )
                    }
                }
                when (selectedTab) {
                    0 -> HistoryTab(battery)
                    1 -> CellsTab(battery)
                    2 -> AlertsTab(battery, onApplyThresholds)
                }
            }
        },
        confirmButton = {},
        dismissButton = {
            TextButton(onClick = onDismiss) { Text("Close") }
        },
        backgroundColor = Color(0xFF24283A),
        contentColor = Color(0xFFE0E0E0)
    )
}

@Composable
private fun HistoryTab(battery: BatteryCardState) {
    val history = battery.history
    Column(verticalArrangement = Arrangement.spacedBy(12.dp)) {
        HistoryChart(
            title = "Voltage History",
            unit = "V",
            color = Color(0xFF10B981),
            points = history,
            selector = { it.voltage }
        )
        HistoryChart(
            title = "Current History",
            unit = "A",
            color = Color(0xFFEF4444),
            points = history,
            selector = { kotlin.math.abs(it.current) },
            includeZero = true
        )
        HistoryChart(
            title = "SOC History",
            unit = "%",
            color = Color(0xFFE5E7EB),
            points = history,
            selector = { it.soc.toFloat() }
        )
        HistoryChart(
            title = "Temperature History",
            unit = "C",
            color = Color(0xFFF59E0B),
            points = history,
            selector = { it.tempC ?: Float.NaN }
        )
    }
}

@Composable
private fun CellsTab(battery: BatteryCardState) {
    Column(verticalArrangement = Arrangement.spacedBy(12.dp)) {
        SectionCard(title = "Temperature Sensors") {
            if (battery.tempsC.isEmpty()) {
                Text("No temperature data yet.", color = Color(0xFF9CA3AF))
            } else {
                Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    battery.tempsC.forEachIndexed { index, temp ->
                        SensorRow(label = "Sensor ${index + 1}", value = formatValue(temp, 1) + " C")
                    }
                }
            }
        }

        SectionCard(title = "Cell Voltages") {
            if (battery.cells.isEmpty()) {
                Text("No cell data yet.", color = Color(0xFF9CA3AF))
            } else {
                LazyVerticalGrid(
                    columns = GridCells.Adaptive(minSize = 120.dp),
                    horizontalArrangement = Arrangement.spacedBy(10.dp),
                    verticalArrangement = Arrangement.spacedBy(10.dp),
                    modifier = Modifier.height(240.dp)
                ) {
                    itemsIndexed(battery.cells) { index, cell ->
                        CellItem(index = index + 1, value = cell)
                    }
                }
            }
        }
    }
}

@Composable
private fun AlertsTab(battery: BatteryCardState, onApply: (BatteryThresholds, Boolean) -> Unit) {
    var tempEnabled by remember(battery.address) { mutableStateOf(battery.thresholds.tempMaxEnabled) }
    var tempValue by remember(battery.address) { mutableStateOf(battery.thresholds.tempMaxC.toString()) }
    var socEnabled by remember(battery.address) { mutableStateOf(battery.thresholds.socMinEnabled) }
    var socValue by remember(battery.address) { mutableStateOf(battery.thresholds.socMinPct.toString()) }
    var vminEnabled by remember(battery.address) { mutableStateOf(battery.thresholds.voltMinEnabled) }
    var vminValue by remember(battery.address) { mutableStateOf(battery.thresholds.voltMinV.toString()) }
    var vmaxEnabled by remember(battery.address) { mutableStateOf(battery.thresholds.voltMaxEnabled) }
    var vmaxValue by remember(battery.address) { mutableStateOf(battery.thresholds.voltMaxV.toString()) }
    var applyToAll by remember(battery.address) { mutableStateOf(false) }

    Column(verticalArrangement = Arrangement.spacedBy(12.dp)) {
        SectionCard(title = "Alert Thresholds") {
            ThresholdRow(
                label = "Max Temp",
                enabled = tempEnabled,
                value = tempValue,
                suffix = "C",
                onEnabledChange = { tempEnabled = it },
                onValueChange = { tempValue = it }
            )
            ThresholdRow(
                label = "Min SOC",
                enabled = socEnabled,
                value = socValue,
                suffix = "%",
                onEnabledChange = { socEnabled = it },
                onValueChange = { socValue = it }
            )
            ThresholdRow(
                label = "Min Voltage",
                enabled = vminEnabled,
                value = vminValue,
                suffix = "V",
                onEnabledChange = { vminEnabled = it },
                onValueChange = { vminValue = it }
            )
            ThresholdRow(
                label = "Max Voltage",
                enabled = vmaxEnabled,
                value = vmaxValue,
                suffix = "V",
                onEnabledChange = { vmaxEnabled = it },
                onValueChange = { vmaxValue = it }
            )

            Row(verticalAlignment = Alignment.CenterVertically) {
                Checkbox(checked = applyToAll, onCheckedChange = { applyToAll = it })
                Text("Apply to all batteries")
            }

            Button(
                onClick = {
                    val thresholds = BatteryThresholds(
                        tempMaxEnabled = tempEnabled,
                        tempMaxC = tempValue.toFloatOrNull() ?: battery.thresholds.tempMaxC,
                        socMinEnabled = socEnabled,
                        socMinPct = socValue.toFloatOrNull() ?: battery.thresholds.socMinPct,
                        voltMinEnabled = vminEnabled,
                        voltMinV = vminValue.toFloatOrNull() ?: battery.thresholds.voltMinV,
                        voltMaxEnabled = vmaxEnabled,
                        voltMaxV = vmaxValue.toFloatOrNull() ?: battery.thresholds.voltMaxV
                    )
                    onApply(thresholds, applyToAll)
                },
                colors = ButtonDefaults.buttonColors(backgroundColor = Color(0xFF667EEA))
            ) {
                Text("Apply Thresholds", color = Color.White)
            }
        }
    }
}

@Composable
private fun SectionCard(title: String, content: @Composable () -> Unit) {
    Surface(
        shape = RoundedCornerShape(16.dp),
        color = Color(0x12FFFFFF),
        border = androidx.compose.foundation.BorderStroke(1.dp, Color(0x22FFFFFF))
    ) {
        Column(modifier = Modifier.padding(14.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
            Text(title, fontWeight = FontWeight.SemiBold)
            content()
        }
    }
}

@Composable
private fun SensorRow(label: String, value: String) {
    Row(
        modifier = Modifier.fillMaxWidth(),
        horizontalArrangement = Arrangement.SpaceBetween
    ) {
        Text(label, color = Color(0xFF9CA3AF))
        Text(value, fontWeight = FontWeight.SemiBold, color = Color.White)
    }
}

@Composable
private fun CellItem(index: Int, value: Float) {
    Surface(
        shape = RoundedCornerShape(12.dp),
        color = Color(0x1410B981),
        border = androidx.compose.foundation.BorderStroke(1.dp, Color(0x3322C55E))
    ) {
        Column(
            modifier = Modifier.padding(12.dp),
            horizontalAlignment = Alignment.CenterHorizontally
        ) {
            Text("Cell $index", fontSize = 11.sp, color = Color(0xFF10B981))
            Text(formatValue(value, 3) + " V", fontWeight = FontWeight.Bold, color = Color.White)
        }
    }
}

@Composable
private fun ThresholdRow(
    label: String,
    enabled: Boolean,
    value: String,
    suffix: String,
    onEnabledChange: (Boolean) -> Unit,
    onValueChange: (String) -> Unit
) {
    Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Checkbox(checked = enabled, onCheckedChange = onEnabledChange)
            Text(label)
        }
        OutlinedTextField(
            value = value,
            onValueChange = onValueChange,
            modifier = Modifier.fillMaxWidth(),
            label = { Text("Value ($suffix)") }
        )
    }
}
@Composable
private fun HistoryChart(
    title: String,
    unit: String,
    color: Color,
    points: List<HistoryPoint>,
    selector: (HistoryPoint) -> Float,
    includeZero: Boolean = false
) {
    val filtered = points.filter { selector(it).isFinite() }
    val background = Color(0x12000000)

    Surface(
        shape = RoundedCornerShape(16.dp),
        color = background,
        border = androidx.compose.foundation.BorderStroke(1.dp, Color(0x22FFFFFF))
    ) {
        Column(modifier = Modifier.padding(12.dp)) {
            Text(title, fontWeight = FontWeight.SemiBold)
            Spacer(modifier = Modifier.height(8.dp))
            if (filtered.isEmpty()) {
                Text("No history yet", color = Color(0xFF9CA3AF), fontSize = 12.sp)
            } else {
                val series = toSeries(filtered, selector)
                SimpleLineChart(series, color, includeZero)
                Text("Unit: $unit", fontSize = 11.sp, color = Color(0xFF9CA3AF))
            }
        }
    }
}

private fun toSeries(points: List<HistoryPoint>, selector: (HistoryPoint) -> Float): List<Pair<Float, Float>> {
    val start = points.first().timestampSec
    return points.map {
        val x = (it.timestampSec - start).toFloat() / 3600f
        val y = selector(it)
        x to y
    }
}

@Composable
private fun SimpleLineChart(series: List<Pair<Float, Float>>, color: Color, includeZero: Boolean) {
    val seriesY = series.map { it.second }
    val minY = min(seriesY.minOrNull() ?: 0f, if (includeZero) 0f else Float.MAX_VALUE)
    val maxY = max(seriesY.maxOrNull() ?: 1f, if (includeZero) 0f else Float.MIN_VALUE)
    val minX = series.firstOrNull()?.first ?: 0f
    val maxX = series.lastOrNull()?.first ?: minX + 1f

    Canvas(
        modifier = Modifier
            .fillMaxWidth()
            .height(140.dp)
    ) {
        val padding = 12.dp.toPx()
        val width = size.width - padding * 2
        val height = size.height - padding * 2
        if (width <= 0f || height <= 0f) {
            return@Canvas
        }

        val gridColor = Color(0x22FFFFFF)
        val gridSteps = 4
        for (i in 0..gridSteps) {
            val y = padding + (height / gridSteps) * i
            drawLine(
                color = gridColor,
                start = Offset(padding, y),
                end = Offset(padding + width, y),
                strokeWidth = 1.dp.toPx()
            )
        }

        val rangeX = if (maxX - minX == 0f) 1f else maxX - minX
        val rangeY = max(1f, maxY - minY)

        val path = Path()
        series.forEachIndexed { index, point ->
            val x = padding + ((point.first - minX) / rangeX) * width
            val y = padding + height - ((point.second - minY) / rangeY) * height
            if (index == 0) {
                path.moveTo(x, y)
            } else {
                path.lineTo(x, y)
            }
        }

        drawPath(
            path = path,
            color = color,
            style = Stroke(width = 2.5.dp.toPx(), cap = StrokeCap.Round, join = StrokeJoin.Round)
        )
    }
}

@Composable
private fun SettingsDialog(
    settings: BmsSettings,
    onDismiss: () -> Unit,
    onSave: (BmsSettings) -> Unit
) {
    var scanSeconds by remember { mutableStateOf(settings.scanSeconds.toString()) }
    var frameInterval by remember { mutableStateOf(settings.frameIntervalMs.toString()) }
    var pollInterval by remember { mutableStateOf(settings.pollIntervalMs.toString()) }
    var maxConnections by remember { mutableStateOf(settings.maxConnections.toString()) }

    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text("Settings", fontWeight = FontWeight.Bold) },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                OutlinedTextField(
                    value = scanSeconds,
                    onValueChange = { scanSeconds = it },
                    label = { Text("Scan duration (seconds)") },
                    modifier = Modifier.fillMaxWidth()
                )
                OutlinedTextField(
                    value = frameInterval,
                    onValueChange = { frameInterval = it },
                    label = { Text("Frame interval (ms)") },
                    modifier = Modifier.fillMaxWidth()
                )
                OutlinedTextField(
                    value = pollInterval,
                    onValueChange = { pollInterval = it },
                    label = { Text("Poll interval (ms)") },
                    modifier = Modifier.fillMaxWidth()
                )
                OutlinedTextField(
                    value = maxConnections,
                    onValueChange = { maxConnections = it },
                    label = { Text("Max connections") },
                    modifier = Modifier.fillMaxWidth()
                )
            }
        },
        confirmButton = {
            Button(onClick = {
                val newSettings = BmsSettings(
                    scanSeconds = scanSeconds.toIntOrNull() ?: settings.scanSeconds,
                    frameIntervalMs = frameInterval.toLongOrNull() ?: settings.frameIntervalMs,
                    pollIntervalMs = pollInterval.toLongOrNull() ?: settings.pollIntervalMs,
                    maxConnections = maxConnections.toIntOrNull() ?: settings.maxConnections
                )
                onSave(newSettings)
            }) {
                Text("Save")
            }
        },
        dismissButton = {
            TextButton(onClick = onDismiss) { Text("Cancel") }
        },
        backgroundColor = Color(0xFF24283A),
        contentColor = Color(0xFFE0E0E0)
    )
}

private fun formatValue(value: Float, decimals: Int): String {
    val format = "%.${decimals}f"
    return String.format(Locale.US, format, value)
}

@Composable
private fun BmsTheme(content: @Composable () -> Unit) {
    val colors = darkColors(
        primary = Color(0xFF667EEA),
        primaryVariant = Color(0xFF764BA2),
        secondary = Color(0xFF10B981),
        background = Color(0xFF1A1D29),
        surface = Color(0xFF1F2333),
        onPrimary = Color.White,
        onSecondary = Color.White,
        onBackground = Color(0xFFE0E0E0),
        onSurface = Color(0xFFE0E0E0),
        error = Color(0xFFEF4444)
    )
    MaterialTheme(colors = colors, content = content)
}

private fun runtimePermissions(): Array<String> {
    return if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
        arrayOf(
            Manifest.permission.BLUETOOTH_SCAN,
            Manifest.permission.BLUETOOTH_CONNECT
        )
    } else {
        arrayOf(Manifest.permission.ACCESS_FINE_LOCATION)
    }
}

private fun hasBlePermissions(context: Context): Boolean {
    val perms = runtimePermissions()
    return perms.all {
        ContextCompat.checkSelfPermission(context, it) == PackageManager.PERMISSION_GRANTED
    }
}
