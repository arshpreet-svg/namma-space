package com.vortex.capture

import android.hardware.Sensor
import android.hardware.SensorEvent
import android.hardware.SensorEventListener
import android.hardware.SensorManager
import java.io.BufferedWriter
import java.io.File

/** Accelerometer + gyroscope to imu.csv (sensor timestamps share ARCore's elapsed-realtime clock). */
class ImuRecorder(private val sm: SensorManager, dir: File) : SensorEventListener {
    private val out: BufferedWriter = File(dir, "imu.csv").bufferedWriter()
    var samples = 0; private set

    init {
        out.write("timestamp_ns,sensor,x,y,z\n")
    }

    fun start() {
        listOf(Sensor.TYPE_ACCELEROMETER, Sensor.TYPE_GYROSCOPE).forEach { t ->
            sm.getDefaultSensor(t)?.let { sm.registerListener(this, it, SensorManager.SENSOR_DELAY_FASTEST) }
        }
    }

    fun stop() {
        sm.unregisterListener(this)
        synchronized(this) { out.close() }
    }

    override fun onSensorChanged(e: SensorEvent) {
        val name = if (e.sensor.type == Sensor.TYPE_GYROSCOPE) "gyro" else "accel"
        synchronized(this) {
            runCatching { out.write("${e.timestamp},$name,${e.values[0]},${e.values[1]},${e.values[2]}\n") }
            samples++
        }
    }

    override fun onAccuracyChanged(s: Sensor?, a: Int) {}
}
