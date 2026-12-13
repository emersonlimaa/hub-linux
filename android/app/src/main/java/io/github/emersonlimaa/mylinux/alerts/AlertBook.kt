package io.github.emersonlimaa.mylinux.alerts

import io.github.emersonlimaa.mylinux.net.ClaudeAlert

class AlertBook {
    data class Changes(val post: List<ClaudeAlert>, val cancel: List<String>)

    private val shown = mutableMapOf<String, String>()

    @Synchronized
    fun update(alerts: List<ClaudeAlert>): Changes {
        val now = alerts.associateBy { it.session }
        val cancel = shown.keys.filter { it !in now }
        val post = alerts.filter { shown[it.session] != key(it) }
        cancel.forEach(shown::remove)
        post.forEach { shown[it.session] = key(it) }
        return Changes(post, cancel)
    }

    @Synchronized
    fun clear(): List<String> = shown.keys.toList().also { shown.clear() }

    private fun key(alert: ClaudeAlert) = "${alert.reason}|${alert.title}|${alert.text}|${alert.folder}"
}
