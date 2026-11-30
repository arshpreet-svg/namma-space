package com.vortex.capture

import android.content.Context
import android.graphics.*
import android.view.View

/**
 * Vortex HUD: status pill, live stats, coaching hint, plan-view minimap with coverage,
 * marker indicator, and the end-of-take verdict card.
 */
class HudView(ctx: Context) : View(ctx) {
    enum class Phase { WARMUP, READY, START_MARKER, RECORDING, END_MARKER, VERDICT }

    @Volatile var phase = Phase.WARMUP
    @Volatile var status = "Starting ARCore..."
    @Volatile var hint: String? = null
    @Volatile var elapsedS = 0f
    @Volatile var trackedPct = 0f
    @Volatile var fps = 0f
    @Volatile var jumps = 0
    @Volatile var distM = 0f
    @Volatile var covPct = 0f
    @Volatile var markerSeen = false
    @Volatile var tracking = false
    @Volatile var verdict: Exporter.Verdict? = null
    @Volatile var exportedTo: String? = null
    var coverage: CoverageMap? = null
    @Volatile var cam: FloatArray? = null

    private val dp = resources.displayMetrics.density
    private val CYAN = Color.parseColor("#22D3EE"); private val RED = Color.parseColor("#F43F5E")
    private val AMBER = Color.parseColor("#F59E0B"); private val GREEN = Color.parseColor("#34D399")
    private val PANEL = Color.argb(185, 8, 12, 22)
    private val p = Paint(Paint.ANTI_ALIAS_FLAG)
    private val txt = Paint(Paint.ANTI_ALIAS_FLAG).apply { color = Color.WHITE; typeface = Typeface.create("sans-serif-medium", Typeface.NORMAL) }
    private val mono = Paint(Paint.ANTI_ALIAS_FLAG).apply { color = Color.argb(230, 220, 230, 240); typeface = Typeface.MONOSPACE }

    override fun onDraw(c: Canvas) {
        val w = width.toFloat(); val h = height.toFloat()
        // top bar
        p.color = PANEL; c.drawRoundRect(16 * dp, 16 * dp, w - 16 * dp, 64 * dp, 14 * dp, 14 * dp, p)
        txt.textSize = 18 * dp; txt.color = CYAN
        c.drawText("VORTEX", 32 * dp, 47 * dp, txt)
        txt.color = Color.WHITE; txt.textSize = 15 * dp
        c.drawText(status, 120 * dp, 46 * dp, txt)
        // tracking dot
        p.color = if (tracking) GREEN else RED
        c.drawCircle(w - 40 * dp, 40 * dp, 8 * dp, p)
        if (phase == Phase.RECORDING || phase == Phase.END_MARKER) {
            p.color = RED; c.drawCircle(w - 66 * dp, 40 * dp, 6 * dp, p)
            txt.color = Color.WHITE; txt.textSize = 15 * dp
            val tm = "%02d:%02d".format(elapsedS.toInt() / 60, elapsedS.toInt() % 60)
            c.drawText(tm, w - 130 * dp, 46 * dp, txt)
        }
        // stats column
        if (phase == Phase.RECORDING || phase == Phase.END_MARKER) {
            val x = 16 * dp; var y = 80 * dp
            p.color = PANEL; c.drawRoundRect(x, y, x + 190 * dp, y + 128 * dp, 12 * dp, 12 * dp, p)
            mono.textSize = 13 * dp; y += 24 * dp
            fun row(k: String, v: String, col: Int) {
                mono.color = Color.argb(170, 200, 210, 220); c.drawText(k, x + 14 * dp, y, mono)
                mono.color = col; c.drawText(v, x + 110 * dp, y, mono); y += 24 * dp
            }
            row("tracked", "%.0f%%".format(trackedPct), if (trackedPct > 90) GREEN else AMBER)
            row("fps", "%.0f".format(fps), if (fps > 26) GREEN else AMBER)
            row("jumps", "$jumps", if (jumps == 0) GREEN else RED)
            row("walked", "%.1f m".format(distM), Color.WHITE)
            row("3-side", "%.0f%%".format(covPct), if (covPct > 40) GREEN else AMBER)
        }
        drawMinimap(c, w, h)
        // marker indicator
        if (phase == Phase.START_MARKER || phase == Phase.END_MARKER) {
            val s = if (markerSeen) "Marker locked" else "Point at the ArUco marker"
            banner(c, w, h * 0.42f, s, if (markerSeen) GREEN else AMBER)
        }
        hint?.let { if (phase == Phase.RECORDING) banner(c, w, h - 150 * dp, it, AMBER) }
        verdict?.let { drawVerdict(c, w, h, it) }
    }

