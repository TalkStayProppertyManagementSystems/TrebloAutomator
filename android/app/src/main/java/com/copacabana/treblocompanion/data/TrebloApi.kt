package com.copacabana.treblocompanion.data

import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import org.json.JSONObject
import java.util.concurrent.TimeUnit

class TrebloApi(
    private val client: OkHttpClient = OkHttpClient.Builder()
        .cookieJar(WebViewCookieJar())
        .connectTimeout(30, TimeUnit.SECONDS)
        .readTimeout(60, TimeUnit.SECONDS)
        .build(),
) {
    companion object {
        const val BASE = "https://treblo.com"
        private val JSON = "application/json; charset=utf-8".toMediaType()
    }

    suspend fun hasSession(): Boolean = withContext(Dispatchers.IO) {
        try {
            val request = Request.Builder()
                .url("$BASE/api/v1/projects?pageSize=1")
                .get()
                .header("Accept", "application/json")
                .build()
            client.newCall(request).execute().use { response ->
                response.isSuccessful
            }
        } catch (_: Exception) {
            false
        }
    }

    suspend fun listProjects(): List<Project> = withContext(Dispatchers.IO) {
        val payload = getJson("$BASE/api/v1/projects?pageSize=100")
        val entities = payload.optJSONObject("entities")?.optJSONObject("projects")
            ?: JSONObject()
        val ids = payload.optJSONObject("data")?.optJSONArray("projectIds")
        val projects = mutableListOf<Project>()
        if (ids != null) {
            for (i in 0 until ids.length()) {
                val id = ids.optString(i)
                val project = entities.optJSONObject(id) ?: continue
                projects += Project(
                    id = project.optString("id", id),
                    title = project.optString("title", "Sem título"),
                    favorite = project.optBoolean("favorite", false),
                )
            }
        }
        projects
    }

    suspend fun listTracks(projectId: String): List<Track> = withContext(Dispatchers.IO) {
        val tracks = mutableListOf<Track>()
        var cursor: String? = null
        var guard = 0
        do {
            val query = buildString {
                append("pageSize=100")
                if (!cursor.isNullOrBlank()) append("&cursor=").append(cursor)
            }
            val payload = getJson("$BASE/api/v1/projects/$projectId/tracks?$query")
            val entities = payload.optJSONObject("entities")?.optJSONObject("tracks")
                ?: JSONObject()
            val ids = payload.optJSONObject("data")?.optJSONArray("trackIds")
            if (ids != null) {
                for (i in 0 until ids.length()) {
                    val id = ids.optString(i)
                    val track = entities.optJSONObject(id) ?: continue
                    val status = track.optString("status")
                    val songPath = track.optString("songPath")
                    if (status == "SUCCESS" && songPath.isNotBlank()) {
                        tracks += Track(
                            id = track.optString("id", id),
                            title = track.optString("title", "Sem título"),
                            source = songPath,
                            favorite = track.optBoolean("favorite", false),
                            duration = track.optDouble("duration", 0.0),
                            createdAt = track.optString("createdAt")
                                .ifBlank { track.optString("created_at") }
                                .ifBlank { track.optString("updatedAt") }
                                .ifBlank { track.optString("updated_at") },
                            apiIndex = tracks.size,
                        )
                    }
                }
            }
            cursor = payload.optJSONObject("data")?.optString("nextCursor")?.takeIf {
                it.isNotBlank() && it != "null"
            }
            guard += 1
        } while (cursor != null && guard < 50)
        tracks
    }

    suspend fun setFavorite(trackId: String, desired: Boolean) = withContext(Dispatchers.IO) {
        val url = "$BASE/api/v1/tracks/$trackId/favorite"
        val request = if (desired) {
            Request.Builder().url(url).put(ByteArray(0).toRequestBody(null)).build()
        } else {
            Request.Builder().url(url).delete().build()
        }
        client.newCall(request).execute().use { response ->
            if (!response.isSuccessful) {
                throw ApiException("Favorito HTTP ${response.code}")
            }
        }
    }

    suspend fun renameTrack(trackId: String, title: String) = withContext(Dispatchers.IO) {
        val body = JSONObject().put("title", title).toString().toRequestBody(JSON)
        val request = Request.Builder()
            .url("$BASE/api/v1/tracks/$trackId/title")
            .patch(body)
            .build()
        client.newCall(request).execute().use { response ->
            if (!response.isSuccessful) {
                throw ApiException("Rename HTTP ${response.code}")
            }
        }
    }

    suspend fun trashTrack(trackId: String) = withContext(Dispatchers.IO) {
        val body = JSONObject()
            .put("trackIds", org.json.JSONArray().put(trackId))
            .toString()
            .toRequestBody(JSON)
        val request = Request.Builder()
            .url("$BASE/api/v1/tracks/trash")
            .post(body)
            .build()
        client.newCall(request).execute().use { response ->
            if (!response.isSuccessful) {
                throw ApiException("Lixeira HTTP ${response.code}")
            }
        }
    }

    private fun getJson(url: String): JSONObject {
        val request = Request.Builder()
            .url(url)
            .get()
            .header("Accept", "application/json")
            .build()
        client.newCall(request).execute().use { response ->
            val text = response.body?.string().orEmpty()
            if (!response.isSuccessful) {
                throw ApiException("HTTP ${response.code}: ${text.take(200)}")
            }
            return JSONObject(text.ifBlank { "{}" })
        }
    }
}

class ApiException(message: String) : Exception(message)
