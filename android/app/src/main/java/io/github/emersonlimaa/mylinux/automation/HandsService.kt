package io.github.emersonlimaa.mylinux.automation

import android.accessibilityservice.AccessibilityService
import android.accessibilityservice.GestureDescription
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.graphics.Path
import android.graphics.Rect
import android.os.Bundle
import android.util.Base64
import android.view.accessibility.AccessibilityEvent
import android.view.accessibility.AccessibilityNodeInfo
import androidx.core.content.ContextCompat
import org.json.JSONArray
import org.json.JSONObject
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit

class HandsService : AccessibilityService() {

    private var enabled = false

    private val receiver = object : BroadcastReceiver() {
        override fun onReceive(context: Context, intent: Intent) {
            val pending = goAsync()
            val text = intent.getStringExtra("b64").orEmpty()
            Thread {
                val reply = try {
                    handle(JSONObject(String(Base64.decode(text, Base64.DEFAULT), Charsets.UTF_8)))
                } catch (e: Exception) {
                    failure(e.message ?: e.javaClass.simpleName)
                }
                pending.resultCode = 1
                pending.resultData = Base64.encodeToString(reply.toString().toByteArray(Charsets.UTF_8), Base64.NO_WRAP)
                pending.finish()
            }.start()
        }
    }

    override fun onServiceConnected() {
        super.onServiceConnected()
        ContextCompat.registerReceiver(this, receiver, IntentFilter(ACTION), "android.permission.DUMP", null,
            ContextCompat.RECEIVER_EXPORTED)
        enabled = true
    }

    override fun onUnbind(intent: Intent?): Boolean {
        if (enabled) runCatching { unregisterReceiver(receiver) }
        enabled = false
        return super.onUnbind(intent)
    }

    override fun onAccessibilityEvent(event: AccessibilityEvent?) = Unit

    override fun onInterrupt() = Unit

    private fun handle(request: JSONObject): JSONObject = when (val action = request.optString("a")) {
        "hello" -> ok().put("version", VERSION)
        "screen" -> screen()
        "tap" -> tap(request)
        "type_text" -> typeText(request)
        "paste" -> paste(request)
        "global" -> global(request.optString("which"))
        "swipe" -> swipe(request)
        "scroll" -> scroll(request)
        else -> failure("ação desconhecida: $action")
    }

    private fun ok() = JSONObject().put("ok", true)

    private fun failure(message: String) = JSONObject().put("ok", false).put("error", message)

    private fun result(done: Boolean) = JSONObject().put("ok", done)

    private fun roots(): List<AccessibilityNodeInfo> {
        val roots = windows.orEmpty().sortedBy { it.layer }.mapNotNull { it.root }
        return roots.ifEmpty { listOfNotNull(rootInActiveWindow) }
    }

    private fun visible(): List<AccessibilityNodeInfo> {
        val found = ArrayList<AccessibilityNodeInfo>()
        fun walk(node: AccessibilityNodeInfo?, depth: Int) {
            if (node == null || depth > MAX_DEPTH || found.size > MAX_NODES) return
            if (node.isVisibleToUser) found.add(node)
            for (i in 0 until node.childCount) walk(node.getChild(i), depth + 1)
        }
        roots().forEach { walk(it, 0) }
        return found
    }

    private fun bounds(node: AccessibilityNodeInfo): Rect = Rect().also { node.getBoundsInScreen(it) }

    private fun json(node: AccessibilityNodeInfo): JSONObject {
        val box = bounds(node)
        return JSONObject()
            .put("t", node.text?.toString().orEmpty())
            .put("d", node.contentDescription?.toString().orEmpty())
            .put("h", node.hintText?.toString().orEmpty())
            .put("id", node.viewIdResourceName.orEmpty().substringAfter(":id/"))
            .put("c", node.className?.toString().orEmpty().substringAfterLast('.'))
            .put("pkg", node.packageName?.toString().orEmpty())
            .put("b", JSONArray(listOf(box.left, box.top, box.right, box.bottom)))
            .put("k", node.isClickable).put("e", node.isEditable).put("s", node.isScrollable)
            .put("sel", node.isSelected).put("chk", node.isChecked).put("f", node.isFocused).put("on", node.isEnabled)
    }

    private fun screen(): JSONObject {
        val nodes = JSONArray()
        visible().forEach { nodes.put(json(it)) }
        val top = rootInActiveWindow?.packageName?.toString().orEmpty()
        return ok().put("packageName", top).put("nodes", nodes)
    }

    private fun matching(request: JSONObject): List<AccessibilityNodeInfo> {
        fun pattern(key: String) = request.optString(key).takeIf { it.isNotEmpty() }?.let { Regex(it, RegexOption.IGNORE_CASE) }
        val text = pattern("text")
        val desc = pattern("desc")
        val anyText = pattern("anyText")
        val id = pattern("id")
        val hint = pattern("hint")
        val packageName = request.optString("pkg")
        val editable = request.optBoolean("editable", false)
        return visible().filter { node ->
            text.allows(node.text) &&
                desc.allows(node.contentDescription) &&
                (anyText == null || anyText.containsMatchIn(node.text ?: "") || anyText.containsMatchIn(node.contentDescription ?: "")) &&
                id.allows(node.viewIdResourceName) &&
                hint.allows(node.hintText) &&
                (packageName.isEmpty() || node.packageName?.toString() == packageName) &&
                (!editable || node.isEditable)
        }
    }

