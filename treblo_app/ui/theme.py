DARK_STUDIO_QSS = """
QWidget {
    background-color: #0e1015;
    color: #e6e9f0;
    font-family: "Segoe UI", "Inter", sans-serif;
    font-size: 13px;
}

/* Não pintar por cima do Chromium embutido */
QWebEngineView {
    background-color: #ffffff;
    border: 1px solid #232838;
    border-radius: 6px;
}

QMainWindow { background-color: #0e1015; }

#Sidebar {
    background-color: #141720;
    border-right: 1px solid #232838;
}

QPushButton#SidebarToggle {
    background-color: #1a1f2c;
    color: #aeb8cc;
    border: 1px solid #30384e;
    border-left: none;
    border-radius: 0 7px 7px 0;
    padding: 0;
    margin-top: 16px;
    font-size: 11px;
}

QPushButton#SidebarToggle:hover {
    background-color: #263047;
    color: #7dffa8;
}

#BrandTitle {
    font-size: 21px;
    font-weight: 800;
    color: #ffffff;
    padding: 0;
}

#BrandProduct {
    font-size: 10px;
    font-weight: 700;
    color: #7dffa8;
    padding: 0;
}

#BrandSubtitle {
    font-size: 11px;
    color: #8b93a7;
    padding: 4px 4px 12px 4px;
}

QPushButton#NavButton {
    background-color: transparent;
    color: #b8c0d4;
    border: none;
    border-radius: 8px;
    text-align: left;
    padding: 10px 14px;
    font-size: 13px;
    font-weight: 500;
}

QPushButton#NavButton:hover {
    background-color: #1d2230;
    color: #ffffff;
}

QPushButton#NavButton[active="true"] {
    background-color: #1e3a2f;
    color: #7dffa8;
    font-weight: 600;
}

#StatusCard {
    background-color: #1a1e2b;
    border: 1px solid #282e42;
    border-radius: 10px;
    padding: 10px;
}

#SidebarSection {
    background-color: #1a1e2b;
    border: 1px solid #282e42;
    border-radius: 10px;
}

QPushButton#SectionToggle {
    background-color: transparent;
    color: #e6e9f0;
    border: none;
    border-radius: 5px;
    padding: 3px 2px;
    text-align: left;
    font-weight: 700;
}

QPushButton#SectionToggle:hover {
    background-color: #263047;
}

#PlayerCard {
    background-color: #11151f;
    border: 1px solid #2b3348;
    border-radius: 10px;
}

QPushButton#ScoreButton {
    background-color: #1d2735;
    color: #7dffa8;
    border: 2px solid #33425a;
    border-radius: 14px;
    padding: 0;
    font-size: 10px;
    font-weight: 700;
}

QPushButton#ScoreButton:hover {
    background-color: #18a86b;
    border-color: #7dffa8;
    color: #ffffff;
}

QPushButton {
    background-color: #202536;
    color: #e6e9f0;
    border: 1px solid #2e354d;
    border-radius: 8px;
    padding: 7px 14px;
    font-weight: 500;
}

QPushButton:hover {
    background-color: #2a3147;
    border-color: #3f4868;
}

QPushButton:disabled {
    background-color: #171a24;
    color: #5b6275;
    border-color: #222635;
}

QPushButton#PrimaryButton {
    background-color: #18a86b;
    color: #ffffff;
    border: none;
    border-radius: 8px;
    padding: 10px 20px;
    font-size: 14px;
    font-weight: 600;
}

QPushButton#PrimaryButton:hover { background-color: #1fbf7a; }
QPushButton#PrimaryButton:disabled {
    background-color: #234636;
    color: #8aa996;
}

QLineEdit, QTextEdit, QPlainTextEdit, QSpinBox, QComboBox {
    background-color: #161924;
    color: #f0f2f7;
    border: 1px solid #293045;
    border-radius: 8px;
    padding: 7px 10px;
    selection-background-color: #18a86b;
}

QLineEdit:focus, QTextEdit:focus, QPlainTextEdit:focus {
    border: 1px solid #18a86b;
}

QSlider::groove:horizontal {
    height: 4px;
    background: #293045;
    border-radius: 2px;
}

QSlider::sub-page:horizontal {
    background: #18a86b;
    border-radius: 2px;
}

QSlider::handle:horizontal {
    width: 12px;
    margin: -4px 0;
    background: #ffffff;
    border-radius: 6px;
}

QGroupBox {
    background-color: #131620;
    border: 1px solid #232838;
    border-radius: 10px;
    margin-top: 12px;
    padding: 14px 12px 12px 12px;
    font-weight: 600;
    color: #c8d0e3;
}

QGroupBox::title {
    subcontrol-origin: margin;
    left: 12px;
    padding: 0 6px;
    color: #a9b4cc;
}

QListWidget {
    background-color: #131620;
    border: 1px solid #232838;
    border-radius: 10px;
    outline: none;
}

QListWidget::item {
    padding: 10px;
    border-bottom: 1px solid #1e2230;
}

QListWidget::item:selected {
    background-color: #1e3a2f;
    color: #ffffff;
}

#SectionTitle {
    font-size: 20px;
    font-weight: 700;
    color: #ffffff;
}

#SectionSubtitle {
    font-size: 12px;
    color: #8b93a7;
}

#AccentText {
    color: #7dffa8;
    font-weight: 600;
}

#MutedText {
    color: #8b93a7;
    font-weight: 600;
}

QScrollBar:vertical {
    background: #101218;
    width: 10px;
    margin: 0;
}

QScrollBar::handle:vertical {
    background: #2b3248;
    min-height: 24px;
    border-radius: 5px;
}

QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
"""

