package io.github.emersonlimaa.mylinux.net

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable

@Serializable data class DownloadCounts(
    val downloading: Int = 0,
    val queue: Int = 0,
    val paused: Int = 0,
    val failed: Int = 0,
    val canceled: Int = 0,
    val completed: Int = 0,
)

@Serializable data class PcDownload(
    val id: String,
    val title: String,
    val state: String,
    val source: String = "",
    @SerialName("source_name") val sourceName: String = "",
    val fraction: Double? = null,
    val downloaded: Long? = null,
    val total: Long? = null,
    val remaining: Long? = null,
    val speed: Double? = null,
    val eta: Long? = null,
    val message: String? = null,
    val actions: List<String> = emptyList(),
)

@Serializable data class DownloadSource(
    val id: String,
    val name: String,
    val kind: String = "",
    val url: String = "",
    val online: Boolean = false,
    val error: String? = null,
    val count: Int = 0,
)

@Serializable data class DownloadsSummary(
    val counts: DownloadCounts = DownloadCounts(),
    val remaining: Long = 0,
    val unsized: Int = 0,
    val speed: Double? = null,
    @SerialName("downloading_now") val downloadingNow: List<PcDownload> = emptyList(),
    val sources: List<DownloadSource> = emptyList(),
)

@Serializable data class PcDownloads(
    val counts: DownloadCounts = DownloadCounts(),
    val remaining: Long = 0,
    val unsized: Int = 0,
    val speed: Double? = null,
    val sources: List<DownloadSource> = emptyList(),
    val downloading: List<PcDownload> = emptyList(),
    val queue: List<PcDownload> = emptyList(),
    val finished: List<PcDownload> = emptyList(),
) {
    val summary: DownloadsSummary
        get() = DownloadsSummary(counts, remaining, unsized, speed, downloading.take(SUMMARY_DOWNLOADS), sources)

    private companion object {
        const val SUMMARY_DOWNLOADS = 3
    }
}
