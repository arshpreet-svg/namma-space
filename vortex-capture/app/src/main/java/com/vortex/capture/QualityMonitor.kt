package com.vortex.capture

import kotlin.math.acos
import kotlin.math.abs
import kotlin.math.min
import kotlin.math.sqrt

/**
 * Live take quality: tracking gaps, implausible pose jumps, frame rate.
 * Limits are for a person walking with a phone (SOP v2 pace is ~0.5 m/s).
 */
class QualityMonitor {
    data class Jump(val frame: Int, val speed: Float, val rotRate: Float)
    data class Gap(val startNs: Long, val endNs: Long)

    var frames = 0; private set
    var trackedFrames = 0; private set
    val jumps = mutableListOf<Jump>()
    val gaps = mutableListOf<Gap>()
    var pathLengthM = 0f; private set
    private var firstNs = 0L; private var lastNs = 0L
    private var lastT: FloatArray? = null; private var lastQ: FloatArray? = null; private var lastTrackNs = 0L
    private var gapStart = -1L

    fun update(frame: Int, tsNs: Long, tracking: Boolean, t: FloatArray, q: FloatArray) {
        if (frames == 0) firstNs = tsNs
        frames++; lastNs = tsNs
        if (!tracking) {
            if (gapStart < 0) gapStart = tsNs
            return
        }
        if (gapStart >= 0) { gaps += Gap(gapStart, tsNs); gapStart = -1 }
        trackedFrames++
        val pt = lastT; val pq = lastQ
        if (pt != null && pq != null) {
            val dt = (tsNs - lastTrackNs) / 1e9f
            if (dt > 0) {
                val d = dist(t, pt)
                val ang = 2f * acos(min(1f, abs(q[0] * pq[0] + q[1] * pq[1] + q[2] * pq[2] + q[3] * pq[3])))
                val v = d / dt; val w = ang / dt
                if (v > MAX_SPEED || w > MAX_ROT) jumps += Jump(frame, v, w) else pathLengthM += d
            }
        }
        lastT = t.copyOf(); lastQ = q.copyOf(); lastTrackNs = tsNs
    }

    fun finish() { if (gapStart >= 0) { gaps += Gap(gapStart, lastNs); gapStart = -1 } }

    val durationS get() = (lastNs - firstNs) / 1e9f
    val fps get() = if (durationS > 0) (frames - 1) / durationS else 0f
    val trackedPct get() = if (frames > 0) 100f * trackedFrames / frames else 0f
    val longestGapS get() = gaps.maxOfOrNull { (it.endNs - it.startNs) / 1e9f } ?: 0f

    companion object {
        const val MAX_SPEED = 2.5f        // m/s: faster than a walk = tracking jump
        const val MAX_ROT = 3.5f          // rad/s: faster than a deliberate pan = jump
        const val FILLABLE_GAP_S = 0.5f   // shorter gaps are interpolated on export
        fun dist(a: FloatArray, b: FloatArray): Float {
            val x = a[0] - b[0]; val y = a[1] - b[1]; val z = a[2] - b[2]
            return sqrt(x * x + y * y + z * z)
        }
    }
}
