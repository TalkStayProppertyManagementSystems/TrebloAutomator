from __future__ import annotations

import json
import random
import re
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

from PySide6.QtCore import QStandardPaths, QTimer, Qt, QUrl, Signal
from PySide6.QtGui import QBrush, QColor, QMouseEvent
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
from PySide6.QtWidgets import (
    QAbstractSlider,
    QComboBox,
    QDial,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMenu,
    QMessageBox,
    QPushButton,
    QSizePolicy,
    QSlider,
    QStyle,
    QStyleOptionSlider,
    QVBoxLayout,
    QWidget,
)

from treblo_app.app_log import get_logger
from treblo_app.ui.theme import is_discrete, is_monochrome

log = get_logger("treblo.ui.player")


SCORES = ("0", "1", "3", "5", "7", "9", "9.3", "9.5", "9.7", "10")
_SCORE_PREFIX = re.compile(
    r"^\++\s*(?:0|1|3|5|7|9(?:[.,][357])?|10)\s+",
    re.I,
)
_STRAY_PLUS_PREFIX = re.compile(r"^\++\s*")
_HEARD_SUFFIX = re.compile(r"\s*\(heard\)\s*$", re.I)
TRACK_SORT_NEWEST = "newest"
TRACK_SORT_OLDEST = "oldest"
TRACK_SORT_ALPHA = "alpha"
TRACK_SORT_DEFAULT = TRACK_SORT_NEWEST
# Mesma ordem do menu de download do Treblo (web).
DOWNLOAD_FORMATS = (
    ("ogg", "OGG"),
    ("wav", "WAV"),
    ("mp3", "MP3"),
    ("flac", "FLAC"),
    ("m4a", "M4A"),
)


def title_is_heard(title: str) -> bool:
    return bool(_HEARD_SUFFIX.search(str(title or "")))


def next_unheard_index(tracks: list[dict[str, Any]], current_index: int) -> int:
    """Próximo índice sem (heard); -1 se não houver."""
    if not tracks:
        return -1
    start = current_index + 1 if current_index >= 0 else 0
    for offset in range(len(tracks)):
        index = (start + offset) % len(tracks)
        if not title_is_heard(str(tracks[index].get("title") or "")):
            return index
    return -1


def should_auto_advance(
    *,
    position_ms: int,
    duration_ms: int,
    advance_pct: int,
    already_fired: bool,
) -> bool:
    if already_fired or duration_ms <= 0:
        return False
    pct = max(5, min(100, int(advance_pct)))
    threshold = int(duration_ms * (pct / 100.0))
    return int(position_ms) >= threshold


