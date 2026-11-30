package com.vortex.capture

import kotlin.math.atan2
import kotlin.math.floor
import kotlin.math.PI

/**
 * Plan-view coverage on a 0.5 m grid, and live SOP v2 coaching.
 * Each visited cell records which of 8 compass sectors the camera has looked toward,
 * so a forward-only walk (the main cause of empty room sides) is detected while filming.
 */
class CoverageMap {
    val cell = 0.5f
    val cells = HashMap<Long, Int>()            // key -> bitmask of seen headings
    val path = ArrayList<FloatArray>()          // x,z samples for the minimap
    var start: FloatArray? = null; private set
    private var distSinceSideLook = 0f
    private var lastXZ: FloatArray? = null
    private var walkHeading = Float.NaN

    fun key(x: Float, z: Float): Long = (floor(x / cell).toLong() shl 32) or (floor(z / cell).toLong() and 0xffffffffL)

    /** t = camera position, fwd = camera forward (world). */
    fun update(t: FloatArray, fwd: FloatArray) {
        val x = t[0]; val z = t[2]
        if (start == null) start = floatArrayOf(x, t[1], z)
        val look = atan2(fwd[0], -fwd[2])
        val sector = (((look + PI) / (2 * PI) * 8).toInt()).coerceIn(0, 7)
        val k = key(x, z)
        cells[k] = (cells[k] ?: 0) or (1 shl sector)
        val l = lastXZ
        if (l == null || QualityMonitor.dist(floatArrayOf(x, 0f, z), floatArrayOf(l[0], 0f, l[1])) > 0.1f) {
            if (l != null) {
                val step = QualityMonitor.dist(floatArrayOf(x, 0f, z), floatArrayOf(l[0], 0f, l[1]))
                walkHeading = atan2(x - l[0], -(z - l[1]))
                distSinceSideLook += step
            }
            path += floatArrayOf(x, z); lastXZ = floatArrayOf(x, z)
        }
        // a side-look = camera at >= 40 degrees from the walking direction
        if (!walkHeading.isNaN()) {
            var d = abs(look - walkHeading); if (d > PI) d = (2 * PI - d).toFloat()
            if (d > 0.7f) distSinceSideLook = 0f
        }
    }

    fun distanceToStart(t: FloatArray): Float {
        val s = start ?: return 0f
        return QualityMonitor.dist(floatArrayOf(t[0], 0f, t[2]), floatArrayOf(s[0], 0f, s[2]))
    }

    /** Fraction of visited cells seen from at least 3 headings (SOP: "seen from 3 sides"). */
    val wellCoveredPct: Float
        get() = if (cells.isEmpty()) 0f else 100f * cells.values.count { Integer.bitCount(it) >= 3 } / cells.size

    /** The single most useful instruction right now, or null. */
    fun hint(elapsedS: Float): String? = when {
        distSinceSideLook > 2.0f -> "Pause and pan 45° toward the wall, then back"
        elapsedS > 75 && start != null && path.size > 20 -> "Head back to the start marker to close the loop"
        else -> null
    }

    private fun abs(f: Float) = if (f < 0) -f else f
}
