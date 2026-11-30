package com.vortex.capture

import android.Manifest
import android.content.pm.PackageManager
import android.graphics.Color
import android.graphics.Typeface
import android.graphics.drawable.GradientDrawable
import android.hardware.SensorManager
import android.opengl.GLES20
import android.opengl.GLSurfaceView
import android.os.Bundle
import android.os.SystemClock
import android.view.Gravity
import android.view.Surface
import android.widget.Button
import android.widget.FrameLayout
import android.widget.LinearLayout
import androidx.appcompat.app.AppCompatActivity
import androidx.core.app.ActivityCompat
import com.google.ar.core.*
import com.google.ar.core.exceptions.NotYetAvailableException
import com.google.ar.core.exceptions.UnavailableException
import org.opencv.android.OpenCVLoader
import java.io.File
import java.text.SimpleDateFormat
import java.util.*
import javax.microedition.khronos.egl.EGLConfig
import javax.microedition.khronos.opengles.GL10
import kotlin.concurrent.thread

/**
 * Vortex Capture: phone walkthrough -> Namma Space-ready session.
 *  1. Ready      : ARCore tracking, hold at the start marker
 *  2. Start mark : ArUco marker must be seen for ~1 s (scale + loop anchor)
 *  3. Recording  : frames + poses + IMU, live coverage coaching (SOP v2)
 *  4. End mark   : return to the start marker to close the loop
 *  5. Verdict    : pass / retake, one-tap export to Downloads/Vortex
 */
class MainActivity : AppCompatActivity(), GLSurfaceView.Renderer {
    private lateinit var gl: GLSurfaceView
    private lateinit var hud: HudView
    private lateinit var mainBtn: Button
    private lateinit var skipBtn: Button
    private var session: Session? = null
    private var installRequested = false
    private val bg = BackgroundRenderer()

    private var writer: SessionWriter? = null
    private var imu: ImuRecorder? = null
    private var quality = QualityMonitor()
    private var coverage = CoverageMap()
    private val marker by lazy { MarkerCheck() }
    private var startHit: MarkerCheck.Hit? = null
    private var endHit: MarkerCheck.Hit? = null
    private var markerFrames = 0
    private var recStartMs = 0L
    private var sessionDir: File? = null
    private var intrinsicsWritten = false
    private var frameCounter = 0

