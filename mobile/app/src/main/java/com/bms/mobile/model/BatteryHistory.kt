package com.bms.mobile.model

class BatteryHistory(maxHours: Float = 8.0f) {
    private val maxSeconds = (maxHours * 3600.0f).toLong()
    private val points = ArrayList<HistoryPoint>()

    fun add(point: HistoryPoint) {
        points.add(point)
        prune(point.timestampSec)
    }

    private fun prune(nowSec: Long) {
        val cutoff = nowSec - maxSeconds
        var idx = 0
        while (idx < points.size && points[idx].timestampSec < cutoff) {
            idx += 1
        }
        if (idx > 0) {
            points.subList(0, idx).clear()
        }
    }

    fun snapshot(): List<HistoryPoint> = points.toList()
}
