package com.vortex.capture

import android.media.Image
import org.opencv.core.CvType
import org.opencv.core.Mat
import org.opencv.imgproc.Imgproc
import org.opencv.objdetect.ArucoDetector
import org.opencv.objdetect.DetectorParameters
import org.opencv.objdetect.Objdetect

/**
 * Detects the SOP v2 start/end ArUco marker (DICT_4X4_50, printed on A4, 15 cm side by default).
 * Seeing the same marker at the start and the end proves the loop was closed, and the marker's
 * known size gives an independent metric scale check against ARCore.
 */
class MarkerCheck {
    data class Hit(val id: Int, val sidePx: Float, val cx: Float, val cy: Float)

    private val detector = ArucoDetector(Objdetect.getPredefinedDictionary(Objdetect.DICT_4X4_50), DetectorParameters())

    fun detect(img: Image): Hit? {
        val w = img.width; val h = img.height
        val y = img.planes[0]
        val buf = ByteArray(w * h)
        val yb = y.buffer
        for (r in 0 until h) { yb.position(r * y.rowStride); yb.get(buf, r * w, w) }
        val gray = Mat(h, w, CvType.CV_8UC1); gray.put(0, 0, buf)
        val small = Mat(); Imgproc.resize(gray, small, org.opencv.core.Size(w / 2.0, h / 2.0))
        val corners = ArrayList<Mat>(); val ids = Mat()
        detector.detectMarkers(small, corners, ids)
        val res = if (ids.rows() > 0) {
            val c = FloatArray(8); corners[0].get(0, 0, c)
            val side = ((0 until 4).map { i ->
                val j = (i + 1) % 4
                kotlin.math.hypot((c[2 * i] - c[2 * j]).toDouble(), (c[2 * i + 1] - c[2 * j + 1]).toDouble())
            }.average() * 2).toFloat()
            Hit(ids.get(0, 0)[0].toInt(), side, (c[0] + c[4]) , (c[1] + c[5]))
        } else null
        gray.release(); small.release(); ids.release(); corners.forEach { it.release() }
        return res
    }
}
