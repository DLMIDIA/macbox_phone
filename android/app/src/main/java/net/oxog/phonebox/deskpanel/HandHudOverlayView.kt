package net.oxog.phonebox.deskpanel

import android.content.Context
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Paint
import android.graphics.RectF
import android.os.Handler
import android.os.Looper
import android.os.SystemClock
import android.view.View

/**
 * Lightweight transparent HUD overlay rendered above the WebView.
 * Never intercepts touch events; projects a Kinect-style 21-point 3D hand wireframe
 * and depth-shaded matrix point cloud from MediaPipe landmarks without showing raw camera video.
 */
class HandHudOverlayView(context: Context) : View(context) {

    data class Point(val x: Float, val y: Float, val z: Float = 0f)

    companion object {
        private val HAND_BONES = arrayOf(
            0 to 1, 1 to 2, 2 to 3, 3 to 4,       // Thumb
            0 to 5, 5 to 6, 6 to 7, 7 to 8,       // Index
            0 to 9, 9 to 10, 10 to 11, 11 to 12,  // Middle
            0 to 13, 13 to 14, 14 to 15, 15 to 16,// Ring
            0 to 17, 17 to 18, 18 to 19, 19 to 20,// Pinky
            5 to 9, 9 to 13, 13 to 17             // Palm arch
        )
    }

    private val main = Handler(Looper.getMainLooper())
    private var active = false
    private var handDetected = false
    private var fistIgnored = false
    private var handX = 0.5f
    private var handY = 0.5f
    private var points: List<Point> = emptyList()
    private var swipeLabel: String? = null
    private var swipeUntilMs = 0L

    private val clearHandRunnable = Runnable {
        handDetected = false
        fistIgnored = false
        points = emptyList()
        invalidate()
    }

    private val clearSwipeRunnable = Runnable {
        swipeLabel = null
        invalidate()
    }

