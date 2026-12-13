package io.github.emersonlimaa.mylinux.net

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable

@Serializable data class Routine(
    val id: String,
    val name: String,
    val icon: String = "",
    val color: String = DEFAULT_ROUTINE_COLOR,
    val summary: String = "",
)

@Serializable data class ActiveRoutine(val id: String, val name: String, val since: Long = 0)

@Serializable data class Routines(
    val list: List<Routine> = emptyList(),
    val active: ActiveRoutine? = null,
    val templates: List<Routine> = emptyList(),
)

@Serializable data class RoutineResult(
    val routines: Routines,
    val alerts: List<String> = emptyList(),
    val name: String? = null,
    val created: String? = null,
)

@Serializable data class RoutineItem(
    val type: String,
    val app: String = "",
    val open: String = "",
    val then: String = "",
    val sites: List<String> = emptyList(),
    val browser: String = "",
    val profile: String = "",
    @SerialName("as_app") val asApp: Boolean = false,
    val command: String = "",
    val monitor: String = "",
    val place: String = "",
)

@Serializable data class RoutineDetail(
    val id: String = "",
    val name: String = "",
    val icon: String = DEFAULT_ROUTINE_ICON,
    val color: String = DEFAULT_ROUTINE_COLOR,
    val items: List<RoutineItem> = emptyList(),
    val dnd: Boolean = false,
    val power: String = "",
    val shortcut: Boolean = true,
)

@Serializable data class Option(val id: String, val name: String)

@Serializable data class BrowserOption(val id: String, val name: String, val profiles: List<Option> = emptyList())

@Serializable data class MonitorOption(
    val id: String,
    val name: String,
    val primary: Boolean = false,
    val x: Int = 0,
    val y: Int = 0,
    val width: Int = 1920,
    val height: Int = 1080,
)

@Serializable data class PlaceOption(val id: String, val name: String, val rect: List<Double>? = null)

@Serializable data class RoutineOptions(
    val apps: List<Option> = emptyList(),
    val browsers: List<BrowserOption> = emptyList(),
    @SerialName("default_browser") val defaultBrowser: String = "",
    val monitors: List<MonitorOption> = emptyList(),
    val places: List<PlaceOption> = emptyList(),
    val power: List<Option> = emptyList(),
    @SerialName("power_available") val powerAvailable: Boolean = true,
    val icons: List<String> = emptyList(),
    val colors: List<String> = emptyList(),
)

@Serializable data class SavedRoutine(val routine: RoutineDetail, val routines: Routines)

const val DEFAULT_ROUTINE_ICON = "starred-symbolic"
const val DEFAULT_ROUTINE_COLOR = "#1c71d8"
