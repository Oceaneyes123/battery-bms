package com.bms.mobile.ble

import java.nio.charset.Charset
import kotlin.math.roundToInt

const val CHAR_NOTIFY_UUID = "0000ff01-0000-1000-8000-00805f9b34fb"
const val CHAR_WRITE_UUID = "0000ff02-0000-1000-8000-00805f9b34fb"

val POLL_FRAMES: List<ByteArray> = listOf(
    byteArrayOf(0xDD.toByte(), 0xA5.toByte(), 0x03, 0x00, 0xFF.toByte(), 0xFD.toByte(), 0x77.toByte()),
    byteArrayOf(0xDD.toByte(), 0xA5.toByte(), 0x04, 0x00, 0xFF.toByte(), 0xFC.toByte(), 0x77.toByte()),
    byteArrayOf(0xDD.toByte(), 0xA5.toByte(), 0x05, 0x00, 0xFF.toByte(), 0xFB.toByte(), 0x77.toByte())
)

sealed class BmsPacket {
    data class Model(val text: String) : BmsPacket()
    data class Cells(val cellsV: List<Float>) : BmsPacket()
    data class Basic(val data: BasicData) : BmsPacket()
    data object Unknown : BmsPacket()
}

data class BasicData(
    val packV: Float,
    val packA: Float,
    val remAh: Float,
    val nomAh: Float,
    val cycles: Int,
    val prodDate: String,
    val version: String,
    val soc: Int,
    val cellCount: Int,
    val tempsC: List<Float>
)

fun fmtEta(hours: Double): String {
    if (hours <= 0.0 || hours.isNaN()) {
        return "--"
    }
    val totalMinutes = (hours * 60.0).roundToInt()
    val h = totalMinutes / 60
    val m = totalMinutes % 60
    if (h >= 24) {
        val d = h / 24
        val h2 = h % 24
        return "${d}d ${h2}h ${m}m"
    }
    return "${h}h ${m}m"
}

fun classifyStatus(currentA: Float, deadbandA: Float = 0.15f): String {
    return when {
        currentA > deadbandA -> "Charging"
        currentA < -deadbandA -> "In Use"
        else -> "Standby"
    }
}

class FrameAssembler {
    private val buf = ArrayList<Byte>()

    fun feed(chunk: ByteArray): List<ByteArray> {
        for (b in chunk) {
            buf.add(b)
        }
        val frames = ArrayList<ByteArray>()

        while (true) {
            if (buf.isEmpty()) {
                break
            }

            val start = indexOf(buf, 0xDD.toByte(), 0)
            if (start < 0) {
                buf.clear()
                break
            }
            if (start > 0) {
                buf.subList(0, start).clear()
            }

            val end77 = indexOf(buf, 0x77.toByte(), 1)
            if (end77 < 0) {
                val nextDd = indexOf(buf, 0xDD.toByte(), 1)
                if (nextDd > 0) {
                    buf.subList(0, nextDd).clear()
                }
                break
            }

            val nextDd = indexOf(buf, 0xDD.toByte(), 1)
            if (nextDd >= 0 && nextDd < end77) {
                buf.subList(0, nextDd).clear()
                continue
            }

            val frame = buf.subList(0, end77 + 1).toByteArray()
            buf.subList(0, end77 + 1).clear()
            frames.add(frame)
        }

        return frames
    }

    private fun indexOf(data: List<Byte>, value: Byte, start: Int): Int {
        for (i in start until data.size) {
            if (data[i] == value) {
                return i
            }
        }
        return -1
    }
}

fun parseFrame(frame: ByteArray): Pair<Int, ByteArray>? {
    if (frame.size < 8 || frame[0] != 0xDD.toByte() || frame.last() != 0x77.toByte()) {
        return null
    }
    val cmd = frame[1].toInt() and 0xFF
    val ln = frame[3].toInt() and 0xFF
    val dataEnd = 4 + ln
    if (dataEnd + 2 > frame.size - 1) {
        return null
    }
    val data = frame.copyOfRange(4, dataEnd)
    return cmd to data
}

fun decode(cmd: Int, data: ByteArray): BmsPacket {
    return when (cmd) {
        0x05 -> {
            val text = data.toString(Charset.forName("US-ASCII")).trim()
            BmsPacket.Model(text)
        }
        0x04 -> {
            if (data.size % 2 != 0) {
                BmsPacket.Cells(emptyList())
            } else {
                val cellsMv = ArrayList<Float>()
                var i = 0
                while (i < data.size) {
                    val mv = u16be(data[i], data[i + 1])
                    cellsMv.add(mv / 1000.0f)
                    i += 2
                }
                BmsPacket.Cells(cellsMv)
            }
        }
        0x03 -> {
            if (data.size < 23) {
                BmsPacket.Unknown
            } else {
                val packV = u16be(data[0], data[1]) / 100.0f
                val packA = s16be(data[2], data[3]) / 100.0f
                val remAh = u16be(data[4], data[5]) / 100.0f
                val nomAh = u16be(data[6], data[7]) / 100.0f
                val cycles = u16be(data[8], data[9])
                val (y, m, d) = decodeProdDate(u16be(data[10], data[11]))

                val versionRaw = data[18].toInt() and 0xFF
                val version = "${(versionRaw shr 4) and 0x0F}.${versionRaw and 0x0F}"

                val soc = data[19].toInt() and 0xFF
                val cellCount = data[21].toInt() and 0xFF
                val tempSensors = data[22].toInt() and 0xFF

                val temps = ArrayList<Float>()
                var idx = 23
                for (i in 0 until tempSensors) {
                    if (idx + 1 >= data.size) {
                        break
                    }
                    val tRaw = u16be(data[idx], data[idx + 1])
                    temps.add((tRaw / 10.0f) - 273.15f)
                    idx += 2
                }

                BmsPacket.Basic(
                    BasicData(
                        packV = packV,
                        packA = packA,
                        remAh = remAh,
                        nomAh = nomAh,
                        cycles = cycles,
                        prodDate = String.format("%04d-%02d-%02d", y, m, d),
                        version = version,
                        soc = soc,
                        cellCount = cellCount,
                        tempsC = temps
                    )
                )
            }
        }
        else -> BmsPacket.Unknown
    }
}

private fun u16be(b0: Byte, b1: Byte): Int {
    return ((b0.toInt() and 0xFF) shl 8) or (b1.toInt() and 0xFF)
}

private fun s16be(b0: Byte, b1: Byte): Float {
    val v = u16be(b0, b1)
    val signed = if (v >= 32768) v - 65536 else v
    return signed.toFloat()
}

private fun decodeProdDate(raw: Int): Triple<Int, Int, Int> {
    val year = 2000 + ((raw shr 9) and 0x7F)
    val month = (raw shr 5) and 0x0F
    val day = raw and 0x1F
    return Triple(year, month, day)
}
