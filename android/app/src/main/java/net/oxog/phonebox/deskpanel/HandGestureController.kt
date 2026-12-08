package net.oxog.phonebox.deskpanel

import android.Manifest
import android.app.Activity
import android.content.Intent
import android.content.IntentFilter
import android.content.pm.PackageManager
import android.os.BatteryManager
import android.os.Handler
import android.os.Looper
import android.os.SystemClock
import android.util.Log
import android.util.Size
import androidx.camera.core.CameraSelector
import androidx.camera.core.ImageAnalysis
import androidx.camera.core.ImageProxy
import androidx.camera.lifecycle.ProcessCameraProvider
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleOwner
import androidx.lifecycle.LifecycleRegistry
import com.google.mediapipe.framework.image.BitmapImageBuilder
import com.google.mediapipe.tasks.core.BaseOptions
import com.google.mediapipe.tasks.vision.core.ImageProcessingOptions
import com.google.mediapipe.tasks.vision.core.RunningMode
import com.google.mediapipe.tasks.vision.gesturerecognizer.GestureRecognizer
import com.google.mediapipe.tasks.vision.gesturerecognizer.GestureRecognizerResult
import java.util.concurrent.Executor
import java.util.concurrent.Executors
import kotlin.math.abs
import kotlin.math.hypot

/**
 * Hands-free page navigation via the front camera using CameraX + MediaPipe GestureRecognizer.
 * Enforces an open-palm check so closed fists or accidental motions are ignored, feeds live
 * mirrored coordinates to [hud], and triggers "next" / "prev" page flips on horizontal swipes.
 */