    override fun onCreate(b: Bundle?) {
        super.onCreate(b)
        OpenCVLoader.initLocal()
        gl = GLSurfaceView(this).apply {
            preserveEGLContextOnPause = true
            setEGLContextClientVersion(2)
            setEGLConfigChooser(8, 8, 8, 8, 16, 0)
            setRenderer(this@MainActivity)
            renderMode = GLSurfaceView.RENDERMODE_CONTINUOUSLY
        }
        hud = HudView(this).also { it.coverage = coverage }
        mainBtn = pill("Start", "#22D3EE", Color.BLACK)
        skipBtn = pill("Skip marker", "#33FFFFFF", Color.WHITE).apply { visibility = Button.GONE }
        val bar = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL; gravity = Gravity.CENTER
            addView(skipBtn, LinearLayout.LayoutParams(-2, -2).apply { marginEnd = dp(12) })
            addView(mainBtn)
        }
        setContentView(FrameLayout(this).apply {
            addView(gl); addView(hud)
            addView(bar, FrameLayout.LayoutParams(-2, -2, Gravity.BOTTOM or Gravity.CENTER_HORIZONTAL).apply { bottomMargin = dp(28) })
        })
        mainBtn.setOnClickListener { onMain() }
        skipBtn.setOnClickListener { onSkipMarker() }
    }

    private fun dp(v: Int) = (v * resources.displayMetrics.density).toInt()

    private fun pill(label: String, bgHex: String, fg: Int) = Button(this).apply {
        text = label; isAllCaps = false; textSize = 17f; setTextColor(fg)
        typeface = Typeface.create("sans-serif-medium", Typeface.NORMAL)
        setPadding(dp(30), dp(12), dp(30), dp(12))
        background = GradientDrawable().apply { cornerRadius = dp(28).toFloat(); setColor(Color.parseColor(bgHex)) }
    }

    // ---------- lifecycle ----------
    override fun onResume() {
        super.onResume()
        if (ActivityCompat.checkSelfPermission(this, Manifest.permission.CAMERA) != PackageManager.PERMISSION_GRANTED) {
            ActivityCompat.requestPermissions(this, arrayOf(Manifest.permission.CAMERA), 1); return
        }
        if (session == null) {
            try {
                if (ArCoreApk.getInstance().requestInstall(this, !installRequested) == ArCoreApk.InstallStatus.INSTALL_REQUESTED) {
                    installRequested = true; return
                }
                session = Session(this).also { s ->
                    // prefer a 30 fps config with the 640x480 CPU image Namma Space expects
                    val filter = CameraConfigFilter(s).setTargetFps(EnumSet.of(CameraConfig.TargetFps.TARGET_FPS_30))
                    s.getSupportedCameraConfigs(filter)
                        .firstOrNull { it.imageSize.width == 640 && it.imageSize.height == 480 }
                        ?.let { s.cameraConfig = it }
                    s.configure(Config(s).apply {
                        focusMode = Config.FocusMode.AUTO
                        updateMode = Config.UpdateMode.LATEST_CAMERA_IMAGE
                        planeFindingMode = Config.PlaneFindingMode.HORIZONTAL_AND_VERTICAL
                        lightEstimationMode = Config.LightEstimationMode.DISABLED
                    })
                }
            } catch (e: UnavailableException) {
                hud.status = "ARCore unavailable: ${e.javaClass.simpleName}"; return
            }
        }
        session?.resume(); gl.onResume()
    }

    override fun onPause() {
        super.onPause()
        gl.onPause(); session?.pause()
    }

    override fun onRequestPermissionsResult(rc: Int, p: Array<out String>, g: IntArray) {
        super.onRequestPermissionsResult(rc, p, g)
        if (g.firstOrNull() != PackageManager.PERMISSION_GRANTED) hud.status = "Vortex needs camera permission"
    }

    // ---------- controls ----------
    private fun onMain() = runOnUiThread {
        when (hud.phase) {
            HudView.Phase.READY -> { hud.phase = HudView.Phase.START_MARKER; markerFrames = 0; hud.status = "Show the start marker"; mainBtn.text = "Waiting for marker"; skipBtn.visibility = Button.VISIBLE }
            HudView.Phase.RECORDING -> { hud.phase = HudView.Phase.END_MARKER; markerFrames = 0; hud.status = "Back at start? Show the marker"; mainBtn.text = "Finish now"; skipBtn.visibility = Button.VISIBLE }
            HudView.Phase.END_MARKER -> finishTake()
            HudView.Phase.VERDICT -> exportOrReset()
            else -> {}
        }
    }

    private fun onSkipMarker() = runOnUiThread {
        when (hud.phase) {
            HudView.Phase.START_MARKER -> beginRecording()
            HudView.Phase.END_MARKER -> finishTake()
            else -> {}
        }
    }

    private fun beginRecording() {
        val stamp = SimpleDateFormat("yyyyMMdd_HHmmss", Locale.US).format(Date())
        val dir = File(getExternalFilesDir(null), "vortex_$stamp").apply { mkdirs() }
        sessionDir = dir
        quality = QualityMonitor(); coverage = CoverageMap(); hud.coverage = coverage
        writer = SessionWriter(dir); intrinsicsWritten = false; frameCounter = 0
        imu = ImuRecorder(getSystemService(SENSOR_SERVICE) as SensorManager, dir).also { it.start() }
        recStartMs = SystemClock.elapsedRealtime()
        hud.phase = HudView.Phase.RECORDING; hud.status = "Recording: walk the perimeter slowly"
        mainBtn.text = "Stop"; skipBtn.visibility = Button.GONE
        vibrate()
    }

    private fun finishTake() {
        val w = writer ?: return
        hud.phase = HudView.Phase.VERDICT; hud.status = "Checking take..."
        mainBtn.text = "Saving..."; mainBtn.isEnabled = false; skipBtn.visibility = Button.GONE
        val cam = hud.cam
        thread {
            imu?.stop(); w.close(); quality.finish()
            val gap = cam?.let { coverage.distanceToStart(it) } ?: 0f
            val v = Exporter.verdict(quality, coverage, startHit != null, endHit != null, gap)
            Exporter.writeSummary(sessionDir!!, quality, coverage, v, w, imu?.samples ?: 0, startHit, endHit, gap)
            hud.verdict = v
            runOnUiThread {
                hud.status = if (v.pass) "Take complete" else "Take needs a retake"
                mainBtn.text = if (v.pass) "Export to PC" else "Discard & retry"; mainBtn.isEnabled = true
                vibrate()
            }
        }
        writer = null
    }

    private fun exportOrReset() {
        val v = hud.verdict ?: return
        val dir = sessionDir
        if (v.pass && dir != null && hud.exportedTo == null) {
            mainBtn.isEnabled = false; mainBtn.text = "Exporting..."
            thread {
                val r = runCatching { Exporter.exportZip(this, dir) }
                runOnUiThread {
                    hud.exportedTo = r.getOrElse { "failed: ${it.message}" }
                    mainBtn.isEnabled = true; mainBtn.text = "New take"
                }
            }
            return
        }
        if (!v.pass) dir?.deleteRecursively()
        hud.verdict = null; hud.exportedTo = null; startHit = null; endHit = null
        hud.phase = HudView.Phase.READY; hud.status = "Ready: stand at the start marker"; mainBtn.text = "Start"
    }

    private fun vibrate() = runCatching {
        (getSystemService(VIBRATOR_SERVICE) as android.os.Vibrator)
            .vibrate(android.os.VibrationEffect.createOneShot(60, 180))
    }

    // ---------- GL / per frame ----------
    override fun onSurfaceCreated(g: GL10?, c: EGLConfig?) {
        GLES20.glClearColor(0f, 0f, 0f, 1f)
        bg.create()
    }

    override fun onSurfaceChanged(g: GL10?, w: Int, h: Int) {
        GLES20.glViewport(0, 0, w, h)
        val rot = (getSystemService(WINDOW_SERVICE) as android.view.WindowManager).defaultDisplay.rotation
        session?.setDisplayGeometry(rot, w, h)
    }

    override fun onDrawFrame(g: GL10?) {
        GLES20.glClear(GLES20.GL_COLOR_BUFFER_BIT or GLES20.GL_DEPTH_BUFFER_BIT)
        val s = session ?: return
        s.setCameraTextureName(bg.textureId)
        val frame = try { s.update() } catch (e: Exception) { return }
        bg.draw(frame)
        val camera = frame.camera
        val tracking = camera.trackingState == TrackingState.TRACKING
        hud.tracking = tracking
        val pose = camera.pose
        val t = floatArrayOf(pose.tx(), pose.ty(), pose.tz())
        val q = floatArrayOf(pose.qx(), pose.qy(), pose.qz(), pose.qw())
        hud.cam = t

        if (hud.phase == HudView.Phase.WARMUP && tracking) {
            runOnUiThread { hud.phase = HudView.Phase.READY; hud.status = "Ready: stand at the start marker" }
        }
        if (!tracking && hud.phase == HudView.Phase.WARMUP) hud.status = "ARCore warming up: point at floor and walls"

        val needImage = hud.phase == HudView.Phase.RECORDING || hud.phase == HudView.Phase.START_MARKER || hud.phase == HudView.Phase.END_MARKER
        if (!needImage) { hud.postInvalidate(); return }
        val img = try { frame.acquireCameraImage() } catch (e: NotYetAvailableException) { hud.postInvalidate(); return }
        img.use { image ->
            // marker phases: check every 3rd frame
            if ((hud.phase == HudView.Phase.START_MARKER || hud.phase == HudView.Phase.END_MARKER) && frameCounter++ % 3 == 0) {
                val hit = runCatching { marker.detect(image) }.getOrNull()
                hud.markerSeen = hit != null
                markerFrames = if (hit != null) markerFrames + 1 else 0
                if (markerFrames >= 8) {         // ~1 s of steady detection
                    if (hud.phase == HudView.Phase.START_MARKER) { startHit = hit; runOnUiThread { beginRecording() } }
                    else { endHit = hit; runOnUiThread { finishTake() } }
                    markerFrames = 0
                }
            }
            val w = writer
            if (w != null && (hud.phase == HudView.Phase.RECORDING || hud.phase == HudView.Phase.END_MARKER)) {
                if (!intrinsicsWritten) {
                    val k = camera.imageIntrinsics
                    w.writeIntrinsics(k.focalLength[0], k.focalLength[1], k.principalPoint[0], k.principalPoint[1],
                        k.imageDimensions[0], k.imageDimensions[1])
                    intrinsicsWritten = true
                }
                val idx = w.submit(image)
                w.writePose(idx, frame.timestamp, tracking, t, q)
                quality.update(idx, frame.timestamp, tracking, t, q)
                if (tracking) {
                    val f = FloatArray(3); pose.getTransformedAxis(2, -1f, f, 0)   // camera looks down -Z
                    coverage.update(t, f)
                }
                val el = (SystemClock.elapsedRealtime() - recStartMs) / 1000f
                hud.elapsedS = el; hud.trackedPct = quality.trackedPct; hud.fps = quality.fps
                hud.jumps = quality.jumps.size; hud.distM = quality.pathLengthM; hud.covPct = coverage.wellCoveredPct
                hud.hint = if (!tracking) "Tracking lost: slow down, aim at textured surfaces" else coverage.hint(el)
            }
        }
        hud.postInvalidate()
    }
}
