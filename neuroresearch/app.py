"""Desktop UI for NeuroResearch AI.

The UI is intentionally kept close to the original design. Background jobs only
read/write data and emit Qt signals; all widget access stays on the GUI thread.
"""
from __future__ import annotations

import html
import sys
import threading
import webbrowser
from pathlib import Path

from PySide6.QtCore import Qt, Signal, QObject, QTimer
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QLabel,
    QPushButton, QListWidget, QListWidgetItem, QTextEdit, QSplitter,
    QTabWidget, QMessageBox, QComboBox, QLineEdit,
)

from .db import init_db, connect
from .sources import fetch_pubmed, fetch_europepmc, TOPICS
from .ai import analyze, generate_ideas
from .licensing import ensure_license

STYLE = '''
QMainWindow,QWidget { background:#101522; color:#e8edf7; font-family:Segoe UI; font-size:10pt; }
QLabel#hero { font-size:22pt; font-weight:700; color:#f4f7ff; }
QLabel#muted { color:#9aa8bd; }
QPushButton { background:#283653; border:1px solid #3c5277; border-radius:8px; padding:8px 13px; color:white; }
QPushButton:hover { background:#38517d; }
QPushButton:disabled { color:#8290a6; background:#1d2738; }
QListWidget,QTextEdit,QLineEdit,QComboBox { background:#171f30; border:1px solid #2c3b56; border-radius:8px; padding:7px; color:#e8edf7; }
QTabWidget::pane { border:1px solid #293650; border-radius:8px; }
QTabBar::tab { background:#1b263a; padding:10px 16px; margin-right:3px; }
QTabBar::tab:selected { background:#354a70; }
QStatusBar { color:#b9c6d9; }
'''