    private fun banner(c: Canvas, w: Float, y: Float, s: String, col: Int) {
        txt.textSize = 17 * dp; val tw = txt.measureText(s)
        p.color = PANEL; c.drawRoundRect((w - tw) / 2 - 20 * dp, y - 30 * dp, (w + tw) / 2 + 20 * dp, y + 12 * dp, 20 * dp, 20 * dp, p)
        p.color = col; c.drawRoundRect((w - tw) / 2 - 20 * dp, y - 30 * dp, (w - tw) / 2 - 14 * dp, y + 12 * dp, 3 * dp, 3 * dp, p)
        txt.color = Color.WHITE; c.drawText(s, (w - tw) / 2, y - 3 * dp, txt)
    }

    private fun drawMinimap(c: Canvas, w: Float, h: Float) {
        val cov = coverage ?: return
        if (cov.path.isEmpty()) return
        val size = 170 * dp; val x0 = w - size - 16 * dp; val y0 = 80 * dp
        p.color = PANEL; c.drawRoundRect(x0, y0, x0 + size, y0 + size, 12 * dp, 12 * dp, p)
        val pts = cov.path
        var minX = pts.minOf { it[0] }; var maxX = pts.maxOf { it[0] }
        var minZ = pts.minOf { it[1] }; var maxZ = pts.maxOf { it[1] }
        val span = maxOf(maxX - minX, maxZ - minZ, 4f) * 1.2f
        val cx = (minX + maxX) / 2; val cz = (minZ + maxZ) / 2
        val sc = (size - 20 * dp) / span
        fun mx(x: Float) = x0 + size / 2 + (x - cx) * sc
        fun mz(z: Float) = y0 + size / 2 + (z - cz) * sc
        // cells, coloured by number of headings seen
        for ((k, mask) in cov.cells) {
            val ix = (k shr 32).toInt(); val iz = k.toInt()
            val n = Integer.bitCount(mask)
            p.color = when { n >= 3 -> Color.argb(150, 52, 211, 153); n == 2 -> Color.argb(130, 245, 158, 11); else -> Color.argb(110, 244, 63, 94) }
            c.drawRect(mx(ix * cov.cell), mz(iz * cov.cell), mx((ix + 1) * cov.cell), mz((iz + 1) * cov.cell), p)
        }
        p.color = CYAN; p.strokeWidth = 2 * dp
        for (i in 1 until pts.size) c.drawLine(mx(pts[i - 1][0]), mz(pts[i - 1][1]), mx(pts[i][0]), mz(pts[i][1]), p)
        cov.start?.let { p.color = Color.WHITE; c.drawCircle(mx(it[0]), mz(it[2]), 5 * dp, p) }
        cam?.let { p.color = CYAN; c.drawCircle(mx(it[0]), mz(it[2]), 6 * dp, p) }
        mono.textSize = 10 * dp; mono.color = Color.argb(170, 200, 210, 220)
        c.drawText("coverage  ■3+ ■2 ■1 dirs", x0 + 10 * dp, y0 + size - 8 * dp, mono)
    }

    private fun drawVerdict(c: Canvas, w: Float, h: Float, v: Exporter.Verdict) {
        val cw = minOf(w - 64 * dp, 560 * dp); val x0 = (w - cw) / 2
        val lines = v.reasons.take(5)
        val ch = (130 + lines.size * 24 + (if (exportedTo != null) 30 else 0)) * dp
        val y0 = (h - ch) / 2
        p.color = Color.argb(235, 8, 12, 22); c.drawRoundRect(x0, y0, x0 + cw, y0 + ch, 18 * dp, 18 * dp, p)
        val col = if (!v.pass) RED else if (v.reasons.isEmpty()) GREEN else AMBER
        p.color = col; c.drawRoundRect(x0, y0, x0 + cw, y0 + 6 * dp, 3 * dp, 3 * dp, p)
        txt.textSize = 22 * dp; txt.color = col
        c.drawText(v.headline, x0 + 24 * dp, y0 + 48 * dp, txt)
        txt.textSize = 15 * dp; txt.color = Color.argb(220, 225, 230, 240)
        var y = y0 + 84 * dp
        for (l in lines) { c.drawText("• $l", x0 + 24 * dp, y, txt); y += 24 * dp }
        exportedTo?.let { txt.color = CYAN; c.drawText("Saved: $it", x0 + 24 * dp, y + 8 * dp, txt) }
    }
}
