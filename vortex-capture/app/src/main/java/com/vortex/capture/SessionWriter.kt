package com.vortex.capture

import android.graphics.ImageFormat
import android.graphics.Rect
import android.graphics.YuvImage
import android.media.Image
import java.io.BufferedWriter
import java.io.ByteArrayOutputStream
import java.io.File
import java.util.concurrent.ArrayBlockingQueue
import java.util.concurrent.atomic.AtomicInteger
import kotlin.concurrent.thread

/**
 * Writes one capture session in the layout Namma Space reads directly:
 *   frames/000000.jpg ...   sequential JPEGs  (bench.harness --clip <dir>/frames/%06d.jpg)
 *   poses.csv               one ARCore pose per frame (OpenGL world, metres)
 *   imu.csv                 raw accelerometer + gyroscope
 *   intrinsics.json         CPU-image pinhole intrinsics from ARCore
 *   vortex_session.json     summary, quality verdict, marker results (written by Exporter)
 */
class SessionWriter(val dir: File) {
    private val framesDir = File(dir, "frames").apply { mkdirs() }
    private val poses: BufferedWriter = File(dir, "poses.csv").bufferedWriter()
    private val queue = ArrayBlockingQueue<Job>(12)
    val written = AtomicInteger(0)
    val dropped = AtomicInteger(0)
    @Volatile private var running = true
    private var nextIndex = 0

    private class Job(val index: Int, val nv21: ByteArray, val w: Int, val h: Int)

    private val worker = thread(name = "vortex-jpeg") {
        val out = ByteArrayOutputStream(200_000)
        while (running || queue.isNotEmpty()) {
            val j = queue.poll(50, java.util.concurrent.TimeUnit.MILLISECONDS) ?: continue
            out.reset()
            YuvImage(j.nv21, ImageFormat.NV21, j.w, j.h, null).compressToJpeg(Rect(0, 0, j.w, j.h), JPEG_QUALITY, out)
            File(framesDir, "%06d.jpg".format(j.index)).writeBytes(out.toByteArray())
            written.incrementAndGet()
        }
    }

    init {
        poses.write("frame_index,timestamp_ns,tracking,tx,ty,tz,qx,qy,qz,qw,image_saved\n")
    }

    /** Queue the CPU image; returns the frame index, or -1 if the encoder is behind and the frame was dropped. */
    fun submit(image: Image): Int {
        val nv21 = toNv21(image)
        val idx = nextIndex
        if (!queue.offer(Job(idx, nv21, image.width, image.height))) {
            dropped.incrementAndGet(); return -1
        }
        nextIndex++
        return idx
    }

    fun writePose(index: Int, tsNs: Long, tracking: Boolean, t: FloatArray, q: FloatArray) {
        poses.write("$index,$tsNs,${if (tracking) 1 else 0},${t[0]},${t[1]},${t[2]},${q[0]},${q[1]},${q[2]},${q[3]},${if (index >= 0) 1 else 0}\n")
    }

    fun writeIntrinsics(fx: Float, fy: Float, cx: Float, cy: Float, w: Int, h: Int) {
        File(dir, "intrinsics.json").writeText(
            """{"model":"pinhole","source":"ARCore Camera.getImageIntrinsics","fx":$fx,"fy":$fy,"cx":$cx,"cy":$cy,"width":$w,"height":$h}"""
        )
    }

    fun close() {
        running = false
        worker.join(10_000)
        poses.close()
    }

    companion object {
        const val JPEG_QUALITY = 92

        fun toNv21(img: Image): ByteArray {
            val w = img.width; val h = img.height
            val out = ByteArray(w * h * 3 / 2)
            val y = img.planes[0]; val u = img.planes[1]; val v = img.planes[2]
            var o = 0
            val yb = y.buffer
            for (r in 0 until h) {
                yb.position(r * y.rowStride); yb.get(out, o, w); o += w
            }
            val ub = u.buffer; val vb = v.buffer
            val ps = u.pixelStride; val rs = u.rowStride
            for (r in 0 until h / 2) for (c in 0 until w / 2) {
                val i = r * rs + c * ps
                out[o++] = vb.get(i); out[o++] = ub.get(i)
            }
            return out
        }
    }
}