    private val pillBgPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply { style = Paint.Style.FILL }
    private val pillBorderPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        style = Paint.Style.STROKE
        strokeWidth = 2.5f
    }
    private val pillTextPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        color = Color.WHITE
        textSize = 30f
        textAlign = Paint.Align.LEFT
    }
    private val bonePaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        style = Paint.Style.STROKE
        strokeWidth = 4.5f
        strokeCap = Paint.Cap.ROUND
    }
    private val matrixGlowPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply { style = Paint.Style.FILL }
    private val dotPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply { style = Paint.Style.FILL }
    private val reticlePaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        style = Paint.Style.STROKE
        strokeWidth = 2.5f
    }
    private val swipeBgPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        style = Paint.Style.FILL
        color = Color.parseColor("#D90F172A")
    }
    private val swipeTextPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        color = Color.parseColor("#5EEAD4")
        textSize = 44f
        textAlign = Paint.Align.CENTER
    }

    init {
        isClickable = false
        isFocusable = false
        importantForAccessibility = IMPORTANT_FOR_ACCESSIBILITY_NO
    }

    fun setSensorActive(isActive: Boolean) {
        main.post {
            active = isActive
            if (!isActive) {
                handDetected = false
                fistIgnored = false
                points = emptyList()
            }
            invalidate()
        }
    }

    fun updateOpenHand(normX: Float, normY: Float, landmarks: List<Point>) {
        main.post {
            main.removeCallbacks(clearHandRunnable)
            active = true
            handDetected = true
            fistIgnored = false
            handX = normX.coerceIn(0.05f, 0.95f)
            handY = normY.coerceIn(0.08f, 0.92f)
            points = landmarks
            main.postDelayed(clearHandRunnable, 750L)
            invalidate()
        }
    }

    fun showFistIgnored(landmarks: List<Point> = emptyList()) {
        main.post {
            main.removeCallbacks(clearHandRunnable)
            active = true
            handDetected = false
            fistIgnored = true
            points = landmarks
            main.postDelayed(clearHandRunnable, 650L)
            invalidate()
        }
    }

    fun showSwipe(direction: String) {
        main.post {
            main.removeCallbacks(clearSwipeRunnable)
            swipeLabel = if (direction == "next") "Próxima →" else "← Anterior"
            swipeUntilMs = SystemClock.uptimeMillis() + 850L
            main.postDelayed(clearSwipeRunnable, 880L)
            invalidate()
        }
    }

    override fun onDraw(canvas: Canvas) {
        super.onDraw(canvas)
        if (!active || width <= 0 || height <= 0) return

        // Top-right HUD pill
        val label = when {
            handDetected -> "✋ Mão 3D ativa"
            fistIgnored -> "✊ Punho ignorado"
            else -> "✋ Gestos"
        }
        val textW = pillTextPaint.measureText(label)
        val padH = 22f
        val padV = 14f
        val pillH = 52f
        val pillW = textW + padH * 2f
        val right = width - 28f
        val top = 24f
        val pillRect = RectF(right - pillW, top, right, top + pillH)

        pillBgPaint.color = when {
            handDetected -> Color.parseColor("#CC0D9488")
            fistIgnored -> Color.parseColor("#B378350F")
            else -> Color.parseColor("#880F172A")
        }
        pillBorderPaint.color = when {
            handDetected -> Color.parseColor("#5EEAD4")
            fistIgnored -> Color.parseColor("#F59E0B")
            else -> Color.parseColor("#475569")
        }
        canvas.drawRoundRect(pillRect, 26f, 26f, pillBgPaint)
        canvas.drawRoundRect(pillRect, 26f, 26f, pillBorderPaint)
        canvas.drawText(label, pillRect.left + padH, pillRect.top + pillH - padV, pillTextPaint)

        // Kinect-style 21-point 3D wireframe + depth matrix cloud
        if ((handDetected || fistIgnored) && points.size >= 21) {
            val baseColor = if (handDetected) Color.parseColor("#2DD4BF") else Color.parseColor("#F59E0B")
            val nearColor = if (handDetected) Color.parseColor("#A7F3D0") else Color.parseColor("#FDE68A")
            val farColor = if (handDetected) Color.parseColor("#0284C7") else Color.parseColor("#92400E")

            // Subtle scanning halo around palm center
            if (handDetected) {
                val cx = handX * width
                val cy = handY * height
                reticlePaint.color = Color.parseColor("#662DD4BF")
                canvas.drawCircle(cx, cy, 86f, reticlePaint)
            }

            // Matrix cloud dots along bones + 21 landmarks scaled by MediaPipe relative depth (z)
            bonePaint.color = Color.argb(185, Color.red(baseColor), Color.green(baseColor), Color.blue(baseColor))
            for ((a, b) in HAND_BONES) {
                val p1 = points[a]
                val p2 = points[b]
                val x1 = p1.x * width
                val y1 = p1.y * height
                val x2 = p2.x * width
                val y2 = p2.y * height
                canvas.drawLine(x1, y1, x2, y2, bonePaint)

                // Midpoint matrix cloud particles along each bone segment
                for (step in 1..2) {
                    val f = step / 3f
                    val mx = x1 + (x2 - x1) * f
                    val my = y1 + (y2 - y1) * f
                    matrixGlowPaint.color = Color.argb(110, Color.red(nearColor), Color.green(nearColor), Color.blue(nearColor))
                    canvas.drawCircle(mx, my, 4.5f, matrixGlowPaint)
                }
            }

            // Depth-shaded 3D joint nodes (closer z < 0 -> brighter & larger)
            for (pt in points) {
                val depthFactor = ((-pt.z).coerceIn(-0.12f, 0.12f) + 0.12f) / 0.24f
                val r = 5.5f + depthFactor * 6.5f
                val px = pt.x * width
                val py = pt.y * height
                matrixGlowPaint.color = Color.argb(65, Color.red(baseColor), Color.green(baseColor), Color.blue(baseColor))
                canvas.drawCircle(px, py, r * 1.9f, matrixGlowPaint)
                dotPaint.color = blendColor(farColor, nearColor, depthFactor)
                canvas.drawCircle(px, py, r, dotPaint)
            }
        }

        // Swipe direction confirmation badge
        val sLabel = swipeLabel
        if (sLabel != null && SystemClock.uptimeMillis() <= swipeUntilMs) {
            val sw = swipeTextPaint.measureText(sLabel) + 72f
            val sh = 86f
            val sx = (width - sw) / 2f
            val sy = height * 0.16f
            val rect = RectF(sx, sy, sx + sw, sy + sh)
            reticlePaint.color = Color.parseColor("#2DD4BF")
            canvas.drawRoundRect(rect, 43f, 43f, swipeBgPaint)
            canvas.drawRoundRect(rect, 43f, 43f, reticlePaint)
            val fm = swipeTextPaint.fontMetrics
            canvas.drawText(sLabel, width / 2f, sy + sh / 2f - (fm.ascent + fm.descent) / 2f, swipeTextPaint)
        }
    }

    private fun blendColor(c1: Int, c2: Int, t: Float): Int {
        val k = t.coerceIn(0f, 1f)
        val r = (Color.red(c1) + (Color.red(c2) - Color.red(c1)) * k).toInt()
        val g = (Color.green(c1) + (Color.green(c2) - Color.green(c1)) * k).toInt()
        val b = (Color.blue(c1) + (Color.blue(c2) - Color.blue(c1)) * k).toInt()
        return Color.rgb(r, g, b)
    }
}
