package com.vortex.capture

import android.content.ContentValues
import android.content.Context
import android.os.Build
import android.provider.MediaStore
import java.io.File
import java.util.zip.ZipEntry
import java.util.zip.ZipOutputStream

/** Verdict, session summary, and one-tap ZIP export to Downloads/Vortex/. */
object Exporter {
    data class Verdict(val pass: Boolean, val headline: String, val reasons: List<String>)

    fun verdict(q: QualityMonitor, cov: CoverageMap, startMarker: Boolean, endMarker: Boolean, loopGapM: Float): Verdict {
        val bad = mutableListOf<String>(); val warn = mutableListOf<String>()
        if (q.durationS < 20) bad += "Only %.0f s long (aim for 90-150 s per zone)".format(q.durationS)
        if (q.trackedPct < 85) bad += "Tracking held for only %.0f%% of frames".format(q.trackedPct)
        if (q.longestGapS > 3) bad += "Lost tracking for %.1f s in one stretch".format(q.longestGapS)
        if (q.jumps.size > 3) bad += "${q.jumps.size} tracking jumps"
        if (q.fps < 24) warn += "Recorded at %.0f fps (target 30)".format(q.fps)
        if (!startMarker) warn += "Start marker not seen: no independent scale check"
        if (!endMarker) warn += "End marker not seen: loop closure not confirmed"
        if (loopGapM > 0.5f) warn += "Ended %.1f m from the start point".format(loopGapM)
        if (cov.wellCoveredPct < 30) warn += "Only %.0f%% of areas seen from 3+ directions".format(cov.wellCoveredPct)
        val pass = bad.isEmpty()
        val head = when {
            !pass -> "Record this one again"
            warn.isEmpty() -> "Clean take: ready for reconstruction"
            else -> "Usable take, with notes"
        }
        return Verdict(pass, head, bad + warn)
    }

    fun writeSummary(dir: File, q: QualityMonitor, cov: CoverageMap, v: Verdict, writer: SessionWriter,
                     imuSamples: Int, startMarker: MarkerCheck.Hit?, endMarker: MarkerCheck.Hit?, loopGapM: Float) {
        fun s(x: String) = "\"" + x.replace("\"", "'") + "\""
        val json = """{
 "format": "vortex-session/1",
 "app": "Vortex Capture ${BuildConfigShim.VERSION}",
 "device": ${s(Build.MANUFACTURER + " " + Build.MODEL)},
 "android_sdk": ${Build.VERSION.SDK_INT},
 "duration_s": ${"%.2f".format(q.durationS)},
 "frames": ${q.frames},
 "frames_saved": ${writer.written.get()},
 "frames_dropped": ${writer.dropped.get()},
 "fps": ${"%.2f".format(q.fps)},
 "tracked_pct": ${"%.1f".format(q.trackedPct)},
 "path_length_m": ${"%.2f".format(q.pathLengthM)},
 "pose_jumps": [${q.jumps.joinToString(",") { "{\"frame\":${it.frame},\"speed_m_s\":${"%.2f".format(it.speed)},\"rot_rad_s\":${"%.2f".format(it.rotRate)}}" }}],
 "tracking_gaps_s": [${q.gaps.joinToString(",") { "%.2f".format((it.endNs - it.startNs) / 1e9f) }}],
 "fillable_gap_s": ${QualityMonitor.FILLABLE_GAP_S},
 "imu_samples": $imuSamples,
 "coverage_cells": ${cov.cells.size},
 "coverage_3dir_pct": ${"%.1f".format(cov.wellCoveredPct)},
 "marker_start": ${startMarker?.let { "{\"id\":${it.id}}" } ?: "null"},
 "marker_end": ${endMarker?.let { "{\"id\":${it.id}}" } ?: "null"},
 "loop_gap_m": ${"%.2f".format(loopGapM)},
 "verdict": {"pass": ${v.pass}, "headline": ${s(v.headline)}, "reasons": [${v.reasons.joinToString(",") { s(it) }}]},
 "namma_space": "python -m bench.harness --clip <session>/frames/%06d.jpg --backend vggt --n-keyframes 128 --camera-height 1.35 --save-views --out <run>"
}
"""
        File(dir, "vortex_session.json").writeText(json)
    }

    /** Zip the session into Downloads/Vortex/<name>.zip (MediaStore on Android 10+). Returns a display path. */
    fun exportZip(ctx: Context, dir: File): String {
        val name = dir.name + ".zip"
        val files = dir.walkTopDown().filter { it.isFile }.sortedBy { it.path }.toList()
        fun zipTo(out: java.io.OutputStream) = ZipOutputStream(out.buffered()).use { z ->
            for (f in files) {
                val e = ZipEntry(dir.name + "/" + f.relativeTo(dir).path)
                if (f.extension == "jpg") { e.method = ZipEntry.DEFLATED; z.setLevel(0) } else z.setLevel(6)
                z.putNextEntry(e); f.inputStream().use { it.copyTo(z) }; z.closeEntry()
            }
        }
        if (Build.VERSION.SDK_INT >= 29) {
            val cv = ContentValues().apply {
                put(MediaStore.Downloads.DISPLAY_NAME, name)
                put(MediaStore.Downloads.MIME_TYPE, "application/zip")
                put(MediaStore.Downloads.RELATIVE_PATH, "Download/Vortex")
            }
            val uri = ctx.contentResolver.insert(MediaStore.Downloads.EXTERNAL_CONTENT_URI, cv)
                ?: error("Could not create Downloads entry")
            ctx.contentResolver.openOutputStream(uri)!!.use { zipTo(it) }
        } else {
            val d = File(android.os.Environment.getExternalStoragePublicDirectory("Download"), "Vortex").apply { mkdirs() }
            File(d, name).outputStream().use { zipTo(it) }
        }
        return "Download/Vortex/$name"
    }
}

object BuildConfigShim { const val VERSION = "1.0" }