    private fun Regex?.allows(value: CharSequence?): Boolean = this == null || containsMatchIn(value ?: "")

    private fun target(request: JSONObject): AccessibilityNodeInfo? {
        val found = matching(request)
        val n = request.optInt("n", 0)
        return if (n < 0) found.getOrNull(found.size + n) else found.getOrNull(n)
    }

    private fun hasTarget(request: JSONObject) = TARGET_KEYS.any(request::has)

    private fun focusedField(): AccessibilityNodeInfo? =
        roots().firstNotNullOfOrNull { it.findFocus(AccessibilityNodeInfo.FOCUS_INPUT) }

    private fun tap(request: JSONObject): JSONObject {
        val long = request.optBoolean("long", false)
        if (request.has("x") && request.has("y")) {
            val done = touch(request.getInt("x").toFloat(), request.getInt("y").toFloat(), long)
            return result(done).put("method", "gesture")
        }
        val node = target(request) ?: return failure("não achei na tela")
        if (!request.optBoolean("gesture", false) && clickItself(node, long)) {
            return ok().put("method", "click").put("node", json(node))
        }
        val box = bounds(node)
        val done = touch(box.exactCenterX(), box.exactCenterY(), long)
        return result(done).put("method", "gesture").put("node", json(node))
    }

    private fun clickItself(node: AccessibilityNodeInfo, long: Boolean): Boolean {
        val action = if (long) AccessibilityNodeInfo.ACTION_LONG_CLICK else AccessibilityNodeInfo.ACTION_CLICK
        val clickable = if (long) node.isLongClickable else node.isClickable
        return clickable && node.performAction(action)
    }

    private fun touch(x: Float, y: Float, long: Boolean): Boolean {
        val path = Path().apply { moveTo(x, y) }
        return gesture(path, if (long) LONG_PRESS_MS else TAP_MS)
    }

    private fun swipe(request: JSONObject): JSONObject {
        val path = Path().apply {
            moveTo(request.getInt("x1").toFloat(), request.getInt("y1").toFloat())
            lineTo(request.getInt("x2").toFloat(), request.getInt("y2").toFloat())
        }
        return result(gesture(path, request.optLong("ms", SWIPE_MS)))
    }

    private fun gesture(path: Path, durationMs: Long): Boolean {
        val latch = CountDownLatch(1)
        var done = false
        val stroke = GestureDescription.Builder().addStroke(GestureDescription.StrokeDescription(path, 0, durationMs)).build()
        val accepted = dispatchGesture(stroke, object : GestureResultCallback() {
            override fun onCompleted(gestureDescription: GestureDescription?) {
                done = true
                latch.countDown()
            }

            override fun onCancelled(gestureDescription: GestureDescription?) {
                latch.countDown()
            }
        }, null)
        if (!accepted) return false
        latch.await(durationMs + GESTURE_GRACE_MS, TimeUnit.MILLISECONDS)
        return done
    }

    private fun typeText(request: JSONObject): JSONObject {
        val field = (if (hasTarget(request)) target(request) else null) ?: focusedField()
            ?: return failure("nenhum campo de texto")
        field.performAction(AccessibilityNodeInfo.ACTION_FOCUS)
        val args = Bundle().apply {
            putCharSequence(AccessibilityNodeInfo.ACTION_ARGUMENT_SET_TEXT_CHARSEQUENCE, request.optString("value"))
        }
        val done = field.performAction(AccessibilityNodeInfo.ACTION_SET_TEXT, args)
        field.refresh()
        return result(done).put("node", json(field))
    }

    private fun paste(request: JSONObject): JSONObject {
        val field = target(request) ?: focusedField() ?: return failure("nenhum campo de texto")
        return result(field.performAction(AccessibilityNodeInfo.ACTION_PASTE)).put("node", json(field))
    }

    private fun scroll(request: JSONObject): JSONObject {
        val node = target(request) ?: visible().firstOrNull { it.isScrollable } ?: return failure("nada para rolar")
        val action = if (request.optBoolean("back", false)) {
            AccessibilityNodeInfo.ACTION_SCROLL_BACKWARD
        } else {
            AccessibilityNodeInfo.ACTION_SCROLL_FORWARD
        }
        return result(node.performAction(action))
    }

    private fun global(which: String): JSONObject {
        val action = when (which) {
            "back" -> GLOBAL_ACTION_BACK
            "home" -> GLOBAL_ACTION_HOME
            "recent" -> GLOBAL_ACTION_RECENTS
            else -> return failure("global desconhecida: $which")
        }
        return result(performGlobalAction(action))
    }

    companion object {
        const val ACTION = "io.github.emersonlimaa.mylinux.HANDS"
        const val VERSION = 1
        private const val MAX_NODES = 2500
        private const val MAX_DEPTH = 60
        private const val TAP_MS = 60L
        private const val LONG_PRESS_MS = 700L
        private const val SWIPE_MS = 350L
        private const val GESTURE_GRACE_MS = 3_000L
        private val TARGET_KEYS = listOf("text", "desc", "id", "hint", "anyText")
    }
}
