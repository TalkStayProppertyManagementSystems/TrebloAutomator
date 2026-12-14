from __future__ import annotations

"""Aparência do Treblo Automator.

Dois eixos independentes:
  densidade  → normal | discreto
  paleta     → marca (verde) | escuro (preto / branco / cinza)

Combinações expostas ao usuário:
  normal · discreto · escuro · escuro discreto
"""

NORMAL_QSS = """
QWidget {
    background-color: #0e1015;
    color: #e6e9f0;
    font-family: "Segoe UI", "Inter", sans-serif;
    font-size: 13px;
}

QWebEngineView {
    background-color: #ffffff;
    border: 1px solid #232838;
    border-radius: 6px;
}

QMainWindow { background-color: #0e1015; }

#Sidebar {
    background-color: #141720;
    border-right: none;
}

QSplitter#MainSplitter::handle:horizontal {
    background-color: #232838;
    width: 5px;
    margin: 0;
}

QSplitter#MainSplitter::handle:horizontal:hover {
    background-color: #7dffa8;
}

QPushButton#TrackMenuButton {
    background-color: transparent;
    color: #aeb8cc;
    border: none;
    border-radius: 4px;
    padding: 0;
    font-size: 14px;
    font-weight: 700;
}

QPushButton#TrackMenuButton:hover {
    background-color: #263047;
    color: #7dffa8;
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

#SidebarSection[dropTarget="true"] {
    border: 1px dashed #7dffa8;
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

#PlayerInline {
    background-color: transparent;
    border: none;
    border-radius: 0;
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

QDial#PlayerKnob {
    background-color: transparent;
    min-width: 64px;
    min-height: 64px;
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

#StatusStrong {
    font-weight: 600;
    color: #ffffff;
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

# Densidade corporativa: tipografia padrão, peso regular, cantos contidos.
_DISCRETE_DENSITY_QSS = """
QWidget {
    font-size: 12px;
    font-weight: 400;
}

QPushButton#SidebarToggle {
    margin-top: 10px;
    font-size: 10px;
    font-weight: 400;
    border-radius: 0 3px 3px 0;
}

#BrandTitle {
    font-size: 13px;
    font-weight: 500;
}

#BrandProduct {
    font-size: 9px;
    font-weight: 500;
    letter-spacing: 0.3px;
}

#BrandSubtitle {
    font-size: 10px;
    font-weight: 400;
    padding: 2px 2px 8px 2px;
}

QPushButton#NavButton {
    border-radius: 3px;
    padding: 5px 8px;
    font-size: 12px;
    font-weight: 400;
}

QPushButton#NavButton[active="true"] {
    font-weight: 500;
}

#StatusCard, #SidebarSection, #PlayerCard {
    border-radius: 4px;
    padding: 6px;
}

QPushButton#SectionToggle {
    font-weight: 500;
    padding: 1px 1px;
}

QPushButton#ScoreButton {
    border-width: 1px;
    border-radius: 6px;
    font-size: 9px;
    font-weight: 500;
}

QPushButton {
    border-radius: 3px;
    padding: 4px 8px;
    font-size: 12px;
    font-weight: 400;
}

QPushButton#PrimaryButton {
    border-radius: 3px;
    padding: 6px 10px;
    font-size: 12px;
    font-weight: 500;
}

QLineEdit, QTextEdit, QPlainTextEdit, QSpinBox, QComboBox {
    border-radius: 3px;
    padding: 4px 7px;
    font-size: 12px;
    font-weight: 400;
}

QGroupBox {
    border-radius: 4px;
    margin-top: 10px;
    padding: 10px 8px 8px 8px;
    font-weight: 400;
}

QListWidget {
    border-radius: 4px;
}

QListWidget::item {
    padding: 6px;
}

#SectionTitle {
    font-size: 14px;
    font-weight: 500;
}

#SectionSubtitle {
    font-size: 11px;
    font-weight: 400;
}

#AccentText, #MutedText, #StatusStrong {
    font-weight: 400;
}

