from __future__ import annotations

import json
import random
import re
from typing import Any, Callable

from PySide6.QtCore import QTimer, Qt, QUrl, Signal
from PySide6.QtGui import QBrush, QColor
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

from treblo_app.ui.theme import is_discrete, is_monochrome


SCORES = ("0", "1", "3", "5", "7", "9", "9.3", "9.5", "9.7", "10")
_SCORE_PREFIX = re.compile(
    r"^\++\s*(?:0|1|3|5|7|9(?:[.,][357])?|10)\s+",
    re.I,
)
_STRAY_PLUS_PREFIX = re.compile(r"^\++\s*")


class ProjectPlayer(QFrame):
    """Player compacto sincronizado com projetos e faixas do Treblo."""

    show_browser_requested = Signal()

    def __init__(self, browser_panel: Any, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("PlayerInline")
        self.setSizePolicy(
            QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Expanding
        )
        self.browser_panel = browser_panel
        self.tracks: list[dict[str, Any]] = []
        self.current_index = -1
        self._heard_marked: set[str] = set()
        self._request_id = 0
        self._tracks_request_seq = 0
        self._tracks_request_project_id = ""
        self._initial_refresh_done = False
        self._expanded_mode = False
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
        self.player_title = QLabel("Player do projeto")
        self.player_title.setObjectName("StatusStrong")
        title_row.addWidget(self.player_title)
        title_row.addStretch()
        self.show_browser_button = QPushButton("Mostrar navegador")
        self.show_browser_button.setToolTip("Voltar a exibir o navegador embutido")
        self.show_browser_button.clicked.connect(self.show_browser_requested.emit)
        self.show_browser_button.hide()
        title_row.addWidget(self.show_browser_button)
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
        self.now_playing.setObjectName("MutedText")
        root.addWidget(self.now_playing)

        transport = QHBoxLayout()
        transport.setSpacing(4)
        self.prev_button = QPushButton("⏮")
        self.play_button = QPushButton("▶")
        self.next_button = QPushButton("⏭")
        self.favorite_button = QPushButton("♡")
        self._transport_buttons = (
            self.prev_button,
            self.play_button,
            self.next_button,
            self.favorite_button,
        )
        for button in self._transport_buttons:
            button.setFixedSize(34, 30)
        self.prev_button.setToolTip("Música anterior")
        self.play_button.setToolTip("Tocar / pausar")
        self.next_button.setToolTip("Próxima música")
        self.favorite_button.setToolTip("Like / favoritar no Treblo (coração)")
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
        self.elapsed_label.setObjectName("MutedText")
        self.total_label.setObjectName("MutedText")
        progress.addWidget(self.elapsed_label)
        progress.addWidget(self.progress_slider, 1)
        progress.addWidget(self.total_label)
        root.addLayout(progress)

        self.score_title = QLabel("Nota — renomeia e favorita")
        self.score_title.setObjectName("MutedText")
        root.addWidget(self.score_title)
        scores = QGridLayout()
        scores.setHorizontalSpacing(4)
        scores.setVerticalSpacing(4)
        self._score_buttons: list[QPushButton] = []
        for index, score in enumerate(SCORES):
            button = QPushButton(score)
            button.setObjectName("ScoreButton")
            button.setFixedSize(34, 28)
            button.setToolTip(f"Dar nota {score}, renomear e favoritar")
            button.clicked.connect(
                lambda _checked=False, value=score: self.rate_selected(value)
            )
            scores.addWidget(button, index // 5, index % 5)
            self._score_buttons.append(button)
        root.addLayout(scores)
        self._theme_name = "normal"

        self._set_controls_enabled(False)
        self.browser_panel.view.loadFinished.connect(self._on_browser_loaded)

    def apply_appearance(self, theme_name: str) -> None:
        self._theme_name = theme_name
        discrete = is_discrete(theme_name)
        expanded = self._expanded_mode
        self.layout().setContentsMargins(
            *(10, 10, 10, 10) if expanded else ((6, 6, 6, 6) if discrete else (10, 9, 10, 9))
        )
        self.layout().setSpacing(6 if expanded else (3 if discrete else 5))
        control = 32 if expanded else (24 if discrete else 34)
        transport_h = 28 if expanded else (22 if discrete else 30)
        self.refresh_button.setFixedSize(
            28 if expanded else (22 if discrete else 28),
            28 if expanded else (22 if discrete else 28),
        )
        self.refresh_button.setText("R" if discrete and not expanded else "↻")
        for button in self._transport_buttons:
            button.setFixedSize(control, transport_h)
        self.prev_button.setText("<" if discrete else "⏮")
        self.next_button.setText(">" if discrete else "⏭")
        favorite = self.favorite_button.text() in {"♥", "❤"}
        self.favorite_button.setText(self._fav_glyph(favorite))
        playing = self.play_button.text() in {"⏸", "||"}
        self.play_button.setText(self._play_glyph(playing))
        score_w, score_h = (
            (34, 28) if expanded else ((26, 20) if discrete else (34, 28))
        )
        for button in self._score_buttons:
            button.setFixedSize(score_w, score_h)
            try:
                score_value = float(button.text().replace(",", "."))
            except ValueError:
                score_value = 0.0
            if score_value <= 0:
                button.setToolTip(
                    "Nota 0: remove o prefixo +nota e desfavorita"
                )
            elif score_value > 5:
                button.setToolTip(
                    f"Nota {button.text()}: prefixa +{button.text()}, favorita e atualiza o site"
                )
            else:
                button.setToolTip(
                    f"Nota {button.text()}: prefixa +{button.text()} (favorito só acima de 5)"
                )
        self.score_title.setText(
            "Nota (0 limpa · >5 like)"
            if discrete and not expanded
            else "Nota — 0 remove +nota · acima de 5 favorita"
        )
        self.player_title.setText(
            "Player do projeto" if expanded or not discrete else "Player"
        )
        self.show_browser_button.setText(
            "Navegador" if discrete and not expanded else "Mostrar navegador"
        )
        self._apply_expanded_metrics()

    def set_expanded_mode(self, expanded: bool) -> None:
        """Modo tela cheia do player (navegador oculto)."""
        expanded = bool(expanded)
        if self._expanded_mode == expanded:
            self._apply_expanded_metrics()
            return
        self._expanded_mode = expanded
        self.setObjectName("PlayerCard" if expanded else "PlayerInline")
        self.style().unpolish(self)
        self.style().polish(self)
        self.show_browser_button.setVisible(expanded)
        self.apply_appearance(self._theme_name)

    def _apply_expanded_metrics(self) -> None:
        if self._expanded_mode:
            self.track_list.setMinimumHeight(220)
            self.setMinimumWidth(0)
        else:
            self.track_list.setMinimumHeight(72)

    def _on_browser_loaded(self, ok: bool) -> None:
        if not ok:
            return
        host = self.browser_panel.view.url().host().lower()
        if "treblo.com" not in host:
            return
        if not self._initial_refresh_done:
            self._initial_refresh_done = True
            QTimer.singleShot(2500, self.refresh_projects)
        # Reaplica o marcador após navegação / refresh da página.
        QTimer.singleShot(400, self._refresh_playing_markers)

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
        self._tracks_request_seq += 1
        request_seq = self._tracks_request_seq
        self._tracks_request_project_id = project_id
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
        self._run_async(
            script,
            lambda result, seq=request_seq, pid=project_id: self._apply_tracks(
                result, request_seq=seq, project_id=pid
            ),
        )

    def _apply_tracks(
        self,
        result: Any,
        *,
        request_seq: int | None = None,
        project_id: str | None = None,
    ) -> None:
        # Descarta respostas atrasadas quando o usuário já trocou de projeto.
        if request_seq is not None and request_seq != self._tracks_request_seq:
            return
        expected_project = project_id or self._tracks_request_project_id
        current_project = str(self.project_combo.currentData() or "")
        if expected_project and current_project and expected_project != current_project:
            return
        if not isinstance(result, list):
            self.now_playing.setText(f"Não foi possível listar músicas: {result}")
            return
        active_project = current_project or expected_project
        target_url = f"https://treblo.com/editor/{active_project}"
        if active_project and target_url not in self.browser_panel.view.url().toString():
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

    def _fav_glyph(self, favorite: bool) -> str:
        # Sempre coração — o "+" conflita com o prefixo de nota (+5, +9.3…).
        return "♥" if favorite else "♡"

    def _play_glyph(self, playing: bool) -> str:
        if is_discrete(self._theme_name):
            return "||" if playing else ">"
        return "⏸" if playing else "▶"

    def _display_title(self, track: dict[str, Any]) -> str:
        title = str(track.get("title") or "")
        if track.get("favorite"):
            return f"♥ {title}"
        return title

    @staticmethod
    def _strip_score_prefix(title: str) -> str:
        """Remove prefixos +nota (e + soltos) sem deixar ++ no nome."""
        base = title.strip()
        for _ in range(6):
            cleaned = _SCORE_PREFIX.sub("", base).strip()
            cleaned = _STRAY_PLUS_PREFIX.sub("", cleaned).strip()
            if cleaned == base:
                break
            base = cleaned
        return base

    @classmethod
    def _title_with_score(cls, title: str, score: str) -> str:
        heard = bool(re.search(r"\s*\(heard\)\s*$", title, re.I))
        base = re.sub(r"\s*\(heard\)\s*$", "", title, flags=re.I).strip()
        base = cls._strip_score_prefix(base)
        # Nota 0: só limpa o prefixo, sem adicionar +0.
        if cls._score_value(score) <= 0:
            return base + (" (heard)" if heard else "")
        return f"+{score} {base}" + (" (heard)" if heard else "")

    @staticmethod
    def _score_value(score: str) -> float:
        try:
            return float(str(score).replace(",", "."))
        except ValueError:
            return 0.0

    def _playing_marker(self, playing: bool) -> str:
        if is_discrete(self._theme_name):
            return "> " if playing else "|| "
        return "▶ " if playing else "⏸ "

    def _refresh_playing_markers(self) -> None:
        """Marca visualmente a faixa atual na lista e no site embutido."""
        state = self.player.playbackState()
        playing = state == QMediaPlayer.PlaybackState.PlayingState
        paused = state == QMediaPlayer.PlaybackState.PausedState
        active = playing or paused
        discrete = is_discrete(self._theme_name)
        mono = is_monochrome(self._theme_name)
        if mono:
            bg, fg = QColor("#2e2e2e"), QColor("#ffffff")
        elif discrete:
            bg, fg = QColor("#1e3a2f"), QColor("#c8f5d8")
        else:
            bg, fg = QColor("#1e3a2f"), QColor("#7dffa8")

        for index in range(self.track_list.count()):
            item = self.track_list.item(index)
            if item is None or index >= len(self.tracks):
                continue
            base = self._display_title(self.tracks[index])
            if index == self.current_index and active:
                item.setText(self._playing_marker(playing) + base)
                item.setBackground(QBrush(bg))
                item.setForeground(QBrush(fg))
            else:
                item.setText(base)
                item.setData(Qt.ItemDataRole.BackgroundRole, None)
                item.setData(Qt.ItemDataRole.ForegroundRole, None)

        if 0 <= self.current_index < len(self.tracks) and active:
            title = str(self.tracks[self.current_index].get("title") or "")
            status = "Tocando" if playing else "Pausado"
            prefix = "" if discrete else "♪ "
            self.now_playing.setText(f"{prefix}{status} · {title}")

        self._sync_site_playing_marker(playing=playing, paused=paused)

    def _sync_site_playing_marker(self, *, playing: bool, paused: bool) -> None:
        active = playing or paused
        track = (
            self.tracks[self.current_index]
            if active and 0 <= self.current_index < len(self.tracks)
            else None
        )
        title = str(track.get("title") or "") if track else ""
        track_id = str(track.get("id") or "") if track else ""
        marker = self._playing_marker(playing).strip() if active else ""
        script = f"""
        (() => {{
          const STYLE_ID = 'treblo-now-playing-style';
          let style = document.getElementById(STYLE_ID);
          if (!style) {{
            style = document.createElement('style');
            style.id = STYLE_ID;
            (document.head || document.documentElement).appendChild(style);
          }}
          style.textContent = `
            [data-treblo-now-playing="1"] {{
              background: rgba(255,255,255,0.07) !important;
              outline: 1px solid rgba(200,200,200,0.35) !important;
              border-radius: 6px !important;
            }}
            [data-treblo-now-playing="1"] [data-treblo-now-playing-badge] {{
              display: inline-flex !important;
              align-items: center !important;
              margin-right: 6px !important;
              font-size: 11px !important;
              font-weight: 500 !important;
              opacity: 0.9 !important;
              color: #d0d0d0 !important;
            }}
          `;
          document.querySelectorAll('[data-treblo-now-playing]').forEach(el => {{
            el.removeAttribute('data-treblo-now-playing');
            el.querySelectorAll('[data-treblo-now-playing-badge]').forEach(b => b.remove());
          }});
          const title = {json.dumps(title)};
          const trackId = {json.dumps(track_id)};
          const marker = {json.dumps(marker)};
          if (!title && !trackId) return;

          const normalize = value => String(value || '')
            .replace(/\\s+/g, ' ')
            .trim()
            .toLowerCase();
          const wanted = normalize(title);
          const nodes = Array.from(
            document.querySelectorAll('button, a, li, div, span, p, h1, h2, h3, h4')
          );
          let best = null;
          let bestScore = 0;
          for (const el of nodes) {{
            if (!(el instanceof HTMLElement)) continue;
            if (trackId && (
              el.getAttribute('data-track-id') === trackId
              || el.id === trackId
              || (el.getAttribute('href') || '').includes(trackId)
            )) {{
              best = el;
              bestScore = 1000;
              break;
            }}
            const text = normalize(el.textContent);
            if (!wanted || !text) continue;
            if (text === wanted || text.startsWith(wanted + ' ') || text.includes(wanted)) {{
              const score = wanted.length / Math.max(text.length, 1);
              if (score > bestScore && text.length < wanted.length + 80) {{
                best = el;
                bestScore = score;
              }}
            }}
          }}
          if (!best) return;
          const row = best.closest(
            '[class*="track"], [class*="Track"], [role="listitem"], li, article, section'
          ) || best.parentElement || best;
          row.setAttribute('data-treblo-now-playing', '1');
          if (marker) {{
            const badge = document.createElement('span');
            badge.setAttribute('data-treblo-now-playing-badge', '1');
            badge.textContent = marker;
            row.prepend(badge);
          }}
          try {{
            row.scrollIntoView({{ block: 'nearest', behavior: 'smooth' }});
          }} catch (_) {{}}
        }})()
        """
        self.browser_panel.page.runJavaScript(script)

    def _on_track_selected(self, row: int) -> None:
        if 0 <= row < len(self.tracks):
            track = self.tracks[row]
            self.favorite_button.setText(self._fav_glyph(bool(track.get("favorite"))))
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
        self.favorite_button.setText(self._fav_glyph(bool(track.get("favorite"))))
        self._refresh_playing_markers()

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
        playing = state == QMediaPlayer.PlaybackState.PlayingState
        self.play_button.setText(self._play_glyph(playing))
        self._refresh_playing_markers()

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
        old_title = str(track.get("title") or "")
        new_title = self._title_with_score(old_title, score)
        self._rename_track(track, new_title, old_title=old_title)
        score_value = self._score_value(score)
        # 0: limpa +nota e desfavorita. Acima de 5: favorita automaticamente.
        if score_value <= 0:
            if track.get("favorite"):
                self._set_favorite(track, False)
        elif score_value > 5 and not track.get("favorite"):
            self._set_favorite(track, True)

    def _selected_track(self) -> dict[str, Any] | None:
        row = self.track_list.currentRow()
        if row < 0:
            row = self.current_index
        return self.tracks[row] if 0 <= row < len(self.tracks) else None

    def _rename_track(
        self,
        track: dict[str, Any],
        new_title: str,
        *,
        old_title: str | None = None,
    ) -> None:
        track_id = str(track["id"])
        previous = old_title if old_title is not None else str(track.get("title") or "")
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
                self._refresh_playing_markers()
                self._sync_site_track_meta(track, old_title=previous)
            else:
                self.now_playing.setText("Falha ao renomear no Treblo")

        self._run_async(script, applied)

    def _set_favorite(self, track: dict[str, Any], desired: bool) -> None:
        track_id = str(track["id"])
        method = "PUT" if desired else "DELETE"
        old_title = str(track.get("title") or "")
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
                    self.favorite_button.setText(self._fav_glyph(desired))
                self._sync_site_track_meta(track, old_title=old_title)
            else:
                self.now_playing.setText("Falha ao atualizar favorito no Treblo")

        self._run_async(script, applied)

    def _sync_site_track_meta(
        self,
        track: dict[str, Any],
        *,
        old_title: str | None = None,
    ) -> None:
        """Reflete título e like no browser embutido após a API responder."""
        new_title = str(track.get("title") or "")
        previous = old_title or new_title
        track_id = str(track.get("id") or "")
        favorite = bool(track.get("favorite"))
        script = f"""
        (() => {{
          const trackId = {json.dumps(track_id)};
          const oldTitle = {json.dumps(previous)};
          const newTitle = {json.dumps(new_title)};
          const favorite = {json.dumps(favorite)};
          const normalize = value => String(value || '')
            .replace(/\\s+/g, ' ')
            .trim();
          const oldNorm = normalize(oldTitle).toLowerCase();
          const newNorm = normalize(newTitle).toLowerCase();

          const candidates = Array.from(
            document.querySelectorAll('button, a, li, div, span, p, h1, h2, h3, h4')
          );
          const rows = new Set();
          for (const el of candidates) {{
            if (!(el instanceof HTMLElement)) continue;
            const text = normalize(el.textContent);
            const textLow = text.toLowerCase();
            const byId = trackId && (
              el.getAttribute('data-track-id') === trackId
              || el.id === trackId
              || (el.getAttribute('href') || '').includes(trackId)
            );
            const byTitle = oldNorm && (
              textLow === oldNorm
              || textLow.startsWith(oldNorm + ' ')
              || textLow.includes(oldNorm)
            );
            if (!byId && !byTitle) continue;
            if (byTitle && text.length > oldNorm.length + 100) continue;
            const row = el.closest(
              '[class*="track"], [class*="Track"], [role="listitem"], li, article'
            ) || el;
            rows.add(row);

            // Atualiza nós de texto que ainda mostram o título antigo.
            const walker = document.createTreeWalker(el, NodeFilter.SHOW_TEXT);
            const nodes = [];
            while (walker.nextNode()) nodes.push(walker.currentNode);
            for (const node of nodes) {{
              const value = normalize(node.nodeValue);
              if (!value) continue;
              if (value === normalize(oldTitle) || value.toLowerCase() === oldNorm) {{
                node.nodeValue = newTitle;
              }} else if (oldTitle && value.includes(oldTitle)) {{
                node.nodeValue = String(node.nodeValue).replace(oldTitle, newTitle);
              }}
            }}
            if (el.childElementCount === 0) {{
              const direct = normalize(el.textContent);
              if (direct === normalize(oldTitle) || direct.toLowerCase() === oldNorm) {{
                el.textContent = newTitle;
              }}
            }}
          }}

          for (const row of rows) {{
            if (!(row instanceof HTMLElement)) continue;
            row.setAttribute('data-treblo-favorite', favorite ? '1' : '0');
            const buttons = row.querySelectorAll('button, [role="button"], a');
            for (const button of buttons) {{
              if (!(button instanceof HTMLElement)) continue;
              const label = (
                button.getAttribute('aria-label')
                || button.getAttribute('title')
                || button.textContent
                || ''
              ).toLowerCase();
              const looksLikeHeart = /favou?rite|like|heart|amor|favorit/.test(label);
              if (!looksLikeHeart) continue;
              const svg = button.querySelector('svg');
              if (svg) {{
                svg.style.fill = favorite ? 'currentColor' : 'none';
                svg.setAttribute('fill', favorite ? 'currentColor' : 'none');
                svg.style.opacity = favorite ? '1' : '0.7';
              }}
              button.setAttribute('aria-pressed', favorite ? 'true' : 'false');
              button.dataset.trebloFavorite = favorite ? '1' : '0';
            }}
          }}

          // Tenta invalidar caches leves do app web para refletir a API.
          try {{
            window.dispatchEvent(new Event('focus'));
            if (window.next && window.next.router && typeof window.next.router.replace === 'function') {{
              const url = location.pathname + location.search + location.hash;
              window.next.router.replace(url);
            }}
          }} catch (_) {{}}
        }})()
        """
        self.browser_panel.page.runJavaScript(script)

    def _refresh_track_item(self, track: dict[str, Any]) -> None:
        try:
            index = self.tracks.index(track)
        except ValueError:
            return
        item = self.track_list.item(index)
        if item:
            item.setText(self._display_title(track))
            if index == self.current_index:
                self._refresh_playing_markers()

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