class SeekSlider(QSlider):
    """Slider que busca posição absoluta no clique (não só no arraste)."""

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if (
            event.button() == Qt.MouseButton.LeftButton
            and self.maximum() > self.minimum()
        ):
            opt = QStyleOptionSlider()
            self.initStyleOption(opt)
            hit = self.style().hitTestComplexControl(
                QStyle.ComplexControl.CC_Slider, opt, event.position().toPoint(), self
            )
            if hit != QStyle.SubControl.SC_SliderHandle:
                groove = self.style().subControlRect(
                    QStyle.ComplexControl.CC_Slider,
                    opt,
                    QStyle.SubControl.SC_SliderGroove,
                    self,
                )
                handle = self.style().subControlRect(
                    QStyle.ComplexControl.CC_Slider,
                    opt,
                    QStyle.SubControl.SC_SliderHandle,
                    self,
                )
                if self.orientation() == Qt.Orientation.Horizontal:
                    half = handle.width() // 2
                    span = max(1, groove.width() - handle.width())
                    pos = int(event.position().x() - groove.x() - half)
                    value = QStyle.sliderValueFromPosition(
                        self.minimum(),
                        self.maximum(),
                        pos,
                        span,
                        opt.upsideDown,
                    )
                else:
                    half = handle.height() // 2
                    span = max(1, groove.height() - handle.height())
                    pos = int(event.position().y() - groove.y() - half)
                    value = QStyle.sliderValueFromPosition(
                        self.minimum(),
                        self.maximum(),
                        pos,
                        span,
                        opt.upsideDown,
                    )
                self.setSliderPosition(value)
                self.sliderMoved.emit(value)
        super().mousePressEvent(event)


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
        self._resume_track_id = ""
        self._resume_position_ms = 0
        self._resume_play = False
        self._pending_seek_ms = -1
        self._resume_applied = False
        self._advance_fired_track_id = ""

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

        self.track_sort = QComboBox()
        self.track_sort.addItem("Mais recente primeiro", TRACK_SORT_NEWEST)
        self.track_sort.addItem("Mais antigo primeiro", TRACK_SORT_OLDEST)
        self.track_sort.addItem("Ordem alfabética", TRACK_SORT_ALPHA)
        self.track_sort.setToolTip("Ordem da lista de músicas")
        self.track_sort.currentIndexChanged.connect(self._on_track_sort_changed)
        root.addWidget(self.track_sort)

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
        self.unheard_button = QPushButton("⏭○")
        self.favorite_button = QPushButton("♡")
        self.trash_button = QPushButton("🗑")
        self._transport_buttons = (
            self.prev_button,
            self.play_button,
            self.next_button,
            self.unheard_button,
            self.favorite_button,
            self.trash_button,
        )
        for button in self._transport_buttons:
            button.setFixedSize(34, 30)
        self.prev_button.setToolTip("Música anterior")
        self.play_button.setToolTip("Tocar / pausar")
        self.next_button.setToolTip("Próxima música")
        self.unheard_button.setToolTip(
            "Próxima sem (heard) — pula para a próxima ainda não ouvida"
        )
        self.favorite_button.setToolTip("Favoritar / desfavoritar (coração)")
        self.trash_button.setToolTip("Enviar para a lixeira no Treblo")
        self.prev_button.clicked.connect(self.play_previous)
        self.play_button.clicked.connect(self.toggle_play)
        self.next_button.clicked.connect(self.play_next)
        self.unheard_button.clicked.connect(self.play_next_unheard)
        self.favorite_button.clicked.connect(self.favorite_selected)
        self.trash_button.clicked.connect(self.trash_selected)
        transport.addWidget(self.prev_button)
        transport.addWidget(self.play_button)
        transport.addWidget(self.next_button)
        transport.addWidget(self.unheard_button)
        transport.addWidget(self.favorite_button)
        transport.addWidget(self.trash_button)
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
        self.progress_slider = SeekSlider(Qt.Orientation.Horizontal)
        self.progress_slider.setRange(0, 0)
        self.progress_slider.sliderMoved.connect(self._seek_to)
        self.progress_slider.sliderReleased.connect(self._commit_seek)
        self.progress_slider.actionTriggered.connect(self._on_seek_action)
        self.elapsed_label.setObjectName("MutedText")
        self.total_label.setObjectName("MutedText")
        progress.addWidget(self.elapsed_label)
        progress.addWidget(self.progress_slider, 1)
        progress.addWidget(self.total_label)
        root.addLayout(progress)

        knobs = QHBoxLayout()
        knobs.setSpacing(12)

        volume_col = QVBoxLayout()
        volume_col.setSpacing(2)
        volume_col.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        self.volume_label = QLabel("Volume")
        self.volume_label.setObjectName("MutedText")
        self.volume_label.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        self.volume_knob = QDial()
        self.volume_knob.setObjectName("PlayerKnob")
        self.volume_knob.setRange(0, 100)
        self.volume_knob.setValue(85)
        self.volume_knob.setNotchesVisible(True)
        self.volume_knob.setWrapping(False)
        self.volume_knob.setFixedSize(72, 72)
        self.volume_knob.setToolTip("Volume só deste app — gire o knob")
        self.volume_value = QLabel("85%")
        self.volume_value.setObjectName("MutedText")
        self.volume_value.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        self.volume_knob.valueChanged.connect(self._on_volume_changed)
        volume_col.addWidget(self.volume_label)
        volume_col.addWidget(self.volume_knob, 0, Qt.AlignmentFlag.AlignHCenter)
        volume_col.addWidget(self.volume_value)
        knobs.addLayout(volume_col, 1)

        advance_col = QVBoxLayout()
        advance_col.setSpacing(2)
        advance_col.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        self.advance_label = QLabel("Pular em")
        self.advance_label.setObjectName("MutedText")
        self.advance_label.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        self.advance_knob = QDial()
        self.advance_knob.setObjectName("PlayerKnob")
        self.advance_knob.setRange(5, 100)
        self.advance_knob.setValue(50)
        self.advance_knob.setNotchesVisible(True)
        self.advance_knob.setWrapping(False)
        self.advance_knob.setFixedSize(72, 72)
        self.advance_knob.setToolTip(
            "Percentual da faixa após o qual avança automaticamente"
        )
        self.advance_value = QLabel("50%")
        self.advance_value.setObjectName("MutedText")
        self.advance_value.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        self.advance_knob.valueChanged.connect(self._on_advance_changed)
        advance_col.addWidget(self.advance_label)
        advance_col.addWidget(self.advance_knob, 0, Qt.AlignmentFlag.AlignHCenter)
        advance_col.addWidget(self.advance_value)
        knobs.addLayout(advance_col, 1)
        root.addLayout(knobs)

        self.score_title = QLabel("Nota — qualquer nota favorita · 0 = lixeira")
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
            if score == "0":
                button.setToolTip("Nota 0: pergunta e envia para a lixeira")
            else:
                button.setToolTip(
                    f"Dar nota {score}, renomear com +{score} e favoritar"
                )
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
        self.unheard_button.setText("N?" if discrete else "⏭○")
        self.unheard_button.setToolTip(
            "Próxima sem (heard) — pula para a próxima ainda não ouvida"
        )
        favorite = self.favorite_button.text() in {"♥", "❤"}
        self.favorite_button.setText(self._fav_glyph(favorite))
        self.trash_button.setText("X" if discrete else "🗑")
        self.trash_button.setToolTip("Enviar música selecionada para a lixeira")
        self.favorite_button.setToolTip("Favoritar / desfavoritar (coração)")
        playing = self.play_button.text() in {"⏸", "||"}
        self.play_button.setText(self._play_glyph(playing))
        self.volume_label.setText("Vol" if discrete and not expanded else "Volume")
        self.advance_label.setText("Pular %" if discrete and not expanded else "Pular em")
        knob = 56 if discrete and not expanded else (88 if expanded else 72)
        self.volume_knob.setFixedSize(knob, knob)
        self.advance_knob.setFixedSize(knob, knob)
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
                    "Nota 0: confirma e envia a música para a lixeira"
                )
            else:
                button.setToolTip(
                    f"Nota {button.text()}: prefixa +{button.text()} e favorita"
                )
        self.score_title.setText(
            "Nota (fav) · 0=lixeira"
            if discrete and not expanded
            else "Nota — qualquer nota favorita · 0 = lixeira"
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
        playing = self.player.playbackState() in (
            QMediaPlayer.PlaybackState.PlayingState,
            QMediaPlayer.PlaybackState.PausedState,
        )
        if not playing:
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
        current_id = str(self.project_combo.currentData() or "")
        was_playing = (
            self.player.playbackState()
            in (
                QMediaPlayer.PlaybackState.PlayingState,
                QMediaPlayer.PlaybackState.PausedState,
            )
        )
        preserve_track_id = self._current_track_id() if was_playing else ""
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
        if not self.project_combo.count():
            self.now_playing.setText("Nenhum projeto encontrado")
            return
        new_id = str(self.project_combo.currentData() or "")
        # Refresh automático (ex.: export de sessão no Start) não pode
        # interromper a música nem resetar para a 1ª faixa.
        if new_id and new_id == current_id:
            self._load_project_tracks(
                new_id,
                preserve_playback=True,
                prefer_track_id=preserve_track_id or self._current_track_id(),
            )
        else:
            self._on_project_changed(self.project_combo.currentIndex())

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
        self._load_project_tracks(project_id, preserve_playback=False)

    def _load_project_tracks(
        self,
        project_id: str,
        *,
        preserve_playback: bool = False,
        prefer_track_id: str = "",
    ) -> None:
        self._tracks_request_seq += 1
        request_seq = self._tracks_request_seq
        self._tracks_request_project_id = project_id
        keep_id = prefer_track_id or (
            self._current_track_id() if preserve_playback else ""
        )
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
                  duration: Number(track.duration || 0),
                  createdAt: track.createdAt || track.created_at
                    || track.updatedAt || track.updated_at || '',
                  apiIndex: tracks.length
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
            lambda result, seq=request_seq, pid=project_id, keep=keep_id, preserve=preserve_playback: self._apply_tracks(
                result,
                request_seq=seq,
                project_id=pid,
                preserve_playback=preserve,
                prefer_track_id=keep,
            ),
        )

    def _apply_tracks(
        self,
        result: Any,
        *,
        request_seq: int | None = None,
        project_id: str | None = None,
        preserve_playback: bool = False,
        prefer_track_id: str = "",
    ) -> None:
        # Descarta respostas atrasadas quando o usuário já trocou de projeto.
        if request_seq is not None and request_seq != self._tracks_request_seq:
            return
        expected_project = project_id or self._tracks_request_project_id
        current_project = str(self.project_combo.currentData() or "")
        if expected_project and current_project and expected_project != current_project:
            return
        if not isinstance(result, list):
            if not preserve_playback:
                self.now_playing.setText(
                    f"Não foi possível listar músicas: {result}"
                )
            return
        active_project = current_project or expected_project
        # Não navega o browser no refresh "suave": o Farm pode estar na
        # página de criação e a música local precisa continuar.
        if not preserve_playback:
            target_url = f"https://treblo.com/editor/{active_project}"
            if (
                active_project
                and target_url not in self.browser_panel.view.url().toString()
            ):
                self.browser_panel.view.setUrl(QUrl(target_url))

        keep_id = prefer_track_id or (
            self._current_track_id() if preserve_playback else ""
        )
        was_playing = (
            self.player.playbackState() == QMediaPlayer.PlaybackState.PlayingState
        )
        was_paused = (
            self.player.playbackState() == QMediaPlayer.PlaybackState.PausedState
        )
        self.tracks = [dict(track) for track in result]
        for index, track in enumerate(self.tracks):
            if "apiIndex" not in track:
                track["apiIndex"] = index
        self._sort_tracks_inplace()

        prefer_row = None if (preserve_playback or keep_id) else 0
        self._populate_track_list(
            prefer_row=prefer_row,
            prefer_track_id=keep_id,
        )
        if keep_id:
            kept = next(
                (
                    index
                    for index, track in enumerate(self.tracks)
                    if str(track.get("id") or "") == keep_id
                ),
                -1,
            )
            if kept >= 0:
                self.current_index = kept
                self.track_list.setCurrentRow(kept)

        if self.tracks:
            self._set_controls_enabled(True)
            if preserve_playback and (was_playing or was_paused) and keep_id:
                # Mantém o QMediaPlayer intacto; só reaplica o destaque.
                self._refresh_playing_markers()
            elif not preserve_playback:
                self.now_playing.setText(f"{len(self.tracks)} músicas no projeto")
                self._consume_pending_resume()
            else:
                self.now_playing.setText(f"{len(self.tracks)} músicas no projeto")
                self._consume_pending_resume()
        else:
            if not preserve_playback:
                self.now_playing.setText("Este projeto ainda não tem músicas")

    def _on_track_sort_changed(self, _index: int = 0) -> None:
        if not self.tracks:
            return
        current_id = self._current_track_id()
        self._sort_tracks_inplace()
        self._populate_track_list(prefer_track_id=current_id)
        self._refresh_playing_markers()

    def _current_track_id(self) -> str:
        if 0 <= self.current_index < len(self.tracks):
            return str(self.tracks[self.current_index].get("id") or "")
        item = self.track_list.currentItem()
        if item is not None:
            return str(item.data(Qt.ItemDataRole.UserRole) or "")
        return ""

    def _sort_tracks_inplace(self) -> None:
        mode = str(self.track_sort.currentData() or TRACK_SORT_DEFAULT)
        if mode == TRACK_SORT_ALPHA:
            self.tracks.sort(
                key=lambda track: (
                    str(track.get("title") or "").casefold(),
                    int(track.get("apiIndex") or 0),
                )
            )
        elif mode == TRACK_SORT_OLDEST:
            self.tracks.sort(key=self._track_time_key)
        else:
            self.tracks.sort(key=self._track_time_key, reverse=True)

    @staticmethod
    def _track_time_key(track: dict[str, Any]) -> tuple[float, int]:
        api_index = int(track.get("apiIndex") or 0)
        timestamp = ProjectPlayer._parse_track_timestamp(track.get("createdAt"))
        if timestamp is None:
            # Sem data: a API costuma devolver as mais novas primeiro.
            return (-float(api_index), api_index)
        return (timestamp, api_index)

    @staticmethod
    def _parse_track_timestamp(raw: Any) -> float | None:
        if isinstance(raw, (int, float)):
            value = float(raw)
            # Epoch em ms → segundos
            if value > 1_000_000_000_000:
                value /= 1000.0
            return value
        text = str(raw or "").strip()
        if not text:
            return None
        try:
            value = float(text)
            if value > 1_000_000_000_000:
                value /= 1000.0
            return value
        except ValueError:
            pass
        try:
            return datetime.fromisoformat(text.replace("Z", "+00:00")).timestamp()
        except ValueError:
            return None

    def _populate_track_list(
        self,
        *,
        prefer_row: int | None = None,
        prefer_track_id: str = "",
    ) -> None:
        self.track_list.blockSignals(True)
        self.track_list.clear()
        for track in self.tracks:
            item = QListWidgetItem()
            item.setData(Qt.ItemDataRole.UserRole, track["id"])
            self.track_list.addItem(item)
            self._bind_track_row(item, track)

        selected = -1
        if prefer_track_id:
            selected = next(
                (
                    index
                    for index, track in enumerate(self.tracks)
                    if str(track.get("id") or "") == prefer_track_id
                ),
                -1,
            )
            if selected >= 0:
                self.current_index = selected
        if selected < 0 and prefer_row is not None and self.tracks:
            selected = max(0, min(prefer_row, len(self.tracks) - 1))
        if selected >= 0:
            self.track_list.setCurrentRow(selected)
        self.track_list.blockSignals(False)
        if selected >= 0:
            self._on_track_selected(selected)

    def _bind_track_row(self, item: QListWidgetItem, track: dict[str, Any]) -> None:
        row = QWidget()
        layout = QHBoxLayout(row)
        layout.setContentsMargins(2, 1, 4, 1)
        layout.setSpacing(4)

        menu_btn = QPushButton("⋯")
        menu_btn.setObjectName("TrackMenuButton")
        menu_btn.setFixedSize(22, 22)
        menu_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        menu_btn.setToolTip("Download (mesmas opções do Treblo)")
        menu_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        track_id = str(track.get("id") or "")
        menu_btn.clicked.connect(
            lambda _=False, tid=track_id, btn=menu_btn: self._open_track_download_menu(
                tid, btn
            )
        )

        title = QLabel(self._display_title(track))
        title.setObjectName("TrackRowTitle")
        title.setWordWrap(False)
        layout.addWidget(menu_btn, 0, Qt.AlignmentFlag.AlignVCenter)
        layout.addWidget(title, 1)

        item.setSizeHint(row.sizeHint())
        self.track_list.setItemWidget(item, row)

    def _track_row_title(self, item: QListWidgetItem | None) -> QLabel | None:
        if item is None:
            return None
        widget = self.track_list.itemWidget(item)
        if widget is None:
            return None
        label = widget.findChild(QLabel, "TrackRowTitle")
        return label if isinstance(label, QLabel) else None

    def _set_track_row_text(self, item: QListWidgetItem, text: str) -> None:
        label = self._track_row_title(item)
        if label is not None:
            label.setText(text)
        else:
            item.setText(text)

    def _open_track_download_menu(self, track_id: str, anchor: QWidget) -> None:
        track = next(
            (t for t in self.tracks if str(t.get("id") or "") == track_id),
            None,
        )
        if track is None:
            return
        # Seleciona a faixa do menu sem iniciar playback.
        try:
            row = self.tracks.index(track)
            self.track_list.setCurrentRow(row)
        except ValueError:
            pass

        menu = QMenu(self)
        menu.setTitle("Download")
        for fmt, label in DOWNLOAD_FORMATS:
            action = menu.addAction(label)
            action.triggered.connect(
                lambda _checked=False, f=fmt, t=track: self.download_track(t, f)
            )
        menu.exec(anchor.mapToGlobal(anchor.rect().bottomLeft()))

    def set_resume_target(
        self,
        *,
        track_id: str = "",
        position_ms: int = 0,
        resume_play: bool = False,
    ) -> None:
        """Agenda retomada da faixa/posição após a lista carregar."""
        self._resume_track_id = str(track_id or "")
        self._resume_position_ms = max(0, int(position_ms or 0))
        self._resume_play = bool(resume_play)
        self._resume_applied = False
        log.info(
            "resume_target track=%s pos=%sms play=%s",
            self._resume_track_id,
            self._resume_position_ms,
            self._resume_play,
        )

    def snapshot(self) -> dict[str, Any]:
        """Estado atual do player para persistência."""
        track_id = ""
        if 0 <= self.current_index < len(self.tracks):
            track_id = str(self.tracks[self.current_index].get("id") or "")
        elif self.track_list.currentRow() >= 0:
            item = self.track_list.currentItem()
            if item is not None:
                track_id = str(item.data(Qt.ItemDataRole.UserRole) or "")
        playing = (
            self.player.playbackState() == QMediaPlayer.PlaybackState.PlayingState
        )
        return {
            "project_id": str(
                self.project_combo.currentData()
                or self.preferred_project_id
                or ""
            ),
            "track_id": track_id,
            "position_ms": int(self.player.position() or 0),
            "was_playing": playing,
            "play_mode": str(self.play_mode.currentData() or "sequence"),
            "list_order": str(
                self.track_sort.currentData() or TRACK_SORT_DEFAULT
            ),
            "volume_pct": int(self.volume_knob.value()),
            "advance_pct": int(self.advance_knob.value()),
        }

    def _consume_pending_resume(self) -> None:
        if self._resume_applied or not self._resume_track_id or not self.tracks:
            return
        target = self._resume_track_id
        index = next(
            (
                i
                for i, track in enumerate(self.tracks)
                if str(track.get("id") or "") == target
            ),
            -1,
        )
        if index < 0:
            log.warning("Faixa de retomada não encontrada: %s", target)
            self._resume_applied = True
            return
        self._resume_applied = True
        log.warning(
            "Retomando faixa index=%s pos=%sms play=%s",
            index,
            self._resume_position_ms,
            self._resume_play,
        )
        self._play_index(
            index,
            position_ms=self._resume_position_ms,
            autoplay=self._resume_play,
        )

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
            title = self._track_row_title(item)
            if index == self.current_index and active:
                self._set_track_row_text(item, self._playing_marker(playing) + base)
                item.setBackground(QBrush(bg))
                item.setForeground(QBrush(fg))
                if title is not None:
                    title.setStyleSheet(f"color: {fg.name()}; font-weight: 600;")
            else:
                self._set_track_row_text(item, base)
                item.setData(Qt.ItemDataRole.BackgroundRole, None)
                item.setData(Qt.ItemDataRole.ForegroundRole, None)
                if title is not None:
                    title.setStyleSheet("")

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

    def _play_index(
        self,
        index: int,
        *,
        position_ms: int = 0,
        autoplay: bool = True,
    ) -> None:
        if not (0 <= index < len(self.tracks)):
            return
        self.current_index = index
        self.track_list.setCurrentRow(index)
        track = self.tracks[index]
        self._advance_fired_track_id = ""
        log.info(
            "play_index=%s title=%r seek=%sms autoplay=%s",
            index,
            track.get("title"),
            position_ms,
            autoplay,
        )
        self._pending_seek_ms = max(0, int(position_ms or 0))
        self.player.setSource(QUrl(str(track["source"])))
        if autoplay:
            self.player.play()
        else:
            # Carrega a mídia e posiciona sem iniciar o áudio.
            self.player.pause()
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

    def play_next_unheard(self) -> None:
        """Pula para a próxima faixa cujo título ainda não termina com (heard)."""
        if not self.tracks:
            return
        index = next_unheard_index(self.tracks, self.current_index)
        if index < 0:
            self.now_playing.setText("Nenhuma música sem (heard)")
            return
        log.info("play_next_unheard index=%s title=%r", index, self.tracks[index].get("title"))
        self._play_index(index)

    def set_volume_pct(self, pct: int) -> None:
        value = max(0, min(100, int(pct)))
        self.volume_knob.blockSignals(True)
        self.volume_knob.setValue(value)
        self.volume_knob.blockSignals(False)
        self._apply_volume(value)

    def set_advance_pct(self, pct: int) -> None:
        value = max(5, min(100, int(pct)))
        self.advance_knob.blockSignals(True)
        self.advance_knob.setValue(value)
        self.advance_knob.blockSignals(False)
        self.advance_value.setText(f"{value}%")

    def _on_volume_changed(self, value: int) -> None:
        self._apply_volume(int(value))

    def _apply_volume(self, pct: int) -> None:
        pct = max(0, min(100, int(pct)))
        self.audio_output.setVolume(pct / 100.0)
        self.volume_value.setText(f"{pct}%")

    def _on_advance_changed(self, value: int) -> None:
        self.advance_value.setText(f"{int(value)}%")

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
        if self._pending_seek_ms >= 0 and duration > 0:
            seek = min(self._pending_seek_ms, max(0, duration - 400))
            self._pending_seek_ms = -1
            self.player.setPosition(seek)
            self.progress_slider.setValue(seek)
            self.elapsed_label.setText(self._format_time(seek))
            log.debug("seek aplicado=%sms / duration=%sms", seek, duration)

    def _on_position(self, position: int) -> None:
        if not self.progress_slider.isSliderDown():
            self.progress_slider.setValue(position)
        self.elapsed_label.setText(self._format_time(position))
        if not (0 <= self.current_index < len(self.tracks)):
            return
        track = self.tracks[self.current_index]
        track_id = str(track["id"])
        if position >= 10_000:
            if track_id not in self._heard_marked and not title_is_heard(
                str(track.get("title") or "")
            ):
                self._heard_marked.add(track_id)
                self._rename_track(track, self._with_heard(str(track["title"])))
        duration = int(self.player.duration() or 0)
        advance_pct = int(self.advance_knob.value())
        if should_auto_advance(
            position_ms=position,
            duration_ms=duration,
            advance_pct=advance_pct,
            already_fired=self._advance_fired_track_id == track_id,
        ):
            self._advance_fired_track_id = track_id
            log.info(
                "auto-advance %s%% track=%s pos=%s/%s",
                advance_pct,
                track_id,
                position,
                duration,
            )
            # Evita reentrância no mesmo tick do QMediaPlayer.
            QTimer.singleShot(0, self.play_next)

    def _seek_to(self, position: int) -> None:
        self.player.setPosition(max(0, int(position)))
        self.elapsed_label.setText(self._format_time(position))

    def _commit_seek(self) -> None:
        self._seek_to(self.progress_slider.value())

    def _on_seek_action(self, action: int) -> None:
        # Clique na trilha / PageUp-Down atualizam o valor sem sliderMoved.
        if action in (
            QAbstractSlider.SliderAction.SliderMove,
            QAbstractSlider.SliderAction.SliderPageStepAdd,
            QAbstractSlider.SliderAction.SliderPageStepSub,
            QAbstractSlider.SliderAction.SliderSingleStepAdd,
            QAbstractSlider.SliderAction.SliderSingleStepSub,
            QAbstractSlider.SliderAction.SliderToMinimum,
            QAbstractSlider.SliderAction.SliderToMaximum,
        ):
            QTimer.singleShot(0, self._commit_seek)

    @staticmethod
    def _format_time(milliseconds: int) -> str:
        seconds = max(0, int(milliseconds / 1000))
        return f"{seconds // 60}:{seconds % 60:02d}"

    @staticmethod
    def _with_heard(title: str) -> str:
        clean = _HEARD_SUFFIX.sub("", title).strip()
        return f"{clean} (heard)"

    def favorite_selected(self) -> None:
        track = self._selected_track()
        if not track:
            return
        desired = not bool(track.get("favorite"))
        log.info(
            "favorite_selected track_id=%s desired=%s",
            track.get("id"),
            desired,
        )
        self._set_favorite(track, desired)

    def trash_selected(self) -> None:
        track = self._selected_track()
        if not track:
            return
        title = str(track.get("title") or "esta música")
        answer = QMessageBox.question(
            self,
            "Lixeira",
            f"Enviar para a lixeira?\n\n{title}",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        self._trash_track(track)

    def rate_selected(self, score: str) -> None:
        track = self._selected_track()
        if not track:
            return
        score_value = self._score_value(score)
        # Nota 0 = lixeira, com confirmação.
        if score_value <= 0:
            title = str(track.get("title") or "esta música")
            answer = QMessageBox.question(
                self,
                "Nota 0 → lixeira",
                f"Nota 0 envia a música para a lixeira.\n\n"
                f"Confirmar?\n\n{title}",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if answer != QMessageBox.StandardButton.Yes:
                return
            log.warning("rate_selected 0 → trash track_id=%s", track.get("id"))
            self._trash_track(track)
            return

        old_title = str(track.get("title") or "")
        new_title = self._title_with_score(old_title, score)
        log.info(
            "rate_selected score=%s track_id=%s old=%r new=%r",
            score,
            track.get("id"),
            old_title,
            new_title,
        )
        self._rename_track(track, new_title, old_title=old_title)
        # Qualquer nota > 0 favorita automaticamente.
        if not track.get("favorite"):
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
                self.now_playing.setText(
                    f"{'♥ Favoritada' if desired else '♡ Desfavoritada'}: "
                    f"{track.get('title') or ''}"
                )
            else:
                status = (
                    result.get("status")
                    if isinstance(result, dict)
                    else "?"
                )
                log.error("favorite falhou status=%s result=%r", status, result)
                self.now_playing.setText("Falha ao atualizar favorito no Treblo")

        self._run_async(script, applied)

    def _trash_track(self, track: dict[str, Any]) -> None:
        track_id = str(track.get("id") or "")
        if not track_id:
            return
        title = str(track.get("title") or "")
        payload = json.dumps({"trackIds": [track_id]})
        script = f"""
        fetch('/api/v1/tracks/trash', {{
          method: 'POST',
          headers: {{'content-type': 'application/json'}},
          body: {json.dumps(payload)}
        }}).then(async response => ({{
          ok: response.ok, status: response.status,
          body: await response.text()
        }}))
        """

        def applied(result: Any) -> None:
            if isinstance(result, dict) and result.get("ok"):
                log.warning("track enviada à lixeira id=%s title=%r", track_id, title)
                self._remove_track_locally(track)
                self.now_playing.setText(f"Lixeira: {title or track_id}")
            else:
                status = (
                    result.get("status")
                    if isinstance(result, dict)
                    else "?"
                )
                log.error("trash falhou status=%s result=%r", status, result)
                self.now_playing.setText("Falha ao enviar para a lixeira")

        self._run_async(script, applied)

    def _remove_track_locally(self, track: dict[str, Any]) -> None:
        try:
            index = self.tracks.index(track)
        except ValueError:
            return
        was_current = index == self.current_index
        del self.tracks[index]
        self.track_list.takeItem(index)
        if was_current:
            self.player.stop()
            self.current_index = -1
            self.favorite_button.setText(self._fav_glyph(False))
            if self.tracks:
                next_index = min(index, len(self.tracks) - 1)
                self._play_index(next_index, autoplay=False)
            else:
                self.now_playing.setText("Nenhuma música restante neste projeto")
                self._set_controls_enabled(False)
        elif self.current_index > index:
            self.current_index -= 1
        self._refresh_playing_markers()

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
            self._set_track_row_text(item, self._display_title(track))
            if index == self.current_index:
                self._refresh_playing_markers()

    def download_track(self, track: dict[str, Any], format_id: str) -> None:
        """Baixa a faixa no formato do menu Treblo (OGG/WAV/MP3/FLAC/M4A)."""
        track_id = str(track.get("id") or "")
        title = str(track.get("title") or "musica").strip() or "musica"
        fmt = str(format_id or "ogg").lower().strip()
        if not track_id:
            return
        jar = getattr(self.browser_panel, "cookie_jar", None)
        token = ""
        if jar is not None and hasattr(jar, "access_token"):
            token = str(jar.access_token() or "")
        if not token:
            self.now_playing.setText(
                "Faça login no Browser para baixar (sessão Treblo necessária)"
            )
            return

        safe_title = re.sub(r'[<>:"/\\|?*]+', "_", title).strip(" .") or "musica"
        default_dir = QStandardPaths.writableLocation(
            QStandardPaths.StandardLocation.DownloadLocation
        ) or str(Path.home() / "Downloads")
        default_path = str(Path(default_dir) / f"{safe_title}.{fmt}")
        save_path, _ = QFileDialog.getSaveFileName(
            self,
            f"Salvar {fmt.upper()}",
            default_path,
            f"{fmt.upper()} (*.{fmt});;Todos (*.*)",
        )
        if not save_path:
            return

        self.now_playing.setText(f"Preparando download {fmt.upper()}…")
        token_js = json.dumps(token)
        track_js = json.dumps(track_id)
        fmt_js = json.dumps(fmt)
        script = f"""
        (async () => {{
          const response = await fetch(
            'https://p.treblo.com/process/download_audio',
            {{
              method: 'POST',
              headers: {{
                'content-type': 'application/json',
                'Authorization': 'Bearer ' + {token_js}
              }},
              body: JSON.stringify({{
                track_id: {track_js},
                format: {fmt_js}
              }})
            }}
          );
          const text = await response.text();
          let payload = null;
          try {{ payload = JSON.parse(text); }} catch (_) {{}}
          if (!response.ok) {{
            const detail = (payload && (payload.detail || payload.error || payload.message))
              || text.slice(0, 180)
              || ('HTTP ' + response.status);
            throw new Error(String(detail));
          }}
          const audioUrl = payload && (payload.audio_url || payload.audioUrl || payload.url);
          if (!audioUrl) throw new Error('Resposta sem audio_url');
          return {{ audio_url: audioUrl, format: {fmt_js} }};
        }})()
        """

        def applied(result: Any) -> None:
            if not isinstance(result, dict) or not result.get("audio_url"):
                self.now_playing.setText(
                    f"Falha no download {fmt.upper()}: {result}"
                )
                return
            url = str(result["audio_url"])
            self.now_playing.setText(f"Baixando {fmt.upper()}…")
            try:
                req = urllib.request.Request(
                    url,
                    headers={"User-Agent": "TrebloAutomator/1.0"},
                )
                with urllib.request.urlopen(req, timeout=120) as resp:
                    data = resp.read()
                Path(save_path).write_bytes(data)
                self.now_playing.setText(
                    f"Download {fmt.upper()} salvo: {Path(save_path).name}"
                )
                log.warning(
                    "download ok track=%s format=%s bytes=%s path=%s",
                    track_id,
                    fmt,
                    len(data),
                    save_path,
                )
            except urllib.error.HTTPError as exc:
                self.now_playing.setText(
                    f"Falha ao salvar {fmt.upper()}: HTTP {exc.code}"
                )
                log.exception("download HTTPError")
            except Exception as exc:
                self.now_playing.setText(f"Falha ao salvar {fmt.upper()}: {exc}")
                log.exception("download falhou")

        # Conversão WAV/FLAC pode demorar; dá mais tempo que o poll padrão.
        self._run_async(script, applied, timeout_ticks=240)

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
            self.unheard_button,
            self.favorite_button,
            self.trash_button,
            self.play_mode,
            self.progress_slider,
            self.volume_knob,
            self.advance_knob,
            *self._score_buttons,
        ):
            widget.setEnabled(enabled)

    def _on_player_error(
        self, _error: QMediaPlayer.Error, error_string: str
    ) -> None:
        if error_string:
            log.error("QMediaPlayer error=%s", error_string)
            self.now_playing.setText(f"Erro ao tocar: {error_string}")