class HandGestureController(
    private val activity: Activity,
    private val hud: HandHudOverlayView? = null,
    private val onFlip: (String) -> Unit
) : LifecycleOwner {

    companion object {
        const val PERMISSION_REQUEST = 42
        private const val TAG = "PhoneBoxGesture"
        private const val MODEL_ASSET = "gesture_recognizer.task"
        private const val IDLE_INTERVAL_MS = 180L
        private const val ACTIVE_INTERVAL_MS = 85L
        private const val ACTIVE_BOOST_MS = 4000L
        private const val SWIPE_WINDOW_MS = 420L
        private const val SWIPE_THRESHOLD_X = 0.22f
        private const val COOLDOWN_MS = 1000L
        private const val THERMAL_PAUSE_CELSIUS = 41.0f
    }

    private val main = Handler(Looper.getMainLooper())
    private val lifecycleRegistry = LifecycleRegistry(this)
    private val executor = Executors.newSingleThreadExecutor()
    private var cameraProvider: ProcessCameraProvider? = null
    private var recognizer: GestureRecognizer? = null
    private var permissionAsked = false
    private var started = false

    private var lastFrameMs = 0L
    private var activeUntilMs = 0L
    private var lastFlipMs = 0L
    private var lastTempCheckMs = 0L
    private var thermallyPaused = false

    private data class Sample(val x: Float, val y: Float, val t: Long)
    private val samples = ArrayDeque<Sample>(16)

    override val lifecycle: Lifecycle get() = lifecycleRegistry

    init {
        main.post {
            runCatching { lifecycleRegistry.currentState = Lifecycle.State.CREATED }
        }
    }

    fun start() {
        if (!hasFrontCamera()) return
        if (!hasPermission()) {
            if (!permissionAsked) {
                permissionAsked = true
                runCatching {
                    activity.requestPermissions(arrayOf(Manifest.permission.CAMERA), PERMISSION_REQUEST)
                }
            }
            return
        }
        started = true
        main.post {
            if (!started) return@post
            runCatching { lifecycleRegistry.currentState = Lifecycle.State.RESUMED }
            initRecognizerAndCamera()
        }
    }

    fun onPermission(granted: Boolean) {
        if (granted) start()
    }

    fun stop() {
        started = false
        hud?.setSensorActive(false)
        main.post {
            runCatching {
                cameraProvider?.unbindAll()
                lifecycleRegistry.currentState = Lifecycle.State.CREATED
            }
        }
    }

    fun close() {
        started = false
        hud?.setSensorActive(false)
        main.post {
            runCatching {
                cameraProvider?.unbindAll()
                lifecycleRegistry.currentState = Lifecycle.State.DESTROYED
            }
        }
        executor.execute {
            runCatching { recognizer?.close() }
            recognizer = null
        }
        executor.shutdown()
    }

    private fun hasFrontCamera(): Boolean = runCatching {
        activity.packageManager.hasSystemFeature(PackageManager.FEATURE_CAMERA_FRONT)
    }.getOrDefault(false)

    private fun hasPermission(): Boolean = runCatching {
        activity.checkSelfPermission(Manifest.permission.CAMERA) == PackageManager.PERMISSION_GRANTED
    }.getOrDefault(false)

    private fun initRecognizerAndCamera() {
        executor.execute {
            if (recognizer == null) {
                runCatching {
                    val base = BaseOptions.builder()
                        .setModelAssetPath(MODEL_ASSET)
                        .build()
                    val options = GestureRecognizer.GestureRecognizerOptions.builder()
                        .setBaseOptions(base)
                        .setRunningMode(RunningMode.LIVE_STREAM)
                        .setNumHands(1)
                        .setMinHandDetectionConfidence(0.55f)
                        .setMinHandPresenceConfidence(0.55f)
                        .setMinTrackingConfidence(0.55f)
                        .setResultListener { result, _ -> handleResult(result) }
                        .setErrorListener { err -> Log.w(TAG, "MediaPipe error: ${err.message}") }
                        .build()
                    recognizer = GestureRecognizer.createFromOptions(activity.applicationContext, options)
                }.onFailure {
                    Log.w(TAG, "GestureRecognizer init failed: ${it.message}")
                }
            }
            main.post { bindCamera() }
        }
    }

    private fun bindCamera() {
        if (!started) return
        runCatching {
            val future = ProcessCameraProvider.getInstance(activity.applicationContext)
            future.addListener({
                if (!started) return@addListener
                runCatching {
                    val provider = future.get()
                    cameraProvider = provider
                    val analysis = ImageAnalysis.Builder()
                        .setTargetResolution(Size(480, 360))
                        .setBackpressureStrategy(ImageAnalysis.STRATEGY_KEEP_ONLY_LATEST)
                        .setOutputImageFormat(ImageAnalysis.OUTPUT_IMAGE_FORMAT_RGBA_8888)
                        .build()
                    analysis.setAnalyzer(executor) { imageProxy -> analyzeFrame(imageProxy) }

                    provider.unbindAll()
                    provider.bindToLifecycle(this, CameraSelector.DEFAULT_FRONT_CAMERA, analysis)
                    hud?.setSensorActive(true)
                    Log.i(TAG, "Front-camera gesture analyzer active")
                }.onFailure {
                    Log.w(TAG, "Camera bind failed: ${it.message}")
                }
            }, Executor { r -> main.post(r) })
        }.onFailure {
            Log.w(TAG, "CameraProvider unavailable: ${it.message}")
        }
    }

    private fun isThermallyHot(now: Long): Boolean {
        if (now - lastTempCheckMs < 15_000L) return thermallyPaused
        lastTempCheckMs = now
        val batt = runCatching {
            activity.registerReceiver(null, IntentFilter(Intent.ACTION_BATTERY_CHANGED))
        }.getOrNull()
        val tenths = batt?.getIntExtra(BatteryManager.EXTRA_TEMPERATURE, 0) ?: 0
        thermallyPaused = (tenths / 10f) >= THERMAL_PAUSE_CELSIUS
        return thermallyPaused
    }

    private fun analyzeFrame(imageProxy: ImageProxy) {
        try {
            val rec = recognizer ?: return
            val now = SystemClock.uptimeMillis()
            if (isThermallyHot(now)) {
                hud?.setSensorActive(false)
                return
            }

            val minGap = if (now < activeUntilMs) ACTIVE_INTERVAL_MS else IDLE_INTERVAL_MS
            if (now - lastFrameMs < minGap) return
            lastFrameMs = now

            val bitmap = imageProxy.toBitmap()
            val mpImage = BitmapImageBuilder(bitmap).build()
            val procOpts = ImageProcessingOptions.builder()
                .setRotationDegrees(imageProxy.imageInfo.rotationDegrees)
                .build()
            rec.recognizeAsync(mpImage, procOpts, now)
        } catch (t: Throwable) {
            Log.w(TAG, "Frame analysis skipped: ${t.message}")
        } finally {
            imageProxy.close()
        }
    }

    private fun isOpenPalm(result: GestureRecognizerResult): Boolean {
        val topCategory = result.gestures().firstOrNull()?.firstOrNull()
        val name = topCategory?.categoryName().orEmpty()
        val score = topCategory?.score() ?: 0f
        if (name == "Closed_Fist" && score >= 0.40f) return false
        if (name == "Open_Palm" && score >= 0.45f) return true

        // Geometric fallback: at least 3 of 4 main fingers clearly extended from wrist (0)
        val lm = result.landmarks().firstOrNull() ?: return false
        if (lm.size < 21) return false
        val wx = lm[0].x()
        val wy = lm[0].y()
        val pairs = listOf(8 to 6, 12 to 10, 16 to 14, 20 to 18)
        var extended = 0
        for ((tip, pip) in pairs) {
            val tipDist = hypot(lm[tip].x() - wx, lm[tip].y() - wy)
            val pipDist = hypot(lm[pip].x() - wx, lm[pip].y() - wy)
            if (tipDist > pipDist * 1.18f) extended++
        }
        return extended >= 3
    }

    private fun handleResult(result: GestureRecognizerResult) {
        val hand = result.landmarks().firstOrNull()
        val now = SystemClock.uptimeMillis()
        if (hand == null || hand.size < 21) {
            if (samples.isNotEmpty() && now - samples.last().t > SWIPE_WINDOW_MS) {
                samples.clear()
            }
            return
        }

        val allPoints = hand.map { lm ->
            HandHudOverlayView.Point(1f - lm.x(), lm.y(), lm.z())
        }

        if (!isOpenPalm(result)) {
            samples.clear()
            val topName = result.gestures().firstOrNull()?.firstOrNull()?.categoryName().orEmpty()
            if (topName == "Closed_Fist") {
                hud?.showFistIgnored(allPoints)
            }
            return
        }

        activeUntilMs = now + ACTIVE_BOOST_MS

        // Mirror horizontally for natural selfie-space HUD & swipe tracking
        val palm = hand[9]
        val mx = 1f - palm.x()
        val my = palm.y()
        hud?.updateOpenHand(mx, my, allPoints)

        samples.addLast(Sample(mx, my, now))
        while (samples.isNotEmpty() && now - samples.first().t > SWIPE_WINDOW_MS) {
            samples.removeFirst()
        }

        if (samples.size < 3 || now - lastFlipMs < COOLDOWN_MS) return

        val first = samples.first()
        val dx = mx - first.x
        val dy = my - first.y
        if (abs(dx) >= SWIPE_THRESHOLD_X && abs(dx) > abs(dy) * 1.4f) {
            // In mirrored screen space: right-to-left swipe (dx < 0) advances "next", left-to-right (dx > 0) goes "prev"
            val dir = if (dx < 0f) "next" else "prev"
            lastFlipMs = now
            samples.clear()
            hud?.showSwipe(dir)
            main.post {
                if (started) {
                    Log.i(TAG, "Open-palm swipe detected -> $dir")
                    onFlip(dir)
                }
            }
        }
    }
}