# Paleta discreta para uso em ambiente corporativo: preto, branco, cinzas e
# azul-marinho. O azul de ação é inspirado no Microsoft Teams.
CORPORATE_TEAMS_QSS = (
    DARK_STUDIO_QSS
    .replace("#0e1015", "#111827")
    .replace("#141720", "#182235")
    .replace("#1a1f2c", "#202c42")
    .replace("#aeb8cc", "#c5ccda")
    .replace("#30384e", "#394963")
    .replace("#263047", "#2d3e5b")
    .replace("#7dffa8", "#8ea6e8")
    .replace("#8b93a7", "#9da8bb")
    .replace("#b8c0d4", "#c7cfdd")
    .replace("#1d2230", "#243149")
    .replace("#1e3a2f", "#263b63")
    .replace("#1a1e2b", "#1d293d")
    .replace("#282e42", "#34435c")
    .replace("#11151f", "#141e2e")
    .replace("#2b3348", "#354661")
    .replace("#1d2735", "#253651")
    .replace("#33425a", "#465d82")
    .replace("#18a86b", "#4f64b5")
    .replace("#202536", "#27344a")
    .replace("#2e354d", "#3b4a64")
    .replace("#2a3147", "#34445f")
    .replace("#3f4868", "#526584")
    .replace("#171a24", "#202735")
    .replace("#5b6275", "#7d8799")
    .replace("#222635", "#30394a")
    .replace("#1fbf7a", "#6277c8")
    .replace("#234636", "#344469")
    .replace("#8aa996", "#a9b5cf")
    .replace("#161924", "#1d2738")
    .replace("#f0f2f7", "#f7f8fa")
    .replace("#293045", "#3a4962")
    .replace("#131620", "#172131")
    .replace("#232838", "#334158")
    .replace("#c8d0e3", "#d8deea")
    .replace("#a9b4cc", "#bac5d8")
    .replace("#1e2230", "#29364a")
    .replace("#101218", "#111925")
    .replace("#2b3248", "#41516c")
)

THEME_DARK_STUDIO = "dark_studio"
THEME_CORPORATE_TEAMS = "corporate_teams"
DEFAULT_THEME = THEME_DARK_STUDIO

THEME_OPTIONS = (
    ("Estúdio escuro", THEME_DARK_STUDIO),
    ("Corporativo (Teams)", THEME_CORPORATE_TEAMS),
)

THEME_STYLESHEETS = {
    THEME_DARK_STUDIO: DARK_STUDIO_QSS,
    THEME_CORPORATE_TEAMS: CORPORATE_TEAMS_QSS,
}


def stylesheet_for(theme_name: str) -> str:
    return THEME_STYLESHEETS.get(theme_name, DARK_STUDIO_QSS)
