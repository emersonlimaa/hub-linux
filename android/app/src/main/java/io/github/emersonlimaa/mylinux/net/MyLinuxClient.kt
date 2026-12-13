package io.github.emersonlimaa.mylinux.net

import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonObjectBuilder
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.put
import kotlinx.serialization.json.putJsonObject
import java.io.IOException
import java.net.URL
import java.net.URLEncoder
import javax.net.ssl.HostnameVerifier
import javax.net.ssl.HttpsURLConnection

class ApiException(val status: Int, message: String, val remaining: Int? = null) : IOException(message)

class MyLinuxClient(
    val host: String,
    val port: Int,
    val fingerprint: String?,
    private val token: String? = null,
) {
    private val trust = PinnedTrust(fingerprint)
    private val sockets = trust.socketFactory()

    val seenFingerprint: String? get() = trust.seen

    fun withToken(token: String, fingerprint: String) = MyLinuxClient(host, port, fingerprint, token)

    suspend fun hello(): Hello = decode(request("GET", "/hello"))

    suspend fun startPairing(device: String): PairStart =
        decode(request("POST", "/pair/request", json { put("device", device) }))

    suspend fun confirmPairing(requestId: String, proof: String): Paired =
        decode(request("POST", "/pair/confirm", json { put("request", requestId); put("proof", proof) }))

    suspend fun state(): PcState = decode(request("GET", "/state"))

    suspend fun colorOptions(): ColorOptions = decode(request("GET", "/colors"))

    suspend fun setColors(body: JsonObject): ThemeState = decode(request("POST", "/colors", body))

    suspend fun resetColors(): ThemeState = decode(request("POST", "/colors/reset"))

    suspend fun setDark(dark: Boolean): ThemeState = decode(request("POST", "/mode", json { put("dark", dark) }))

    suspend fun looks(): List<Look> = decode(request("GET", "/themes"))

    suspend fun lookPreview(id: String): ByteArray = request("GET", "/themes/${encode(id)}/preview")

    suspend fun applyLook(id: String) {
        request("POST", "/themes/${encode(id)}/apply")
    }

    suspend fun wallpapers(): Wallpapers = decode(request("GET", "/wallpapers"))

    suspend fun wallpaperThumb(name: String): ByteArray = request("GET", "/wallpapers/thumbnail?name=${encode(name)}")

    suspend fun useWallpaper(name: String) {
        request("POST", "/wallpapers/use", json { put("name", name) })
    }

    suspend fun nextWallpaper() {
        request("POST", "/wallpapers/next")
    }

    suspend fun setRotation(on: Boolean, minutes: Int) {
        request("POST", "/wallpapers/auto-rotate", json { put("on", on); put("interval", minutes) })
    }

    suspend fun uploadWallpaper(name: String, jpeg: ByteArray) {
        request("POST", "/wallpapers/upload?name=${encode(name)}", raw = jpeg, contentType = "image/jpeg")
    }

    suspend fun tasks(): List<Task> = decode(request("GET", "/tasks"))

    suspend fun addTask(text: String): List<Task> = decode(request("POST", "/tasks", json { put("text", text) }))

    suspend fun toggleTask(id: String): List<Task> = decode(request("POST", "/tasks/${encode(id)}/toggle"))

    suspend fun removeTask(id: String): List<Task> = decode(request("DELETE", "/tasks/${encode(id)}"))

    suspend fun music(action: String) {
        request("POST", "/music/${encode(action)}")
    }

    suspend fun cover(): ByteArray = request("GET", "/music/cover")

    suspend fun volume(step: Int) {
        request("POST", "/volume", json { put("step", step) })
    }

    suspend fun toggleMute() {
        request("POST", "/volume", json { put("muted", "toggle") })
    }

    suspend fun startRoutine(id: String): RoutineResult = decode(request("POST", "/routines/${encode(id)}/start"))

    suspend fun stopRoutine(): RoutineResult = decode(request("POST", "/routines/stop"))

    suspend fun routineOptions(): RoutineOptions = decode(request("GET", "/routines/options"))

    suspend fun routine(id: String): RoutineDetail = decode(request("GET", "/routines/${encode(id)}/edit"))

    suspend fun saveRoutine(routine: RoutineDetail): SavedRoutine =
        decode(request("POST", "/routines", JSON.encodeToJsonElement(RoutineDetail.serializer(), routine)))

    suspend fun deleteRoutine(id: String): RoutineResult = decode(request("DELETE", "/routines/${encode(id)}"))

    suspend fun createRoutine(template: String): RoutineResult =
        decode(request("POST", "/routines/templates/${encode(template)}/create"))

    suspend fun appIcon(id: String): ByteArray = request("GET", "/apps/icon?id=${encode(id)}")

    suspend fun serviceAction(unit: String, action: String): ServicesResult =
        decode(request("POST", "/services/${encode(unit)}/${encode(action)}"))

    suspend fun servers(): Servers = decode(request("GET", "/servers"))

    suspend fun serverAction(key: String, action: String, confirmed: Boolean = false): ServerResult =
        decode(request("POST", "/servers/action", json { put("key", key); put("action", action); put("confirmed", confirmed) }))

    suspend fun downloads(): PcDownloads = decode(request("GET", "/downloads"))

    suspend fun downloadAction(action: String, id: String): Done =
        decode(request("POST", "/downloads/${encode(action)}", json { put("id", id) }))

    suspend fun markToday(id: String, state: String) {
        request("POST", "/today/${encode(id)}", json { put("state", state) })
    }

    suspend fun claudeSessions(): ClaudeSessions = decode(request("GET", "/claude"))

    suspend fun claudeSession(
        id: String,
        since: Long? = null,
        generation: String? = null,
        version: String? = null,
        waitSeconds: Int = 0,
    ): ClaudeDetail {
        val params = buildList {
            if (since != null && !generation.isNullOrEmpty()) {
                add("since=$since")
                add("generation=${encode(generation)}")
            }
            if (!version.isNullOrEmpty() && waitSeconds > 0) {
                add("version=${encode(version)}")
                add("wait=$waitSeconds")
            }
        }
        return decode(request("GET", "/claude/${encode(id)}${query(params)}"))
    }

    suspend fun claudeReply(id: String, text: String, follow: Boolean = false): ClaudeReplied =
        decode(request("POST", "/claude/${encode(id)}/reply", json { put("text", text); put("follow", follow) }))

    suspend fun claudeAlerts(version: Long? = null, waitSeconds: Int = 0): ClaudeAlerts {
        val params = if (version == null) emptyList() else listOf("version=$version", "wait=$waitSeconds")
        return decode(request("GET", "/claude/alerts${query(params)}"))
    }

    suspend fun transfer(version: String? = null): TransferList {
        val params = if (version == null) emptyList() else listOf("version=${encode(version)}")
        return decode(request("GET", "/transfer${query(params)}"))
    }

    suspend fun transferText(id: String): TransferText = decode(request("GET", "/transfer/${encode(id)}/text"))

    suspend fun transferImage(id: String): ByteArray = request("GET", "/transfer/${encode(id)}/image")

    suspend fun transferThumb(id: String): ByteArray = request("GET", "/transfer/${encode(id)}/thumbnail")

    suspend fun sendText(text: String): TransferSent =
        decode(request("POST", "/transfer/text", json { put("text", text) }))

    suspend fun sendImage(bytes: ByteArray, mime: String): TransferSent =
        decode(request("POST", "/transfer/image", raw = bytes, contentType = mime))

    suspend fun transferToPc(id: String): TransferSent = decode(request("POST", "/transfer/${encode(id)}/pc"))

    suspend fun transferDelete(id: String) {
        request("DELETE", "/transfer/${encode(id)}")
    }

    suspend fun transferClear() {
        request("DELETE", "/transfer")
    }

    suspend fun ask(text: String, voice: Boolean = false): Request =
        decode(request("POST", "/requests", json { put("text", text); if (voice) put("voice", true) }))

    suspend fun pcVoice(on: Boolean): PcVoice = decode(request("POST", "/requests/voice", json { put("on", on) }))

    suspend fun smarthome(fresh: Boolean = false): Smarthome =
        decode(request("GET", "/smarthome${query(if (fresh) listOf("fresh=1") else emptyList())}"))

    suspend fun smarthomeAction(id: String, action: String, value: String? = null): SmarthomeDevice =
        decode(request("POST", "/smarthome/action", json {
            put("id", id)
            put("action", action)
            if (value != null) put("value", value)
        }))

    suspend fun smarthomeKinds(): ProviderKinds = decode(request("GET", "/smarthome/kinds"))

    suspend fun smarthomeProviders(): SmarthomeProviders = decode(request("GET", "/smarthome/providers"))

    suspend fun addSmarthomeProvider(kind: String, values: Map<String, String>): SmarthomeProviders =
        decode(request("POST", "/smarthome/providers/add", json {
            put("kind", kind)
            putJsonObject("values") { values.forEach { (name, value) -> put(name, value) } }
        }))

    suspend fun removeSmarthomeProvider(id: String): SmarthomeProviders =
        decode(request("POST", "/smarthome/providers/remove", json { put("id", id) }))

    suspend fun lock() {
        request("POST", "/lock")
    }

    suspend fun power(action: String): PowerResult =
        decode(request("POST", "/pc/${encode(action)}", json { put("confirmed", true) }))

    private inline fun <reified T> decode(bytes: ByteArray): T = JSON.decodeFromString(bytes.decodeToString())

    private suspend fun request(
        method: String,
        path: String,
        body: JsonElement? = null,
        raw: ByteArray? = null,
        contentType: String = "application/json",
    ): ByteArray = withContext(Dispatchers.IO) {
        val connection = URL("https://$host:$port$path").openConnection() as HttpsURLConnection
        try {
            connection.sslSocketFactory = sockets
            connection.hostnameVerifier = ACCEPT_ANY_HOSTNAME
            connection.connectTimeout = CONNECT_TIMEOUT_MS
            connection.readTimeout = READ_TIMEOUT_MS
            connection.requestMethod = method
            connection.useCaches = false
            token?.let { connection.setRequestProperty("Authorization", "Bearer $it") }
            (raw ?: body?.toString()?.toByteArray())?.let { payload -> send(connection, payload, contentType) }
            readResponse(connection)
        } finally {
            connection.disconnect()
        }
    }

    private fun send(connection: HttpsURLConnection, payload: ByteArray, contentType: String) {
        connection.doOutput = true
        connection.setRequestProperty("Content-Type", contentType)
        connection.setFixedLengthStreamingMode(payload.size)
        connection.outputStream.use { it.write(payload) }
    }

    private fun readResponse(connection: HttpsURLConnection): ByteArray {
        val status = connection.responseCode
        val ok = status in 200..299
        val stream = if (ok) connection.inputStream else connection.errorStream
        val bytes = stream?.use { it.readBytes() } ?: ByteArray(0)
        if (ok) return bytes
        val error = runCatching { JSON.decodeFromString<ApiErrorBody>(bytes.decodeToString()) }.getOrNull()
        throw ApiException(status, error?.error?.ifBlank { null } ?: "o PC respondeu $status", error?.remaining)
    }

    companion object {
        const val DEFAULT_PORT = 47380
        private const val CONNECT_TIMEOUT_MS = 2_500
        private const val READ_TIMEOUT_MS = 90_000

        val ACCEPT_ANY_HOSTNAME = HostnameVerifier { _, _ -> true }

        val JSON = Json {
            ignoreUnknownKeys = true
            explicitNulls = false
        }

        private fun encode(text: String) = URLEncoder.encode(text, "UTF-8").replace("+", "%20")

        private fun query(params: List<String>) = if (params.isEmpty()) "" else params.joinToString("&", prefix = "?")

        fun json(build: JsonObjectBuilder.() -> Unit): JsonObject = buildJsonObject(build)

        fun parseAddress(text: String): Pair<String, Int>? {
            val clean = text.trim().removePrefix("https://").removePrefix("http://").trimEnd('/')
            if (clean.isEmpty() || clean.contains(' ')) return null
            val host = clean.substringBefore(':')
            val port = clean.substringAfter(':', "").ifEmpty { "$DEFAULT_PORT" }.toIntOrNull() ?: return null
            return if (host.isNotEmpty() && port in 1..65535) host to port else null
        }
    }
}
