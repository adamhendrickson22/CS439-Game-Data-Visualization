# Mint
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
import matplotlib.colors as mcolors
from matplotlib.patches import Patch
from matplotlib.widgets import RectangleSelector
from matplotlib.figure import Figure
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg, NavigationToolbar2QT
from PyQt6.QtWidgets import (QWidget, QLabel, QComboBox, QPushButton, QCheckBox, QDialog, QVBoxLayout,
                             QTableWidget, QTableWidgetItem, QSizePolicy, QSlider, QMessageBox, QApplication)
from PyQt6.QtCore import Qt

MIN_AGE_DAYS = 365 # games younger than this haven't had time to build an audience
MIN_COHORT = 20 # release-year cohorts smaller than this are hidden in trend charts
MIN_ARCH_GAMES = 10 # archetypes with fewer games than this are hidden

F2P, PAID, PAID_IAP = "Free-to-Play", "Paid", "Paid + In-App Purchases"
GROUP_ORDER = [PAID, F2P, PAID_IAP]
GROUP_COLOR_IDX = {PAID: 0, F2P: 1, PAID_IAP: 2} # index into the matplotlib color cycle

ARCHETYPES = [
    "F2P Competitive Action",
    "F2P Live-service (gacha-like)",
    "Other Free-to-Play",
    "Free (non-F2P)",
    "Cozy / Casual Indie",
    "Indie Action",
    "Premium Single-player",
    "Paid Multiplayer",
    "Other Paid",
]
VIEWS = ["F2P vs Paid Dashboard", "Archetype Dashboard"]
CHARTS = ["Distribution", "Cumulative (ECDF)", "Trend by release year"]
PATTERN_METRICS = ["Recent hours per day", "Heavy-player skew (mean / median)", "Recent share of lifetime hours"]
BAR_METRICS = ["Median lifetime hours", "Median rating (%)", "% still played (games 1yr+ old)",
               "Recent share of lifetime hours (%)", "Median price ($)", "Number of games"]
PRICE_BANDS = ["All prices", "Free", "Under $10", "$10-20", "Over $20"]

ABOUT = {
    VIEWS[0]: ("Free-to-Play = $0 with the Free To Play genre. Free demos/tools without that genre are excluded.\n\n"
               "Top-left: lifetime playtime per owner. Top-right: a play-pattern proxy. Steam does NOT publish "
               "per-session data, so true session length can't be measured. The proxies come from the 2-week "
               "playtime stats: recent hours per day (a ceiling on typical daily play, not a session), how far the "
               "average sits above the median (a few heavy players dominate), and the share of a game's lifetime "
               "hours played recently.\n\n"
               "Bottom: every dot is a game (marker size = estimated owners). Click a dot or a group's curve to "
               "select; Ctrl/Shift-click adds to the selection; Box select drags a rectangle. Selected games are "
               "overlaid in black on the top charts. Click a legend entry to mute a group. Double-click or use "
               "'See more info' for details on the selection."),
    VIEWS[1]: ("Archetypes come from store tags and price only (not playtime or ratings).\n"
               "- F2P Competitive Action: free + F2P + Action + PvP\n"
               "- F2P Live-service (gacha-like): free + F2P + in-app purchases + RPG/Strategy/Sim/Casual/Adventure\n"
               "- Cozy / Casual Indie: paid + Indie + Casual/Sim/Adventure, no Action/PvP/violence\n"
               "- Premium Single-player: paid, non-indie, single-player, $20+\n\n"
               "Top-left: each bubble is an archetype's median game (area = number of games). Top-right: a metric "
               "of your choice per archetype. Bottom: every game. Click a bubble, bar or dot to select (archetypes "
               "select all of their games); the black X on the map marks the median of your selection."),
}