class Bus(QObject):
    status = Signal(str)
    fetched = Signal(int)
    failed = Signal(str)
    analyzed = Signal(str, str)


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("NeuroResearch AI")
        self.resize(1250, 820)
        self.bus = Bus()
        self.bus.status.connect(self.statusBar().showMessage)
        self.bus.fetched.connect(self.on_fetched)
        self.bus.failed.connect(self.on_failed)
        self.bus.analyzed.connect(self.on_analyzed)

        root = QWidget()
        self.setCentralWidget(root)
        outer = QVBoxLayout(root)
        head = QHBoxLayout()
        title = QVBoxLayout()
        hero = QLabel("NeuroResearch AI")
        hero.setObjectName("hero")
        sub = QLabel("Daily neuroscience & neurology literature intelligence")
        sub.setObjectName("muted")
        title.addWidget(hero)
        title.addWidget(sub)
        head.addLayout(title)
        head.addStretch()
        self.refresh_btn = QPushButton("↻  Refresh literature")
        self.refresh_btn.clicked.connect(self.refresh)
        head.addWidget(self.refresh_btn)
        outer.addLayout(head)

        self.tabs = QTabWidget()
        outer.addWidget(self.tabs)
        self._build_feed()
        self._build_saved()
        self._build_ideas()
        self._build_settings()
        self.statusBar().showMessage("Ready. Select Refresh literature to fetch recent records.")
        self.load_articles()

        # Automatic refresh runs on launch and every 24h while the app is open.
        QTimer.singleShot(1800, self.refresh)
        self.daily_timer = QTimer(self)
        self.daily_timer.setInterval(24 * 60 * 60 * 1000)
        self.daily_timer.timeout.connect(self.refresh)
        self.daily_timer.start()

    def _build_feed(self):
        tab = QWidget()
        lay = QVBoxLayout(tab)
        bar = QHBoxLayout()
        bar.addWidget(QLabel("Topic:"))
        self.topic = QComboBox()
        self.topic.addItem("All topics")
        self.topic.addItems(list(TOPICS.keys()))
        self.topic.currentTextChanged.connect(self.load_articles)
        bar.addWidget(self.topic)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Filter title / journal / abstract…")
        self.search.textChanged.connect(self.load_articles)
        bar.addWidget(self.search)
        lay.addLayout(bar)

        split = QSplitter(Qt.Horizontal)
        self.article_list = QListWidget()
        self.article_list.currentItemChanged.connect(self.show_article)
        self.detail = QTextEdit()
        self.detail.setReadOnly(True)
        self.detail.setOpenExternalLinks(True)
        split.addWidget(self.article_list)
        split.addWidget(self.detail)
        split.setSizes([430, 750])
        lay.addWidget(split)

        actions = QHBoxLayout()
        self.save_btn = QPushButton("☆ Save article")
        self.save_btn.clicked.connect(self.save_article)
        self.analyze_btn = QPushButton("✦ AI abstract analysis")
        self.analyze_btn.clicked.connect(self.analyze_article)
        self.open_btn = QPushButton("Open PubMed record")
        self.open_btn.clicked.connect(self.open_record)
        actions.addWidget(self.save_btn)
        actions.addWidget(self.analyze_btn)
        actions.addWidget(self.open_btn)
        actions.addStretch()
        lay.addLayout(actions)
        self.tabs.addTab(tab, "Daily Feed")

    def _build_saved(self):
        tab = QWidget()
        lay = QVBoxLayout(tab)
        self.saved_list = QListWidget()
        self.saved_list.currentItemChanged.connect(self.show_saved)
        self.saved_detail = QTextEdit()
        self.saved_detail.setReadOnly(True)
        split = QSplitter(Qt.Horizontal)
        split.addWidget(self.saved_list)
        split.addWidget(self.saved_detail)
        lay.addWidget(split)
        self.tabs.addTab(tab, "Saved Library")
        self.load_saved()

    def _build_ideas(self):
        tab = QWidget()
        lay = QVBoxLayout(tab)
        row = QHBoxLayout()
        row.addWidget(QLabel("Research focus:"))
        self.interest = QLineEdit("Neuroimmunology, neurodegeneration and clinical neurology")
        row.addWidget(self.interest)
        self.idea_btn = QPushButton("Generate research ideas from saved papers")
        self.idea_btn.clicked.connect(self.make_ideas)
        row.addWidget(self.idea_btn)
        lay.addLayout(row)
        self.idea_output = QTextEdit()
        self.idea_output.setReadOnly(True)
        self.idea_output.setPlaceholderText("Research ideas will appear here. Save relevant articles first.")
        lay.addWidget(self.idea_output)
        self.tabs.addTab(tab, "Idea Lab")

    def _build_settings(self):
        tab = QWidget()
        lay = QVBoxLayout(tab)
        lay.addWidget(QLabel("Configuration"))
        lay.addWidget(QLabel("Edit the .env file beside the EXE to set AI_MODE, OPENAI_API_KEY, OPENAI_MODEL and Ollama settings. Never share your API key."))
        lay.addWidget(QLabel("Hybrid mode tries the cloud model first when an API key exists, then falls back to local Ollama."))
        lay.addWidget(QLabel("For local inference, install Ollama and pull a model (example: ollama pull llama3.1:8b)."))
        lay.addWidget(QLabel("Data is stored locally in %APPDATA%\\NeuroResearchAI\\research.sqlite3."))
        self.tabs.addTab(tab, "Settings & Privacy")

    def load_articles(self):
        if not hasattr(self, "article_list"):
            return
        topic = self.topic.currentText() if hasattr(self, "topic") else "All topics"
        query = self.search.text().casefold() if hasattr(self, "search") else ""
        with connect() as conn:
            rows = conn.execute(
                "SELECT * FROM articles ORDER BY pubdate DESC, fetched_at DESC"
            ).fetchall()

        topic_terms = {
            "Neurodegeneration": ("alzheimer", "parkinson", "huntington", "als", "neurodegener"),
            "Epilepsy": ("epilep", "seizure", "ictal"),
            "Stroke": ("stroke", "ischemi", "thrombect", "cerebrovascular"),
            "Multiple Sclerosis": ("multiple sclerosis", "demyelin", "ms "),
            "Neuroimmunology": ("neuroimmun", "microglia", "neuroinflamm", "immune"),
            "Neuro-oncology": ("glioma", "glioblastoma", "brain tumor", "neuro-oncol"),
            "Neurogenetics": ("neurogen", "genome", "variant", "mutation"),
            "Neuropharmacology": ("neuropharm", "neurotherap", "drug"),
            "Neuroimaging": ("neuroimag", "mri", "fmri", "pet scan"),
            "Basic Neuroscience": ("synapse", "neuronal", "neuroplastic", "connectome", "neuron"),
            "Clinical Neurology": ("neurolog", "neuropathy", "movement disorder"),
        }
        self.article_list.blockSignals(True)
        self.article_list.clear()
        for row in rows:
            title = row["title"] or "Untitled article"
            journal = row["journal"] or ""
            abstract = row["abstract"] or ""
            haystack = f"{title} {journal} {abstract}".casefold()
            if query and query not in haystack:
                continue
            if topic != "All topics":
                terms = topic_terms.get(topic, (topic.casefold(),))
                if not any(term in haystack for term in terms):
                    continue
            item = QListWidgetItem(f'{row["pubdate"] or "Date n/a"}  |  {title}')
            item.setData(Qt.UserRole, row["pmid"])
            self.article_list.addItem(item)
        self.article_list.blockSignals(False)
        if self.article_list.count():
            self.article_list.setCurrentRow(0)
        else:
            self.detail.clear()

    def load_saved(self):
        if not hasattr(self, "saved_list"):
            return
        with connect() as conn:
            rows = conn.execute(
                "SELECT a.* FROM articles a JOIN saved s ON a.pmid=s.pmid ORDER BY s.saved_at DESC"
            ).fetchall()
        self.saved_list.clear()
        for row in rows:
            item = QListWidgetItem(row["title"] or "Untitled article")
            item.setData(Qt.UserRole, row["pmid"])
            self.saved_list.addItem(item)

    def current_article(self):
        item = self.article_list.currentItem()
        if not item:
            return None
        with connect() as conn:
            row = conn.execute("SELECT * FROM articles WHERE pmid=?", (item.data(Qt.UserRole),)).fetchone()
        return dict(row) if row else None

    def show_article(self, item, previous=None):
        if not item:
            return
        with connect() as conn:
            row = conn.execute(
                "SELECT a.*,x.summary,x.conclusion,x.design,x.strengths,x.limitations,x.verdict "
                "FROM articles a LEFT JOIN analyses x ON a.pmid=x.pmid WHERE a.pmid=?",
                (item.data(Qt.UserRole),),
            ).fetchone()
        if not row:
            return
        esc = lambda value: html.escape(str(value or ""))
        body = (
            f'<h2>{esc(row["title"])}</h2>'
            f'<p><b>{esc(row["journal"])}</b> · {esc(row["pubdate"])} · PMID {esc(row["pmid"])}</p>'
            f'<p>{esc(row["authors"])}</p>'
            f'<p><a href="{esc(row["url"])}">Open PubMed</a></p><hr>'
            f'<h3>Abstract</h3><p>{esc(row["abstract"] or "No abstract available").replace(chr(10), "<br>")}</p>'
        )
        if row["summary"]:
            body += (
                '<hr><h3>AI analysis</h3>'
                f'<p><b>Summary</b><br>{esc(row["summary"])}</p>'
                f'<p><b>Conclusion</b><br>{esc(row["conclusion"])}</p>'
                f'<p><b>Design</b><br>{esc(row["design"])}</p>'
                f'<p><b>Strengths</b><br>{esc(row["strengths"])}</p>'
                f'<p><b>Limitations</b><br>{esc(row["limitations"])}</p>'
                f'<p><b>Verdict</b><br>{esc(row["verdict"])}</p>'
            )
        self.detail.setHtml(body)

    def show_saved(self, item, previous=None):
        if not item:
            return
        with connect() as conn:
            row = conn.execute("SELECT * FROM articles WHERE pmid=?", (item.data(Qt.UserRole),)).fetchone()
        if row:
            self.saved_detail.setPlainText(
                f'{row["title"] or "Untitled article"}\n{row["journal"] or ""} · {row["pubdate"] or ""}'
                f'\nPMID: {row["pmid"]}\n\n{row["abstract"] or "No abstract available"}'
            )

    def refresh(self):
        if not self.refresh_btn.isEnabled():
            return
        selected_topic = self.topic.currentText()
        topics = [selected_topic] if selected_topic != "All topics" else list(TOPICS)
        self.refresh_btn.setEnabled(False)
        self.bus.status.emit("Fetching recent PubMed and Europe PMC records…")

        def work():
            try:
                merged = {}
                source_errors = []
                try:
                    for article in fetch_pubmed(7, 100, topics):
                        merged[str(article["pmid"])] = article
                except Exception as exc:
                    source_errors.append(f"PubMed: {exc}")
                try:
                    for article in fetch_europepmc(7, 50, topics):
                        pmid = str(article["pmid"])
                        if pmid not in merged or (not merged[pmid].get("abstract") and article.get("abstract")):
                            merged[pmid] = article
                except Exception as exc:
                    source_errors.append(f"Europe PMC: {exc}")

                if merged:
                    with connect() as conn:
                        for article in merged.values():
                            conn.execute(
                                """INSERT INTO articles(pmid,title,authors,journal,pubdate,doi,abstract,source,url)
                                VALUES(:pmid,:title,:authors,:journal,:pubdate,:doi,:abstract,:source,:url)
                                ON CONFLICT(pmid) DO UPDATE SET
                                  title=CASE WHEN excluded.title!='' THEN excluded.title ELSE articles.title END,
                                  authors=CASE WHEN excluded.authors!='' THEN excluded.authors ELSE articles.authors END,
                                  journal=CASE WHEN excluded.journal!='' THEN excluded.journal ELSE articles.journal END,
                                  pubdate=CASE WHEN excluded.pubdate!='' THEN excluded.pubdate ELSE articles.pubdate END,
                                  doi=CASE WHEN excluded.doi!='' THEN excluded.doi ELSE articles.doi END,
                                  abstract=CASE WHEN excluded.abstract!='' THEN excluded.abstract ELSE articles.abstract END,
                                  source=excluded.source, url=excluded.url""",
                                article,
                            )
                if not merged and source_errors:
                    raise RuntimeError("No records retrieved. " + " | ".join(source_errors))
                self.bus.fetched.emit(len(merged))
                if source_errors:
                    self.bus.status.emit(
                        f"Retrieved {len(merged)} records; one source unavailable: " + " | ".join(source_errors)
                    )
            except Exception as exc:
                self.bus.failed.emit(f"Literature fetch failed: {exc}")

        threading.Thread(target=work, daemon=True, name="literature-fetch").start()

    # These three slots must remain methods of MainWindow; the original crash
    # occurred because the EXE's imported class did not expose on_fetched.
    def on_fetched(self, count):
        self.refresh_btn.setEnabled(True)
        self.load_articles()
        self.bus.status.emit(f"Updated. {count} records retrieved; duplicates merged by PMID.")

    def on_failed(self, message):
        self.refresh_btn.setEnabled(True)
        self.analyze_btn.setEnabled(True)
        self.idea_btn.setEnabled(True)
        self.bus.status.emit("Operation failed")
        QMessageBox.warning(self, "NeuroResearch AI", str(message))

    def save_article(self):
        article = self.current_article()
        if not article:
            return
        with connect() as conn:
            conn.execute("INSERT OR IGNORE INTO saved(pmid) VALUES(?)", (article["pmid"],))
        self.load_saved()
        self.bus.status.emit("Article saved to your library.")

    def analyze_article(self):
        article = self.current_article()
        if not article:
            return
        if not article.get("abstract"):
            QMessageBox.information(self, "No abstract", "This record has no abstract. Open the publisher/PubMed full record.")
            return
        self.analyze_btn.setEnabled(False)
        self.bus.status.emit("AI is analyzing the abstract…")
        article_snapshot = dict(article)

        def work():
            try:
                result = analyze(article_snapshot)
                sections = {key: "" for key in (
                    "SUMMARY", "CONCLUSION", "STUDY DESIGN", "STRENGTHS", "LIMITATIONS", "SCREENING VERDICT"
                )}
                current = None
                for line in result.splitlines():
                    key = line.strip().strip("#*: ").upper()
                    match = next((name for name in sections if key.startswith(name)), None)
                    if match:
                        current = match
                    elif current:
                        sections[current] += line + "\n"
                with connect() as conn:
                    conn.execute(
                        """INSERT OR REPLACE INTO analyses
                        (pmid,summary,conclusion,design,strengths,limitations,verdict)
                        VALUES(?,?,?,?,?,?,?)""",
                        (article_snapshot["pmid"], sections["SUMMARY"].strip() or result,
                         sections["CONCLUSION"].strip(), sections["STUDY DESIGN"].strip(),
                         sections["STRENGTHS"].strip(), sections["LIMITATIONS"].strip(),
                         sections["SCREENING VERDICT"].strip()),
                    )
                self.bus.analyzed.emit(article_snapshot["pmid"], result)
            except Exception as exc:
                self.bus.failed.emit(f"AI analysis failed: {exc}")

        threading.Thread(target=work, daemon=True, name="abstract-analysis").start()

    def on_analyzed(self, pmid, result):
        if pmid == "__IDEAS__":
            self.idea_btn.setEnabled(True)
            self.idea_output.setPlainText(result)
            self.bus.status.emit("Idea generation complete.")
            return
        self.analyze_btn.setEnabled(True)
        self.load_articles()
        self.bus.status.emit("Analysis complete.")
        self.detail.setPlainText(result)

    def open_record(self):
        article = self.current_article()
        if article and article.get("url"):
            webbrowser.open(article["url"])

    def make_ideas(self):
        interest = self.interest.text().strip()
        self.idea_btn.setEnabled(False)
        self.idea_output.setPlainText("Generating ideas…")

        def work():
            try:
                with connect() as conn:
                    rows = conn.execute(
                        "SELECT a.* FROM articles a JOIN saved s ON a.pmid=s.pmid ORDER BY s.saved_at DESC LIMIT 12"
                    ).fetchall()
                result = generate_ideas([dict(row) for row in rows], interest)
                self.bus.analyzed.emit("__IDEAS__", result)
            except Exception as exc:
                self.bus.failed.emit(f"Idea generation failed: {exc}")

        threading.Thread(target=work, daemon=True, name="idea-generation").start()

    def closeEvent(self, event):
        self.daily_timer.stop()
        event.accept()


def resource_path(*parts):
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
    return base.joinpath(*parts)


def main():
    init_db()
    app = QApplication.instance() or QApplication(sys.argv)
    app.setApplicationName("NeuroResearch AI")
    app.setStyleSheet(STYLE)
    icon_path = resource_path("assets", "app_icon.ico")
    if icon_path.is_file():
        app.setWindowIcon(QIcon(str(icon_path)))
    if not ensure_license():
        return 0
    window = MainWindow()
    window.show()
    return app.exec()
