package io.github.emersonlimaa.mylinux.net

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable

@Serializable data class Hello(val app: String, val version: String, val name: String, val fp: String)

@Serializable data class PairStart(val request: String, val iterations: Int, val fp: String)

@Serializable data class Paired(val token: String, val id: String, val name: String)

@Serializable data class PcState(
    val pc: PcInfo,
    val theme: ThemeState,
    val music: Music? = null,
    val volume: Volume? = null,
    val wallpaper: WallpaperState,
    val system: SystemState,
    val routines: Routines = Routines(),
    val services: List<PcService> = emptyList(),
    val power: List<String> = emptyList(),
    val downloads: DownloadsSummary? = null,
    val requests: List<Request>? = null,
    val voice: PcVoice? = null,
    val today: Today? = null,
)

@Serializable data class PcInfo(val name: String, val version: String)

@Serializable data class ThemeState(
    val applied: Boolean,
    val dark: Boolean,
    val accent: String,
    val tone: String,
    val intensity: Int,
    val palette: String = "",
    val source: String = "manual",
    val variant: String = "auto",
)

@Serializable data class Lyrics(val previous: String = "", val current: String = "", val next: String = "")

@Serializable data class Music(
    val player: String,
    val title: String,
    val artist: String = "",
    val album: String = "",
    val playing: Boolean,
    val position: Long = 0,
    val duration: Long = 0,
    val cover: String = "",
    val lyrics: Lyrics? = null,
    @SerialName("fetching_lyrics") val fetchingLyrics: Boolean = false,
    @SerialName("can_previous") val canPrevious: Boolean = true,
    @SerialName("can_next") val canNext: Boolean = true,
)

@Serializable data class Volume(val level: Double, val muted: Boolean)

@Serializable data class WallpaperState(
    @SerialName("auto_rotate") val autoRotate: Boolean,
    val interval: Int,
    val current: String = "",
)

@Serializable data class Claude(val tokens: Long, val resetsAt: String? = null, val sessions: Int = 0)

@Serializable data class SystemState(
    val cpu: Int,
    val ram: Int,
    val temperature: Int? = null,
    val claude: Claude? = null,
    val memory: Usage? = null,
    val disk: Usage? = null,
)

@Serializable data class Usage(val used: Long = 0, val total: Long = 0) {
    val inUse: Long
        get() = used
    val percent: Int
        get() = if (total > 0) (used * 100 / total).toInt() else 0
}

@Serializable data class Palette(val id: String, val name: String, val accent: String, val tone: String)

@Serializable data class Variant(val id: String, val name: String)

@Serializable data class ColorOptions(val palettes: List<Palette>, val variants: List<Variant>)

@Serializable data class Look(val id: String, val name: String, val description: String, val ready: Boolean)

@Serializable data class Wallpapers(
    val folder: String,
    val images: List<String>,
    @SerialName("auto_rotate") val autoRotate: Boolean,
    val interval: Int,
)

@Serializable data class Task(val id: String, val text: String, val done: Boolean)

@Serializable data class PcService(
    val unit: String,
    val system: Boolean = false,
    val name: String,
    val detail: String = "",
    val state: String,
    val time: String = "",
    val url: String = "",
    val canControl: Boolean = false,
)

@Serializable data class ServicesResult(val services: List<PcService>)

@Serializable data class PowerResult(val action: String, val message: String = "")

@Serializable data class ApiErrorBody(val error: String = "", val remaining: Int? = null)

@Serializable data class Done(val message: String = "")