class Playtime:
    def __init__(self, data: pd.DataFrame, fig, parent=None):
        self.data, self.fig = data, fig
        self.canvas = fig.canvas
        self.axs = []
        self.selected, self.muted = set(), set()
        self.selector = None
        self.dialog = None
        self.scatter, self.scatter_ax = None, None
        self.plot_df = pd.DataFrame()
        self.cur = pd.DataFrame()
        self.overlays, self.overlay_fn = [], None
        self.panel_hit, self.tips, self.legend_map = {}, {}, {}
        self.colors = {}

        self.df = self.prepare(data)
        genre_counts = self.df["genres"].explode().value_counts()
        self.top_genres = [g for g in genre_counts.index[:16] if g != "Free To Play"]


        self.controls = QWidget(parent)
        self.controls.setMinimumWidth(220)
        self.controls.setMaximumWidth(270)
        self.controls.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Maximum)
        layout = QVBoxLayout(self.controls)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(8)

        heading = QLabel("Visualization Controls")
        heading.setStyleSheet("font-size: 14px; font-weight: bold;")
        layout.addWidget(heading)

        self.view_dropdown = QComboBox()
        self.view_dropdown.addItems(VIEWS)
        self.stat = QComboBox()
        self.stat.addItems(["average", "median"])
        self.genre = QComboBox()
        self.genre.addItems(["All"] + self.top_genres)
        self.price_band = QComboBox()
        self.price_band.addItems(PRICE_BANDS)
        self.chart = QComboBox()
        self.chart.addItems(CHARTS)
        self.pattern = QComboBox()
        self.pattern.addItems(PATTERN_METRICS)
        self.bar_metric = QComboBox()
        self.bar_metric.addItems(BAR_METRICS)

        self.rows = {}
        for key, label, widget in [("view", "View", self.view_dropdown), ("stat", "Playtime stat", self.stat),
                                   ("genre", "Genre", self.genre), ("price", "Price band", self.price_band),
                                   ("chart", "Chart (top panels)", self.chart),
                                   ("pattern", "Play-pattern proxy (no session data)", self.pattern),
                                   ("bar", "Archetype bar metric", self.bar_metric)]:
            row = QWidget()
            row_layout = QVBoxLayout(row)
            row_layout.setContentsMargins(0, 0, 0, 0)
            row_layout.setSpacing(2)
            row_layout.addWidget(QLabel(label))
            row_layout.addWidget(widget)
            layout.addWidget(row)
            self.rows[key] = row

        self.split_paid = QCheckBox("Split paid by in-app purchases")
        layout.addWidget(self.split_paid)
        self.log = QCheckBox("Log X")
        self.log.setChecked(True)
        layout.addWidget(self.log)

        self.min_reviews = QSlider(Qt.Orientation.Horizontal)
        self.min_reviews.setRange(1, 2000)
        self.min_reviews.setSingleStep(10)
        self.min_reviews.setPageStep(100)
        self.min_reviews.setValue(100)
        self.min_reviews.setTracking(False)
        self.review_label = QLabel("Minimum reviews: 100")
        layout.addWidget(self.review_label)
        layout.addWidget(self.min_reviews)

        self.max_games = QSlider(Qt.Orientation.Horizontal)
        self.max_games.setRange(100, 5000)
        self.max_games.setSingleStep(100)
        self.max_games.setPageStep(500)
        self.max_games.setValue(1500)
        self.max_games.setTracking(False)
        self.games_label = QLabel("Games plotted: 1,500")
        layout.addWidget(self.games_label)
        layout.addWidget(self.max_games)

        layout.addSpacing(6)
        self.box = QCheckBox("Box select")
        layout.addWidget(self.box)
        reset = QPushButton("Reset selection")
        layout.addWidget(reset)
        self.more_info = QPushButton("See more info")
        self.more_info.hide()
        layout.addWidget(self.more_info)
        about = QPushButton("About these charts")
        layout.addWidget(about)
        layout.addStretch(1)

        self.view_dropdown.currentIndexChanged.connect(self.on_view_changed)
        for combo in [self.stat, self.genre, self.price_band, self.chart, self.pattern, self.bar_metric]:
            combo.currentIndexChanged.connect(self.draw)
        self.split_paid.toggled.connect(self.draw)
        self.log.toggled.connect(self.draw)
        self.min_reviews.sliderMoved.connect(lambda v: self.review_label.setText(f"Minimum reviews: {v:,}"))
        self.min_reviews.valueChanged.connect(self.on_slider)
        self.max_games.sliderMoved.connect(lambda v: self.games_label.setText(f"Games plotted: {v:,}"))
        self.max_games.valueChanged.connect(self.on_slider)
        self.box.toggled.connect(self.toggle_box)
        reset.clicked.connect(self.reset_selection)
        self.more_info.clicked.connect(self.open_selection_dialog)
        about.clicked.connect(self.show_about)

        self.cids = [self.canvas.mpl_connect('motion_notify_event', self.hover),
                     self.canvas.mpl_connect('button_press_event', self.click),
                     self.canvas.mpl_connect('pick_event', self.pick)]
        self.update_row_visibility()
        self.initial_overview()

    def prepare(self, data):
        cols = ["appID", "name", "release_date", "estimated_owners", "price", "dlc_count", "positive", "negative",
                "genres", "categories",
                "average_playtime_forever", "average_playtime_2weeks",
                "median_playtime_forever", "median_playtime_2weeks"]
        df = data[cols].copy()
        df["release_date"] = pd.to_datetime(df["release_date"], errors="coerce")
        df = df.dropna(subset=["name", "release_date"]).reset_index(drop=True)
        df["year"] = df["release_date"].dt.year

        for stat in ["average", "median"]:
            for window in ["forever", "2weeks"]:
                df[f"{stat}_hrs_{window}"] = df[f"{stat}_playtime_{window}"].astype(float) / 60.0

        df["price"] = df["price"].astype(float)
        df["n_reviews"] = df["positive"] + df["negative"]
        df["rating"] = np.where(df["n_reviews"] > 0, df["positive"] / df["n_reviews"].where(df["n_reviews"] > 0, 1) * 100.0, np.nan)

        owners = df["estimated_owners"].astype(str).str.split("-", expand=True).apply(pd.to_numeric, errors="coerce")
        df["owners_mid"] = owners.mean(axis=1).fillna(0)

        df["genres_str"] = df["genres"].apply(lambda xs: "|" + "|".join(xs) + "|" if xs is not None else "||")
        cats = df["categories"].apply(lambda xs: "|" + "|".join(xs) + "|" if xs is not None else "||")
        gs = df["genres_str"]
        has = lambda s, t: s.str.contains(f"|{t}|", regex=False)

        free = df["price"] == 0
        paid = ~free
        f2p = has(gs, "Free To Play")
        iap = has(cats, "In-App Purchases")
        df["is_f2p"] = free & f2p
        df["has_iap"] = iap

        action, indie = has(gs, "Action"), has(gs, "Indie")
        pvp = has(cats, "PvP") | has(cats, "Online PvP")
        multi = pvp | has(cats, "Multi-player") | has(cats, "Co-op") | has(cats, "Online Co-op") | has(cats, "MMO")
        single = has(cats, "Single-player")
        violent = has(gs, "Violent") | has(gs, "Gore")
        cozy_genre = has(gs, "Casual") | has(gs, "Simulation") | has(gs, "Adventure")
        rpgish = has(gs, "RPG") | has(gs, "Strategy") | cozy_genre
        df["archetype"] = np.select(
            [free & f2p & action & pvp,
             free & f2p & iap & rpgish,
             free & f2p,
             free,
             paid & indie & cozy_genre & ~action & ~pvp & ~violent,
             paid & indie & action,
             paid & ~indie & single & (df["price"] >= 20),
             paid & multi],
            ARCHETYPES[:8], default=ARCHETYPES[8])

        df["age_days"] = (df["release_date"].max() - df["release_date"]).dt.days
        df["still_played"] = df["average_playtime_2weeks"] > 0
        df["recent_share"] = (df["average_hrs_2weeks"] / df["average_hrs_forever"].where(df["average_hrs_forever"] > 0)).clip(0, 1)
        return df

    def filtered(self, min_reviews):
        d = self.df
        return d[(d["n_reviews"] >= max(min_reviews, 1)) & (d["average_playtime_forever"] > 0)]

    def apply_filters(self, df, genre="All", price_band="All prices"):
        if genre != "All":
            df = df[df["genres_str"].str.contains(f"|{genre}|", regex=False)]
        if price_band == "Free":
            df = df[df["price"] == 0]
        elif price_band == "Under $10":
            df = df[(df["price"] > 0) & (df["price"] < 10)]
        elif price_band == "$10-20":
            df = df[(df["price"] >= 10) & (df["price"] < 20)]
        elif price_band == "Over $20":
            df = df[df["price"] >= 20]
        return df

    def assign_groups(self, df, split_paid):
        g = pd.Series(np.nan, index=df.index, dtype=object)
        paid = df["price"] > 0
        g[df["is_f2p"]] = F2P
        if split_paid:
            g[paid & ~df["has_iap"]] = PAID
            g[paid & df["has_iap"]] = PAID_IAP
        else:
            g[paid] = PAID
        return g

    def partial_spearman(self, df, x, y, controls):
        if len(df) < 30:
            return float("nan")
        r = df[[x, y] + controls].rank()
        C = np.column_stack([np.ones(len(r))] + [r[c].to_numpy() for c in controls])
        def resid(v):
            b, *_ = np.linalg.lstsq(C, v, rcond=None)
            return v - C @ b
        return float(np.corrcoef(resid(r[x].to_numpy()), resid(r[y].to_numpy()))[0, 1])

    def metric_values(self, df, metric, stat):
        d = df.copy()
        if metric == "Lifetime hours":
            d["v"] = d[f"{stat}_hrs_forever"]
            d = d[d["v"] > 0]
            return d, f"{stat} lifetime playtime per owner (hours)", True, "h"
        if metric == "Recent hours per day":
            d["v"] = d[f"{stat}_hrs_2weeks"] / 14.0
            d = d[d["v"] > 0]
            return d, f"{stat} recent hours per owner per day", True, "h/day"
        if metric == "Heavy-player skew (mean / median)":
            d = d[d["median_hrs_forever"] > 0]
            d["v"] = d["average_hrs_forever"] / d["median_hrs_forever"]
            return d, "average / median lifetime playtime (higher = few players dominate)", True, "x"
        d = d[(d["age_days"] >= MIN_AGE_DAYS) & (d["recent_share"] > 0)]
        d["v"] = d["recent_share"] * 100.0
        return d, "% of lifetime hours played in the last 2 weeks", False, "%"

    def update_row_visibility(self):
        f2p = self.view_dropdown.currentIndex() == 0
        for key in ["chart", "pattern"]:
            self.rows[key].setVisible(f2p)
        self.split_paid.setVisible(f2p)
        self.rows["bar"].setVisible(not f2p)

    def on_view_changed(self, *_):
        self.muted.clear()
        self.update_row_visibility()
        self.initial_overview()

    def on_slider(self, *_):
        self.review_label.setText(f"Minimum reviews: {self.min_reviews.value():,}")
        self.games_label.setText(f"Games plotted: {self.max_games.value():,}")
        self.initial_overview()

    def show_about(self):
        QMessageBox.information(self.controls, "About these charts", ABOUT[self.view_dropdown.currentText()])

    def toggle_box(self, enabled):
        if self.selector is not None:
            self.selector.set_active(enabled)

    def reset_selection(self):
        self.selected.clear()
        self.muted.clear()
        self.highlight()

    def initial_overview(self, *_):
        self.draw()

    def draw(self, *_):
        if self.selector is not None:
            self.selector.set_active(False)
            self.selector.disconnect_events()
            self.selector = None
        self.fig.clear()
        self.fig.set_layout_engine('constrained')
        gs = self.fig.add_gridspec(3, 2, height_ratios=[1.2, .18, 1])
        ax_tl, ax_tr = self.fig.add_subplot(gs[0, 0]), self.fig.add_subplot(gs[0, 1])
        legend_ax = self.fig.add_subplot(gs[1, :])
        legend_ax.axis('off')
        self.scatter_ax = self.fig.add_subplot(gs[2, :])
        self.axs = [ax_tl, ax_tr]
        self.panel_hit, self.tips, self.legend_map, self.overlays, self.overlay_fn = {}, {}, {}, [], None
        self.scatter = None
        self.plot_df = pd.DataFrame()

        f2p_view = self.view_dropdown.currentIndex() == 0
        stat = self.stat.currentText()
        df = self.filtered(self.min_reviews.value())
        df = self.apply_filters(df, self.genre.currentText(), self.price_band.currentText())
        df = df[df[f"{stat}_hrs_forever"] > 0].dropna(subset=["rating"]).copy()
        df["x"] = df[f"{stat}_hrs_forever"]
        df["y"] = df["rating"]
        df["group"] = self.assign_groups(df, self.split_paid.isChecked())
        if f2p_view:
            df = df.dropna(subset=["group"])
        self.cur = df

        for ax in [*self.axs, self.scatter_ax]:
            tip = ax.annotate('', xy=(0, 0), xytext=(10, 12), textcoords='offset points',
                              bbox=dict(boxstyle='round', fc='white', alpha=.95), fontsize=8, zorder=20)
            tip.set_visible(False)
            tip.set_in_layout(False)
            self.tips[ax] = tip

        if len(df) == 0:
            for ax in [*self.axs, self.scatter_ax]:
                ax.text(.5, .5, 'No games match these filters', transform=ax.transAxes, ha='center')
            self.fig.suptitle(self.view_dropdown.currentText())
            self.highlight()
            return

        if f2p_view:
            cats = [g for g in GROUP_ORDER if (df["group"] == g).any()]
            pal = self.palette()
            self.colors = {g: pal[GROUP_COLOR_IDX[g]] for g in GROUP_ORDER}
            cat_col = "group"
            self.draw_f2p(ax_tl, ax_tr, df, stat, cats)
        else:
            cats = [a for a in ARCHETYPES if (df["archetype"] == a).any()]
            self.colors = self.category_colors(ARCHETYPES)
            cat_col = "archetype"
            self.draw_archetypes(ax_tl, ax_tr, df, stat)

        legend = legend_ax.legend(handles=[Patch(color=self.colors[c], label=c) for c in cats], loc='center',
                                  ncol=3 if f2p_view else 5, fontsize=8, frameon=False)
        for p, t, c in zip(legend.get_patches(), legend.get_texts(), cats):
            for artist in (p, t):
                artist.set_picker(True)
                self.legend_map[artist] = c

        self.draw_scatter(df, stat, cat_col)
        self.selector = RectangleSelector(self.scatter_ax, self.select_rectangle, button=[1], minspanx=5, minspany=5,
                                          spancoords='pixels', useblit=False)
        self.toggle_box(self.box.isChecked())
        self.fig.suptitle(self.view_dropdown.currentText())
        self.highlight()

    def palette(self):
        return [mcolors.to_hex(c) for c in plt.rcParams["axes.prop_cycle"].by_key()["color"]]

    def category_colors(self, categories):
        pal = self.palette()
        return {c: pal[i % len(pal)] for i, c in enumerate(categories)}

    # F2P vs Paid panels 
    def group_panel(self, ax, d, title, xlabel, log_x, unit, chart, hover_name):
        groups = [g for g in GROUP_ORDER if (d["group"] == g).sum() > 0]
        if not groups:
            ax.text(.5, .5, 'No games for this metric', transform=ax.transAxes, ha='center')
            ax.set_title(title)
            return None
        stats = {}
        for g in groups:
            v = d.loc[d["group"] == g, "v"]
            stats[g] = dict(n=len(v), median=v.median(), mean=v.mean(), q1=v.quantile(0.25), q3=v.quantile(0.75))

        lo, hi = np.percentile(d["v"], [0.5, 99.5])
        hi = max(hi, lo * 1.01 + 1e-9)
        if log_x:
            lo = max(lo, 1e-4)
            edges = np.logspace(np.log10(lo), np.log10(hi), 31)
        else:
            edges = np.linspace(0.0, hi, 31)

        artists = {g: [] for g in groups}
        for g in groups:
            sub = d[d["group"] == g]
            v = np.sort(sub["v"].to_numpy())
            c = self.colors[g]
            if chart == "Distribution":
                counts, _ = np.histogram(v, bins=edges)
                main = ax.stairs(counts / len(v), edges, fill=True, alpha=0.4, color=c, edgecolor=c, linewidth=1.5)
                artists[g].append((main, 0.4))
            elif chart == "Cumulative (ECDF)":
                main, = ax.step(v, np.arange(1, len(v) + 1) / len(v), where="post", color=c, linewidth=2)
                artists[g].append((main, 1.0))
            else:
                med = sub.groupby("year")["v"].median()
                cnt = sub.groupby("year").size()
                med = med[(cnt[med.index] >= MIN_COHORT) & (med.index >= 2010)]
                main, = ax.plot(med.index, med.values, marker="o", linewidth=2, color=c)
                artists[g].append((main, 1.0))
            if chart != "Trend by release year":
                vline = ax.axvline(stats[g]["median"], color=c, linestyle="--", linewidth=1.5)
                artists[g].append((vline, 1.0))

        if chart == "Trend by release year":
            ax.set_xlabel("Release year (cohort)")
            ax.set_ylabel(xlabel)
            ax.set_yscale("log" if log_x else "linear")
        else:
            ax.set_xlabel(xlabel)
            ax.set_ylabel("share of games per bin" if chart == "Distribution" else "share of games at or below x")
            ax.set_xscale("log" if log_x else "linear")
            ax.set_xlim(edges[0], edges[-1])
        ax.set_title(title + ("" if chart == "Trend by release year" else "  (dashed = median)"), fontsize=10)
        ax.grid(alpha=.2)

        panel = dict(ax=ax, d=d, groups=groups, stats=stats, artists=artists, edges=edges, chart=chart, unit=unit, name=hover_name)

        def hit(event):
            for g in reversed(groups):
                if artists[g][0][0].contains(event)[0]:
                    s = stats[g]
                    text = "\n".join([g, f"Games: {s['n']:,}", f"Median: {s['median']:.2f} {unit}", f"Mean: {s['mean']:.2f} {unit}",
                                      f"Middle 50%: {s['q1']:.2f} - {s['q3']:.2f} {unit}", "Click to select these games"])
                    return ("group", g, (event.xdata, event.ydata), text)
            return None
        self.panel_hit[ax] = hit
        return panel

    def panel_overlay(self, p):
        ax, d = p["ax"], p["d"]
        sel = d.loc[d.index.isin(self.selected), "v"].to_numpy()
        if len(sel) == 0 or p["chart"] == "Trend by release year":
            return []
        arts = []
        if p["chart"] == "Distribution":
            counts, _ = np.histogram(sel, bins=p["edges"])
            arts.append(ax.stairs(counts / len(sel), p["edges"], color="black", linewidth=2, fill=False, zorder=8))
        else:
            arts.append(ax.step(np.sort(sel), np.arange(1, len(sel) + 1) / len(sel), where="post", color="black", linewidth=2, zorder=8)[0])
        arts.append(ax.axvline(float(np.median(sel)), color="black", linestyle=":", linewidth=1.5, zorder=8))
        arts.append(ax.text(.98, .95, f"black = {len(sel):,} selected", transform=ax.transAxes, ha="right", va="top", fontsize=8,
                            bbox=dict(boxstyle="round", fc="white", alpha=.9)))
        return arts

    def draw_f2p(self, ax_tl, ax_tr, df, stat, cats):
        chart = self.chart.currentText()
        d1, l1, log1, u1 = self.metric_values(df, "Lifetime hours", stat)
        d2, l2, log2, u2 = self.metric_values(df, self.pattern.currentText(), stat)
        panels = [p for p in [
            self.group_panel(ax_tl, d1, "Lifetime playtime", l1, log1, u1, chart, "lifetime"),
            self.group_panel(ax_tr, d2, self.pattern.currentText(), l2, log2, u2, chart, "pattern")] if p is not None]

        def overlay():
            arts = []
            for p in panels:
                for g in p["groups"]:
                    for artist, base in p["artists"][g]:
                        artist.set_alpha(base * (0.15 if g in self.muted else 1.0))
                arts += self.panel_overlay(p)
            return arts
        self.overlay_fn = overlay

    def archetype_stats(self, df):
        rows = []
        for a in ARCHETYPES:
            sub = df[df["archetype"] == a]
            if len(sub) < MIN_ARCH_GAMES:
                continue
            old = sub[sub["age_days"] >= MIN_AGE_DAYS]
            rows.append(dict(name=a, n=len(sub), x=sub["x"].median(), y=sub["y"].median(),
                             rho=sub["x"].corr(sub["y"], method="spearman") if len(sub) > 2 else np.nan,
                             price=sub["price"].median(),
                             active=old["still_played"].mean() * 100 if len(old) else np.nan,
                             share=old["recent_share"].mean() * 100 if len(old) else np.nan))
        return pd.DataFrame(rows)

    def draw_archetypes(self, ax_map, ax_bar, df, stat):
        res = self.archetype_stats(df)
        if res.empty:
            for ax in (ax_map, ax_bar):
                ax.text(.5, .5, 'No archetype has enough games', transform=ax.transAxes, ha='center')
            return
        names = res["name"].tolist()
        point_colors = np.array([self.colors[n] for n in names])

        sizes = 50 + 10 * np.sqrt(res["n"].to_numpy() / res["n"].max())
        bubbles = ax_map.scatter(res["x"], res["y"], s=sizes, c=point_colors, edgecolor="black", zorder=3)
        for _, r in res.iterrows():
            ax_map.annotate(r["name"], (r["x"], r["y"]), xytext=(6, 8), textcoords="offset points", fontsize=7, zorder=4)
        if self.log.isChecked():
            ax_map.set_xscale("log")
        ax_map.set_xlabel(f"{stat} lifetime playtime (hours), median game")
        ax_map.set_ylabel("positive review share (%), median game")
        ax_map.set_title("Archetype map (bubble area = number of games)", fontsize=10)
        ax_map.grid(alpha=.2)

        def map_hit(event):
            found, info = bubbles.contains(event)
            if found and len(info["ind"]):
                r = res.iloc[int(info["ind"][0])]
                text = "\n".join([r["name"], f"Games: {int(r['n']):,}", f"Median {stat} playtime: {r['x']:.1f} h",
                                  f"Median rating: {r['y']:.0f}%", f"Playtime-rating rho: {r['rho']:.2f}",
                                  f"Median price: ${r['price']:.2f}", f"Still played (2 wks, 1yr+ old): {r['active']:.0f}%",
                                  "Click to select these games"])
                return ("archetype", r["name"], (event.xdata, event.ydata), text)
            return None
        self.panel_hit[ax_map] = map_hit

        metric = self.bar_metric.currentText()
        col = {"Median lifetime hours": "x", "Median rating (%)": "y", "% still played (games 1yr+ old)": "active",
               "Recent share of lifetime hours (%)": "share", "Median price ($)": "price", "Number of games": "n"}[metric]
        bar_df = res.dropna(subset=[col]).sort_values(col, ascending=False).reset_index(drop=True)
        bars = ax_bar.barh(np.arange(len(bar_df)), bar_df[col], color=[self.colors[n] for n in bar_df["name"]],
                           edgecolor="black", height=.75)
        for i, v in enumerate(bar_df[col]):
            ax_bar.text(v, i, f" {v:,.1f}", va="center", ha="left", fontsize=7)
        ax_bar.set_yticks(np.arange(len(bar_df)), bar_df["name"], fontsize=8)
        ax_bar.invert_yaxis()
        ax_bar.margins(x=0.15)
        ax_bar.set_xlabel(metric)
        ax_bar.set_title(f"{metric} by archetype", fontsize=10)
        ax_bar.grid(axis="x", alpha=.2)

        def bar_hit(event):
            for bar, (_, r) in zip(bars, bar_df.iterrows()):
                if bar.contains(event)[0]:
                    text = "\n".join([r["name"], f"{metric}: {r[col]:,.2f}", f"Games: {int(r['n']):,}", "Click to select these games"])
                    return ("archetype", r["name"], (event.xdata, event.ydata), text)
            return None
        self.panel_hit[ax_bar] = bar_hit

        def overlay():
            sel = df[df.index.isin(self.selected)]
            sel_arch = set(sel["archetype"])
            rgba = mcolors.to_rgba_array(point_colors).copy()
            for i, n in enumerate(names):
                if n in self.muted:
                    rgba[i, 3] = 0.08
                elif sel_arch and n not in sel_arch:
                    rgba[i, 3] = 0.2
                else:
                    rgba[i, 3] = 0.95
            bubbles.set_facecolors(rgba)
            bubbles.set_edgecolors([(0, 0, 0, a) for a in rgba[:, 3]])
            for bar, n in zip(bars, bar_df["name"]):
                bar.set_alpha(0.08 if n in self.muted else (0.2 if sel_arch and n not in sel_arch else 1.0))
            arts = []
            if len(sel):
                arts.append(ax_map.scatter([sel["x"].median()], [sel["y"].median()], marker="X", s=170, c="black", zorder=9))
                arts.append(ax_map.annotate(f"selection ({len(sel):,})", (sel["x"].median(), sel["y"].median()), xytext=(8, -14),
                                            textcoords="offset points", fontsize=8, fontweight="bold", zorder=9))
            return arts
        self.overlay_fn = overlay

    #
    def draw_scatter(self, df, stat, cat_col):
        ax = self.scatter_ax
        self.plot_df = df.sample(min(self.max_games.value(), len(df)), random_state=0)
        pdf = self.plot_df
        self.point_colors = mcolors.to_rgba_array(pdf[cat_col].map(self.colors).to_numpy())
        self.point_cats = pdf[cat_col].to_numpy()
        sizes = 12 + 16 * np.log10(pdf["owners_mid"].to_numpy() + 1.0)
        self.scatter = ax.scatter(pdf["x"], pdf["y"], s=sizes, c=self.point_colors, edgecolor="black", linewidth=.3)

        if len(df) >= 30:
            bins = pd.qcut(df["x"], q=min(10, max(2, len(df) // 30)), duplicates="drop")
            grp = df.groupby(bins, observed=True)
            ax.plot(grp["x"].median().to_numpy(), grp["y"].median().to_numpy(), color="black", linewidth=2, linestyle="--", zorder=5)

        if self.log.isChecked():
            ax.set_xscale("log")
        ax.set_ylim(max(0, float(df["y"].min()) - 2), min(100, float(df["y"].max()) + 2))
        ax.set_xlabel(f"{stat} lifetime playtime (hours)" if cat_col == "group" else f"{stat} lifetime playtime (hours), individual games")
        ax.set_ylabel("positive review share (%)")
        controls = ["price", "n_reviews"]
        rho = self.partial_spearman(df, "x", "y", controls)
        ax.set_title(f"Every game (area = estimated owners). Partial Spearman ρ (controlling for price, reviews) = {rho:.2f}" if not np.isnan(rho) else "Every game", fontsize=10)
        ax.grid(alpha=.2)

        def scatter_hit(event):
            if self.scatter is not None:
                found, info = self.scatter.contains(event)
                if found and len(info["ind"]):
                    idx = info["ind"][0]
                    row = self.plot_df.iloc[idx]
                    text = "\n".join([str(row["name"]), f"Released: {row['release_date'].strftime('%Y-%m-%d')}",
                                      f"Price: ${row['price']:.2f}", f"Rating: {row['rating']:.0f}% ({row['n_reviews']:,} reviews)",
                                      f"Lifetime playtime: {row['x']:.1f} h", f"Estimated owners: {row['owners_mid']:,.0f}",
                                      "Click to select, Shift/Ctrl-click to add"])
                    return ("scatter", row.name, (event.xdata, event.ydata), text)
            return None
        self.panel_hit[ax] = scatter_hit

    def hover(self, event):
        if event.inaxes is None or event.inaxes not in self.tips:
            return
        ax = event.inaxes
        tip = self.tips[ax]
        tip.set_visible(False)
        if ax in self.panel_hit and self.panel_hit[ax] is not None:
            hit = self.panel_hit[ax](event)
            if hit is not None:
                _, _, xy, text = hit
                tip.xy = xy
                tip.set_text(text)
                tip.set_visible(True)
                self.canvas.draw_idle()
                return
        self.canvas.draw_idle()

    def click(self, event):
        if event.inaxes is None or event.button != 1:
            return
        ax = event.inaxes
        if ax in self.panel_hit and self.panel_hit[ax] is not None:
            hit = self.panel_hit[ax](event)
            if hit is not None:
                kind, val, _, _ = hit
                modifiers = QApplication.keyboardModifiers()
                additive = bool(modifiers & Qt.KeyboardModifier.ShiftModifier or modifiers & Qt.KeyboardModifier.ControlModifier)
                if not additive:
                    self.selected.clear()

                if kind == "group":
                    sub = self.cur[self.cur["group"] == val]
                    if additive and self.selected.issuperset(sub.index):
                        self.selected.difference_update(sub.index)
                    else:
                        self.selected.update(sub.index)
                elif kind == "archetype":
                    sub = self.cur[self.cur["archetype"] == val]
                    if additive and self.selected.issuperset(sub.index):
                        self.selected.difference_update(sub.index)
                    else:
                        self.selected.update(sub.index)
                elif kind == "scatter":
                    if val in self.selected:
                        self.selected.remove(val)
                    else:
                        self.selected.add(val)
                self.highlight()

    def pick(self, event):
        artist = event.artist
        if artist in self.legend_map:
            c = self.legend_map[artist]
            if c in self.muted:
                self.muted.remove(c)
            else:
                self.muted.add(c)
            self.highlight()

    def select_rectangle(self, epress, erelease):
        if epress.inaxes != self.scatter_ax or erelease.inaxes != self.scatter_ax:
            return
        x1, y1 = epress.xdata, epress.ydata
        x2, y2 = erelease.xdata, erelease.ydata
        xmin, xmax = sorted([x1, x2])
        ymin, ymax = sorted([y1, y2])
        pdf = self.plot_df
        mask = (pdf["x"] >= xmin) & (pdf["x"] <= xmax) & (pdf["y"] >= ymin) & (pdf["y"] <= ymax)
        matched = pdf.index[mask]
        modifiers = QApplication.keyboardModifiers()
        additive = bool(modifiers & Qt.KeyboardModifier.ShiftModifier or modifiers & Qt.KeyboardModifier.ControlModifier)
        if not additive:
            self.selected.clear()
        self.selected.update(matched)
        self.highlight()

    def highlight(self):
        if self.overlay_fn is not None:
            overlays = self.overlay_fn()
        else:
            overlays = []
        if self.scatter is not None:
            pdf = self.plot_df
            colors = self.point_colors.copy()
            if self.view_dropdown.currentIndex() == 0:
                for i, (_, r) in enumerate(pdf.iterrows()):
                    g = r["group"]
                    if g in self.muted:
                        colors[i, 3] = 0.08
                    elif self.selected and r.name not in self.selected:
                        colors[i, 3] = 0.15
                    else:
                        colors[i, 3] = 0.9
            else:
                sel_arch = set(self.cur.loc[self.cur.index.isin(self.selected), "archetype"])
                for i, cat in enumerate(self.point_cats):
                    if cat in self.muted:
                        colors[i, 3] = 0.08
                    elif sel_arch and cat not in sel_arch:
                        colors[i, 3] = 0.15
                    else:
                        colors[i, 3] = 0.95
            self.scatter.set_facecolors(colors)
            self.scatter.set_edgecolors([(0, 0, 0, c[3]) for c in colors])
        
        if self.scatter_ax is not None:
            for o in self.overlays:
                try:
                    o.remove()
                except:
                    pass
            self.overlays = []
            if self.selected and self.scatter is not None:
                sel_df = self.plot_df[self.plot_df.index.isin(self.selected)]
                if len(sel_df) > 0:
                    sizes = 16 * np.log10(sel_df["owners_mid"].to_numpy() + 1.0) * 1.5
                    sc_sel = self.scatter_ax.scatter(sel_df["x"], sel_df["y"], s=sizes, facecolor="none", edgecolor="black", linewidth=1.5, zorder=10)
                    self.overlays.append(sc_sel)
        self.canvas.draw_idle()

    def open_selection_dialog(self):
        pass