QScrollBar:vertical {
    width: 8px;
}
"""

# Paleta estritamente preto / branco / cinza.
_DARK_MONO_REPLACEMENTS = (
    ("#0e1015", "#000000"),
    ("#141720", "#0a0a0a"),
    ("#1a1f2c", "#121212"),
    ("#aeb8cc", "#b0b0b0"),
    ("#30384e", "#3a3a3a"),
    ("#263047", "#2a2a2a"),
    ("#7dffa8", "#d0d0d0"),
    ("#8b93a7", "#8a8a8a"),
    ("#b8c0d4", "#b5b5b5"),
    ("#1d2230", "#1a1a1a"),
    ("#1e3a2f", "#2c2c2c"),
    ("#1a1e2b", "#141414"),
    ("#282e42", "#333333"),
    ("#11151f", "#0d0d0d"),
    ("#2b3348", "#333333"),
    ("#1d2735", "#1a1a1a"),
    ("#33425a", "#404040"),
    ("#18a86b", "#707070"),
    ("#202536", "#1c1c1c"),
    ("#2e354d", "#3a3a3a"),
    ("#2a3147", "#2a2a2a"),
    ("#3f4868", "#4a4a4a"),
    ("#171a24", "#121212"),
    ("#5b6275", "#6a6a6a"),
    ("#222635", "#2a2a2a"),
    ("#1fbf7a", "#8a8a8a"),
    ("#234636", "#2a2a2a"),
    ("#8aa996", "#8a8a8a"),
    ("#161924", "#121212"),
    ("#f0f2f7", "#f2f2f2"),
    ("#293045", "#3a3a3a"),
    ("#131620", "#0f0f0f"),
    ("#232838", "#2e2e2e"),
    ("#c8d0e3", "#c8c8c8"),
    ("#a9b4cc", "#a8a8a8"),
    ("#1e2230", "#1a1a1a"),
    ("#101218", "#050505"),
    ("#2b3248", "#3a3a3a"),
    ("#e6e9f0", "#e8e8e8"),
    ("#ffffff", "#ffffff"),
)


def _apply_replacements(qss: str, pairs: tuple[tuple[str, str], ...]) -> str:
    out = qss
    for old, new in pairs:
        out = out.replace(old, new)
    return out


def _compose(base: str, *, discrete: bool, mono: bool) -> str:
    qss = base
    if mono:
        qss = _apply_replacements(qss, _DARK_MONO_REPLACEMENTS)
    if discrete:
        qss = qss + "\n" + _DISCRETE_DENSITY_QSS
        if mono:
            # O bloco de densidade reintroduz seletores sem cores; reforça
            # tipografia contida já coberta. Nada a remapear de verde aqui.
            pass
    return qss


THEME_NORMAL = "normal"
THEME_DISCRETE = "discrete"
THEME_DARK = "dark"
THEME_DARK_DISCRETE = "dark_discrete"
DEFAULT_THEME = THEME_NORMAL

# Migração de nomes antigos persistidos no QSettings.
_THEME_ALIASES = {
    "dark_studio": THEME_NORMAL,
    "corporate_teams": THEME_DISCRETE,
    # O antigo tema separado agora é o próprio Escuro, que já inclui
    # automaticamente a densidade visual discreta.
    THEME_DARK_DISCRETE: THEME_DARK,
}

THEME_OPTIONS = (
    ("Normal", THEME_NORMAL),
    ("Discreto", THEME_DISCRETE),
    ("Escuro discreto (preto, branco e cinza)", THEME_DARK),
)

THEME_STYLESHEETS = {
    THEME_NORMAL: _compose(NORMAL_QSS, discrete=False, mono=False),
    THEME_DISCRETE: _compose(NORMAL_QSS, discrete=True, mono=False),
    THEME_DARK: _compose(NORMAL_QSS, discrete=True, mono=True),
}


def normalize_theme(theme_name: str) -> str:
    value = (theme_name or "").strip()
    value = _THEME_ALIASES.get(value, value)
    return value if value in THEME_STYLESHEETS else DEFAULT_THEME


def stylesheet_for(theme_name: str) -> str:
    return THEME_STYLESHEETS[normalize_theme(theme_name)]


def is_discrete(theme_name: str) -> bool:
    return normalize_theme(theme_name) in {THEME_DISCRETE, THEME_DARK}


def is_monochrome(theme_name: str) -> bool:
    return normalize_theme(theme_name) == THEME_DARK


def brand_mark_size(theme_name: str) -> int:
    return 28 if is_discrete(theme_name) else 48


def sidebar_width(theme_name: str) -> int:
    return 236 if is_discrete(theme_name) else 270


# Tipografia corporativa no site embutido (modos discreto / escuro).
SITE_CSS_CORPORATE = """
html {
  font-size: 14px !important;
}
body, p, span, label, li, td, th, a, input, textarea, select, button, [role="button"] {
  font-weight: 400 !important;
  letter-spacing: 0.01em !important;
}
h1, h2, h3, h4, h5, h6 {
  font-weight: 500 !important;
  letter-spacing: 0 !important;
}
h1 { font-size: 1.25rem !important; line-height: 1.35 !important; }
h2 { font-size: 1.1rem !important; line-height: 1.35 !important; }
h3, h4 { font-size: 1rem !important; line-height: 1.4 !important; }
h5, h6 { font-size: 0.95rem !important; line-height: 1.4 !important; }
strong, b { font-weight: 500 !important; }
.font-bold, .font-semibold, .font-extrabold, .font-black,
[class*="font-bold"], [class*="font-semibold"],
[class*="font-extrabold"], [class*="font-black"] {
  font-weight: 500 !important;
}
.text-2xl, .text-3xl, .text-4xl, .text-5xl, .text-6xl,
[class*="text-2xl"], [class*="text-3xl"], [class*="text-4xl"],
[class*="text-5xl"], [class*="text-6xl"] {
  font-size: 1.15rem !important;
  line-height: 1.35 !important;
  font-weight: 500 !important;
}
.text-xl, [class*="text-xl"] {
  font-size: 1.05rem !important;
  font-weight: 500 !important;
}
.text-lg, [class*="text-lg"] {
  font-size: 1rem !important;
  font-weight: 400 !important;
}
button, [role="button"], a {
  font-size: 0.875rem !important;
  font-weight: 400 !important;
}
button svg, [role="button"] svg, a svg,
li svg, [class*="icon"] svg {
  width: 14px !important;
  height: 14px !important;
  min-width: 14px !important;
  min-height: 14px !important;
  opacity: 0.8 !important;
}
svg[class*="size-"], svg[class*="h-"], svg[class*="w-"] {
  width: 14px !important;
  height: 14px !important;
}
img[src*="TrebloLogo"] {
  filter: grayscale(1) brightness(1.15) !important;
  opacity: .55 !important;
}
canvas.absolute.inset-0.size-full { opacity: 0 !important; }
"""

SITE_CSS_DISCRETE = SITE_CSS_CORPORATE

SITE_CSS_DARK = SITE_CSS_CORPORATE + """
:root {
  color-scheme: dark !important;
  --background: #000000 !important;
  --foreground: #f2f2f2 !important;
  --card: #0f0f0f !important;
  --card-foreground: #f2f2f2 !important;
  --popover: #0f0f0f !important;
  --popover-foreground: #f2f2f2 !important;
  --primary: #707070 !important;
  --primary-foreground: #ffffff !important;
  --secondary: #1c1c1c !important;
  --secondary-foreground: #f2f2f2 !important;
  --muted: #1c1c1c !important;
  --muted-foreground: #8a8a8a !important;
  --accent: #2c2c2c !important;
  --accent-foreground: #ffffff !important;
  --border: #3a3a3a !important;
  --input: #3a3a3a !important;
  --ring: #8a8a8a !important;
}
html { filter: grayscale(1) !important; }
html, body { background: #000000 !important; color: #f2f2f2 !important; }
header, nav, aside, footer { border-color: #3a3a3a !important; }
input, textarea, select {
  background-color: #121212 !important;
  color: #f2f2f2 !important;
  border-color: #3a3a3a !important;
}
button, [role="button"] { border-color: #404040 !important; }
a { color: #d0d0d0 !important; }
img[src*="TrebloLogo"] {
  filter: grayscale(1) brightness(0) invert(1) !important;
  opacity: .5 !important;
}
.treblo-mono-recolor,
.treblo-mono-recolor::before,
.treblo-mono-recolor::after {
  background-color: #2c2c2c !important;
  background-image: none !important;
  color: #f2f2f2 !important;
}
"""


def site_css_for(theme_name: str) -> str:
    theme = normalize_theme(theme_name)
    if is_monochrome(theme):
        return SITE_CSS_DARK
    if is_discrete(theme):
        return SITE_CSS_DISCRETE
    return ""
