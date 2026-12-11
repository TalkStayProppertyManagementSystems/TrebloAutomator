from __future__ import annotations

import json
import random
import re
from typing import Any, Callable

from PySide6.QtCore import QTimer, Qt, QUrl
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
from PySide6.QtWidgets import (
    QComboBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QSizePolicy,
    QSlider,
    QVBoxLayout,
    QWidget,
)


SCORES = ("1", "3", "5", "7", "9", "9.3", "9.5", "9.7", "10")
_SCORE_PREFIX = re.compile(r"^\+\s*(?:1|3|5|7|9(?:[.,][357])?|10)\s+", re.I)


class ProjectPlayer(QFrame):
    """Player compacto sincronizado com projetos e faixas do Treblo."""

    def __init__(self, browser_panel: Any, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("PlayerCard")
        self.setSizePolicy(
            QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Expanding
        )
        self.browser_panel = browser_panel
        self.tracks: list[dict[str, Any]] = []
        self.current_index = -1
        self._heard_marked: set[str] = set()
        self._request_id = 0
        self._initial_refresh_done = False
        self.preferred_project_id = ""

        self.audio_output = QAudioOutput(self)
        self.audio_output.setVolume(0.85)
        self.player = QMediaPlayer(self)
        self.player.setAudioOutput(self.audio_output)
        self.player.positionChanged.connect(self._on_position)
        self.player.durationChanged.connect(self._on_duration)
        self.player.playbackStateChanged.connect(self._on_playback_state)
        self.player.mediaStatusChanged.connect(self._on_media_status)
        self.player.errorOccurred.connect(self._on_player_error)

        root = QVBoxLayout(self)
        root.setContentsMargins(10, 9, 10, 9)
        root.setSpacing(5)

        title_row = QHBoxLayout()
        title = QLabel("Player do projeto")
        title.setStyleSheet("font-weight: 700; color: #ffffff;")
        title_row.addWidget(title)
        title_row.addStretch()
        self.refresh_button = QPushButton("↻")
        self.refresh_button.setToolTip("Atualizar projetos e músicas")
        self.refresh_button.setFixedSize(28, 28)
        self.refresh_button.clicked.connect(self.refresh_projects)
        title_row.addWidget(self.refresh_button)
        root.addLayout(title_row)

        self.project_combo = QComboBox()
        self.project_combo.setToolTip("Selecione o projeto que deseja ouvir")
        self.project_combo.currentIndexChanged.connect(self._on_project_changed)
        root.addWidget(self.project_combo)

        self.track_list = QListWidget()
        self.track_list.setMinimumHeight(72)
        self.track_list.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding
        )
        self.track_list.setToolTip("Clique duas vezes para tocar")
        self.track_list.currentRowChanged.connect(self._on_track_selected)
        self.track_list.itemDoubleClicked.connect(lambda _item: self.play_selected())
        root.addWidget(self.track_list, 1)

        self.now_playing = QLabel("Selecione um projeto")
        self.now_playing.setWordWrap(True)
        self.now_playing.setStyleSheet(
            "color: #b8c0d4; font-size: 11px; font-weight: 600;"
        )
        root.addWidget(self.now_playing)

        transport = QHBoxLayout()
        transport.setSpacing(4)
        self.prev_button = QPushButton("⏮")
        self.play_button = QPushButton("▶")
        self.next_button = QPushButton("⏭")
        self.favorite_button = QPushButton("♡")
        for button in (
            self.prev_button,
            self.play_button,
            self.next_button,
            self.favorite_button,
        ):
            button.setFixedSize(34, 30)
        self.prev_button.setToolTip("Música anterior")
        self.play_button.setToolTip("Tocar / pausar")
        self.next_button.setToolTip("Próxima música")
        self.favorite_button.setToolTip("Favoritar no Treblo")
        self.prev_button.clicked.connect(self.play_previous)
        self.play_button.clicked.connect(self.toggle_play)
        self.next_button.clicked.connect(self.play_next)
        self.favorite_button.clicked.connect(self.favorite_selected)
        transport.addWidget(self.prev_button)
        transport.addWidget(self.play_button)
        transport.addWidget(self.next_button)
        transport.addWidget(self.favorite_button)
        self.play_mode = QComboBox()
        self.play_mode.addItem("Sequência", "sequence")
        self.play_mode.addItem("Aleatório", "shuffle")
        self.play_mode.addItem("Repetir 1", "repeat")
        self.play_mode.setToolTip("Ordem de reprodução")
        transport.addWidget(self.play_mode, 1)
        root.addLayout(transport)

        progress = QHBoxLayout()
        self.elapsed_label = QLabel("0:00")
        self.total_label = QLabel("0:00")
        self.progress_slider = QSlider(Qt.Orientation.Horizontal)
        self.progress_slider.setRange(0, 0)
        self.progress_slider.sliderMoved.connect(self.player.setPosition)
        self.elapsed_label.setStyleSheet("font-size: 10px; color: #8b93a7;")
        self.total_label.setStyleSheet("font-size: 10px; color: #8b93a7;")
        progress.addWidget(self.elapsed_label)
        progress.addWidget(self.progress_slider, 1)
        progress.addWidget(self.total_label)
        root.addLayout(progress)

        score_title = QLabel("Nota — renomeia e favorita")
        score_title.setStyleSheet("font-size: 10px; color: #8b93a7;")
        root.addWidget(score_title)
        scores = QGridLayout()
        scores.setHorizontalSpacing(4)
        scores.setVerticalSpacing(4)
        for index, score in enumerate(SCORES):
            button = QPushButton(score)
            button.setObjectName("ScoreButton")
            button.setFixedSize(34, 28)
            button.setToolTip(f"Dar nota {score}, renomear e favoritar")
            button.clicked.connect(
                lambda _checked=False, value=score: self.rate_selected(value)
            )
            scores.addWidget(button, index // 5, index % 5)
        root.addLayout(scores)

        self._set_controls_enabled(False)
        self.browser_panel.view.loadFinished.connect(self._on_browser_loaded)

    def _on_browser_loaded(self, ok: bool) -> None:
        if (
            ok
            and not self._initial_refresh_done
            and "treblo.com" in self.browser_panel.view.url().host().lower()
        ):
            self._initial_refresh_done = True
            QTimer.singleShot(2500, self.refresh_projects)

    def refresh_projects(self) -> None:
        self.refresh_button.setEnabled(False)
        self.now_playing.setText("Atualizando projetos…")
        script = """
        (async () => {
          const response = await fetch('/api/v1/projects?pageSize=100');
          if (!response.ok) throw new Error('Projetos: HTTP ' + response.status);
          const payload = await response.json();
          const entities = (payload.entities || {}).projects || {};
          const projects = [];
          for (const id of ((payload.data || {}).projectIds || [])) {
            const project = entities[id];
            if (project) projects.push({
              id: project.id, title: project.title || 'Sem título',
              favorite: !!project.favorite
            });
          }
          return projects;
        })()
        """
        self._run_async(script, self._apply_projects)

    def _apply_projects(self, result: Any) -> None:
        self.refresh_button.setEnabled(True)
        if not isinstance(result, list):
            self.now_playing.setText(f"Não foi possível listar projetos: {result}")
            return
        current_id = self.project_combo.currentData()
        self.project_combo.blockSignals(True)
        self.project_combo.clear()
        for project in result:
            title = str(project.get("title") or "Sem título")
            if project.get("favorite"):
                title = "♥ " + title
            self.project_combo.addItem(title, str(project.get("id") or ""))
        selected = self.project_combo.findData(current_id)
        if selected < 0 and self.preferred_project_id:
            selected = self.project_combo.findData(self.preferred_project_id)
        if selected < 0:
            selected = self._project_index_from_browser_url()
        self.project_combo.setCurrentIndex(max(0, selected))
        self.project_combo.blockSignals(False)
        if self.project_combo.count():
            self._on_project_changed(self.project_combo.currentIndex())
        else:
            self.now_playing.setText("Nenhum projeto encontrado")

    def _project_index_from_browser_url(self) -> int:
        url = self.browser_panel.view.url().toString()
        match = re.search(r"/editor/([0-9a-f-]{36})", url, re.I)
        return self.project_combo.findData(match.group(1)) if match else -1

    def _on_project_changed(self, index: int) -> None:
        if index < 0:
            return
        project_id = str(self.project_combo.itemData(index) or "")
        if not project_id:
            return
        self.preferred_project_id = project_id
        self.player.stop()
        self.current_index = -1
        self.tracks.clear()
        self.track_list.clear()
        self._set_controls_enabled(False)
        self.now_playing.setText("Carregando músicas…")
        script = f"""
        (async () => {{
          let cursor = null, tracks = [], guard = 0;
          do {{
            const query = new URLSearchParams({{pageSize: '100'}});
            if (cursor) query.set('cursor', cursor);
            const response = await fetch(
              '/api/v1/projects/{project_id}/tracks?' + query
            );
            if (!response.ok) throw new Error('Músicas: HTTP ' + response.status);
            const payload = await response.json();
            const entities = (payload.entities || {{}}).tracks || {{}};
            for (const id of ((payload.data || {{}}).trackIds || [])) {{
              const track = entities[id];
              if (track && track.status === 'SUCCESS' && track.songPath) {{
                tracks.push({{
                  id: track.id, title: track.title || 'Sem título',
                  source: track.songPath, favorite: !!track.favorite,
                  duration: Number(track.duration || 0)
                }});
              }}
            }}
            cursor = (payload.data || {{}}).nextCursor || null;
          }} while (cursor && ++guard < 50);
          return tracks;
        }})()
        """
        self._run_async(script, self._apply_tracks)

    def _apply_tracks(self, result: Any) -> None:
        if not isinstance(result, list):
            self.now_playing.setText(f"Não foi possível listar músicas: {result}")
            return
        project_id = str(self.project_combo.currentData() or "")
        target_url = f"https://treblo.com/editor/{project_id}"
        if project_id and target_url not in self.browser_panel.view.url().toString():
            self.browser_panel.view.setUrl(QUrl(target_url))
        self.tracks = [dict(track) for track in result]
        self.track_list.clear()
        for track in self.tracks:
            item = QListWidgetItem(self._display_title(track))
            item.setData(Qt.ItemDataRole.UserRole, track["id"])
            self.track_list.addItem(item)
        if self.tracks:
            self.track_list.setCurrentRow(0)
            self.now_playing.setText(f"{len(self.tracks)} músicas no projeto")
            self._set_controls_enabled(True)
        else:
            self.now_playing.setText("Este projeto ainda não tem músicas")

    @staticmethod
    def _display_title(track: dict[str, Any]) -> str:
        return ("♥ " if track.get("favorite") else "") + str(track.get("title") or "")

    def _on_track_selected(self, row: int) -> None:
        if 0 <= row < len(self.tracks):
            track = self.tracks[row]
            self.favorite_button.setText("♥" if track.get("favorite") else "♡")
            if row != self.current_index:
                self.now_playing.setText(str(track.get("title") or ""))

    def play_selected(self) -> None:
        row = self.track_list.currentRow()
        if row < 0 and self.tracks:
            row = 0
        self._play_index(row)

    def _play_index(self, index: int) -> None:
        if not (0 <= index < len(self.tracks)):
            return
        self.current_index = index
        self.track_list.setCurrentRow(index)
        track = self.tracks[index]
        self.player.setSource(QUrl(str(track["source"])))
        self.player.play()
        self.now_playing.setText(f"♪ {track['title']}")
        self.favorite_button.setText("♥" if track.get("favorite") else "♡")

    def toggle_play(self) -> None:
        if self.player.playbackState() == QMediaPlayer.PlaybackState.PlayingState:
            self.player.pause()
        elif self.current_index >= 0:
            self.player.play()
        else:
            self.play_selected()

    def play_previous(self) -> None:
        if not self.tracks:
            return
        index = self.current_index - 1 if self.current_index >= 0 else 0
        self._play_index(index % len(self.tracks))

    def play_next(self) -> None:
        if not self.tracks:
            return
        mode = self.play_mode.currentData()
        if mode == "repeat" and self.current_index >= 0:
            index = self.current_index
        elif mode == "shuffle" and len(self.tracks) > 1:
            choices = [i for i in range(len(self.tracks)) if i != self.current_index]
            index = random.choice(choices)
        else:
            index = (self.current_index + 1) % len(self.tracks)
        self._play_index(index)

    def _on_media_status(self, status: QMediaPlayer.MediaStatus) -> None:
        if status == QMediaPlayer.MediaStatus.EndOfMedia:
            self.play_next()

    def _on_playback_state(self, state: QMediaPlayer.PlaybackState) -> None:
        self.play_button.setText(
            "⏸" if state == QMediaPlayer.PlaybackState.PlayingState else "▶"
        )

    def _on_duration(self, duration: int) -> None:
        self.progress_slider.setRange(0, max(0, duration))
        self.total_label.setText(self._format_time(duration))

    def _on_position(self, position: int) -> None:
        if not self.progress_slider.isSliderDown():
            self.progress_slider.setValue(position)
        self.elapsed_label.setText(self._format_time(position))
        if position >= 10_000 and 0 <= self.current_index < len(self.tracks):
            track = self.tracks[self.current_index]
            track_id = str(track["id"])
            if track_id not in self._heard_marked and not str(
                track.get("title") or ""
            ).rstrip().endswith("(heard)"):
                self._heard_marked.add(track_id)
                self._rename_track(track, self._with_heard(str(track["title"])))

    @staticmethod
    def _format_time(milliseconds: int) -> str:
        seconds = max(0, int(milliseconds / 1000))
        return f"{seconds // 60}:{seconds % 60:02d}"

    @staticmethod
    def _with_heard(title: str) -> str:
        clean = re.sub(r"\s*\(heard\)\s*$", "", title, flags=re.I).strip()
        return f"{clean} (heard)"

    def favorite_selected(self) -> None:
        track = self._selected_track()
        if not track:
            return
        desired = not bool(track.get("favorite"))
        self._set_favorite(track, desired)

    def rate_selected(self, score: str) -> None:
        track = self._selected_track()
        if not track:
            return
        title = str(track.get("title") or "")
        heard = bool(re.search(r"\s*\(heard\)\s*$", title, re.I))
        base = re.sub(r"\s*\(heard\)\s*$", "", title, flags=re.I).strip()
        base = _SCORE_PREFIX.sub("", base).strip()
        new_title = f"+{score} {base}" + (" (heard)" if heard else "")
        self._rename_track(track, new_title)
        if not track.get("favorite"):
            self._set_favorite(track, True)

    def _selected_track(self) -> dict[str, Any] | None:
        row = self.track_list.currentRow()
        if row < 0:
            row = self.current_index
        return self.tracks[row] if 0 <= row < len(self.tracks) else None

    def _rename_track(self, track: dict[str, Any], new_title: str) -> None:
        track_id = str(track["id"])
        payload = json.dumps({"title": new_title}, ensure_ascii=False)
        script = f"""
        fetch('/api/v1/tracks/{track_id}/title', {{
          method: 'PATCH',
          headers: {{'content-type': 'application/json'}},
          body: {json.dumps(payload)}
        }}).then(async response => ({{
          ok: response.ok, status: response.status,
          body: await response.text()
        }}))
        """

        def applied(result: Any) -> None:
            if isinstance(result, dict) and result.get("ok"):
                track["title"] = new_title
                self._refresh_track_item(track)
                if self.current_index >= 0 and self.tracks[self.current_index] is track:
                    self.now_playing.setText(f"♪ {new_title}")
            else:
                self.now_playing.setText("Falha ao renomear no Treblo")

        self._run_async(script, applied)

    def _set_favorite(self, track: dict[str, Any], desired: bool) -> None:
        track_id = str(track["id"])
        method = "PUT" if desired else "DELETE"
        script = f"""
        fetch('/api/v1/tracks/{track_id}/favorite', {{
          method: '{method}'
        }}).then(async response => ({{
          ok: response.ok, status: response.status,
          body: await response.text()
        }}))
        """

        def applied(result: Any) -> None:
            if isinstance(result, dict) and result.get("ok"):
                track["favorite"] = desired
                self._refresh_track_item(track)
                if self._selected_track() is track:
                    self.favorite_button.setText("♥" if desired else "♡")
            else:
                self.now_playing.setText("Falha ao atualizar favorito no Treblo")

        self._run_async(script, applied)

    def _refresh_track_item(self, track: dict[str, Any]) -> None:
        try:
            index = self.tracks.index(track)
        except ValueError:
            return
        item = self.track_list.item(index)
        if item:
            item.setText(self._display_title(track))

    def _run_async(
        self, expression: str, callback: Callable[[Any], None], timeout_ticks: int = 60
    ) -> None:
        """Executa Promise no WebEngine e coleta o resultado sem bloquear a UI."""
        self._request_id += 1
        token = f"trebloPlayer{self._request_id}"
        token_js = json.dumps(token)
        launch = f"""
        window.__trebloPlayerResults = window.__trebloPlayerResults || {{}};
        window.__trebloPlayerResults[{token_js}] = {{pending: true}};
        Promise.resolve({expression}).then(value => {{
          window.__trebloPlayerResults[{token_js}] = {{ok: true, value}};
        }}).catch(error => {{
          window.__trebloPlayerResults[{token_js}] = {{
            ok: false, error: String(error && error.message || error)
          }};
        }});
        """
        self.browser_panel.page.runJavaScript(launch)

        def poll(remaining: int) -> None:
            read = f"""
            (() => {{
              const store = window.__trebloPlayerResults || {{}};
              const result = store[{token_js}];
              if (!result || result.pending) return null;
              const serialized = JSON.stringify(result);
              delete store[{token_js}];
              return serialized;
            }})()
            """

            def received(result: Any) -> None:
                parsed: Any = None
                if isinstance(result, str) and result:
                    try:
                        parsed = json.loads(result)
                    except (TypeError, ValueError):
                        parsed = None
                if isinstance(parsed, dict) and not parsed.get("pending"):
                    if parsed.get("ok"):
                        callback(parsed.get("value"))
                    else:
                        callback(
                            "Erro: " + str(parsed.get("error") or "desconhecido")
                        )
                    return
                if remaining <= 0:
                    callback("Tempo esgotado ao consultar o Treblo")
                    return
                QTimer.singleShot(250, lambda: poll(remaining - 1))

            self.browser_panel.page.runJavaScript(read, received)

        QTimer.singleShot(250, lambda: poll(timeout_ticks))

    def _set_controls_enabled(self, enabled: bool) -> None:
        for widget in (
            self.track_list,
            self.prev_button,
            self.play_button,
            self.next_button,
            self.favorite_button,
            self.play_mode,
            self.progress_slider,
        ):
            widget.setEnabled(enabled)

    def _on_player_error(
        self, _error: QMediaPlayer.Error, error_string: str
    ) -> None:
        if error_string:
            self.now_playing.setText(f"Erro ao tocar: {error_string}")
