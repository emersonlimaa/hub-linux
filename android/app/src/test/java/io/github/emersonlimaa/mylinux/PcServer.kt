package io.github.emersonlimaa.mylinux

import org.junit.Assume.assumeTrue
import java.io.File
import java.nio.file.Files
import java.util.concurrent.TimeUnit

class PcServer private constructor(val process: Process, val port: Int, val home: File) {
    fun stop() {
        process.destroy()
        process.waitFor(STOP_WAIT_S, TimeUnit.SECONDS)
        home.deleteRecursively()
    }

    companion object {
        private const val START_TIMEOUT_MS = 30_000L
        private const val STOP_WAIT_S = 5L
        private val LISTENING = Regex("ouvindo na porta (\\d+)")
        private val XDG_DIRS = listOf(
            "XDG_CONFIG_HOME" to "config",
            "XDG_DATA_HOME" to "data",
            "XDG_CACHE_HOME" to "cache",
            "XDG_RUNTIME_DIR" to "run",
        )

        fun start(prefix: String): PcServer {
            val src = System.getProperty("mylinux.src")?.let(::File)
            assumeTrue("the MyLinux sources are not available", src != null && File(src, "mylinux").isDirectory)
            val home = Files.createTempDirectory(prefix).toFile()
            val builder = ProcessBuilder("python3", "-m", "mylinux", "remote", "serve", "--port", "0", "--no-mdns")
                .redirectErrorStream(true)
            isolate(builder.environment(), src!!, home)
            val process = builder.start()
            val reader = process.inputStream.bufferedReader()
            val deadline = System.currentTimeMillis() + START_TIMEOUT_MS
            while (System.currentTimeMillis() < deadline) {
                val line = reader.readLine() ?: break
                val port = LISTENING.find(line)?.groupValues?.get(1)?.toInt() ?: continue
                Thread { reader.forEachLine { } }.apply { isDaemon = true }.start()
                return PcServer(process, port, home)
            }
            process.destroy()
            home.deleteRecursively()
            error("the server did not start")
        }

        private fun isolate(env: MutableMap<String, String>, src: File, home: File) {
            env["PYTHONPATH"] = src.path
            for ((name, dir) in XDG_DIRS) env[name] = File(home, dir).apply { mkdirs() }.path
            env["GSETTINGS_BACKEND"] = "memory"
            env["HOME"] = home.path
            env["DBUS_SESSION_BUS_ADDRESS"] = "unix:path=${File(home, "no-dbus").path}"
        }
    }
}
