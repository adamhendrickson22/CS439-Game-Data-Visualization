# Xander
# File for answering questions about game devs/development such as:
# Where are games developed? What developer opportunities are there? With what tools? Who is working on games?
# Datasets used include:
# Openjobs - open game development jobs from scraping ATS': https://github.com/outscal/OpenJobs
# HuggingFace SteamDB snapshot: https://huggingface.co/datasets/FronkonGames/steam-games-dataset (relevant data organized in studio_games.csv)
# Natural Earth - country outlines: https://www.naturalearthdata.com/downloads/50m-cultural-vectors/50m-admin-0-countries-2/
# Geonames - city coordinates (https://download.geonames.org/export/dump/)

# Every named Steam developer credit can be browsed. OpenJobs adds optional hiring data.
# City pins require a documented headquarters or listed workplace.

# The heatmap uses eight popular Steam game genres and groups the remainder under "Other".
# Its initial columns show the most common reported game tools by studio count.

# Address is kept private by Valve unless explicitly made public - and so you can't identify where games were made through SteamDB

# TODO:
# - Need to justify color scales
# - Need to talk about redundant encoding
# - 
# - Need to continue exploring the possible utility of this solution
# - Need to discuss 

import argparse
import csv
import json
import os
import re
import subprocess
import sys
import unicodedata
from collections import defaultdict
from datetime import date
from html import escape
from pathlib import Path
from shutil import copy2
from tempfile import TemporaryDirectory
from urllib.parse import parse_qs, urlsplit

import geopandas as gpd
import numpy as np
import pandas as pd
from shapely.geometry import Point
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
from matplotlib.figure import Figure
from matplotlib.legend_handler import HandlerTuple
from matplotlib.lines import Line2D
from matplotlib.patches import Patch, Rectangle
from matplotlib.colors import LinearSegmentedColormap, PowerNorm
from PyQt6.QtCore import QSignalBlocker
from PyQt6.QtGui import QCursor, QDesktopServices
from PyQt6.QtWidgets import (QApplication, QCheckBox, QComboBox, QHBoxLayout, QLabel, QLineEdit, QPushButton,
                             QTextBrowser, QToolTip, QVBoxLayout, QWidget)

# Data path for anyone running locally
DATA = Path(__file__).resolve().parent / "developers"

# Top genres
GENRES = ["Action", "Adventure", "RPG", "Strategy", "Simulation", "Casual", "Racing", "Sports"]

# Technologies come from wikidata
def tool_family(tool):
    for prefix, family in [("unreal engine", "Unreal Engine"), ("unity", "Unity"),
                           ("cryengine", "CryEngine"), ("rockstar advanced game engine", "RAGE"),
                           ("rpg maker", "RPG Maker"), ("gamemaker", "GameMaker"),
                           ("id tech", "id Tech")]:
        if tool.casefold().startswith(prefix):
            return family
    return tool

CITY_COLORS = ["#fcfcfa", "#ffd796", "#eea94e", "#d77820", "#9c420c"]
COUNTRY_COLORS = ["#e6eced", "#b8dbe8", "#77b3cf", "#3983a6", "#195977"]
POINT_AREAS = [12, 25, 45, 76, 115]


class Developers(QWidget):
    def __init__(self, parent=None, data_dir=DATA):
        super().__init__(parent)
        self.location = ""
        self.selected_cells = set()
        self.expanded = set()
        self.panel_limit = 25
        self.load_data(data_dir)
        self.build_view()
        self.update_charts()

    def load_data(self, data_dir):
        geography = json.loads((data_dir / "studio_atlas.geojson").read_text(encoding="utf8"))
        self.snapshot_date = geography["sources"]["snapshot_date"]
        self.postings_note = geography["sources"].get("postings_note", f"OpenJobs snapshot, {self.snapshot_date}")
        shapes = gpd.GeoDataFrame.from_features(geography["features"], crs="EPSG:4326")
        shapes = shapes.to_crs("EPSG:8857")  # Equal Earth keeps country areas comparable.
        is_city = shapes.geom_type == "Point"
        self.cities = shapes[is_city].set_index("id")
        self.world = shapes[~is_city & (shapes.country != "AQ")]
        places = self.cities[["name", "country", "studios"]].explode("studios")
        places["label"] = places["name"] + " (" + places.country + ")"
        self.developer_cities = places.groupby("studios").label.agg(list).to_dict()

        # Read IDs as text and preserve empty cells, including missing tool names.
        self.credits = pd.read_csv(data_dir / "studio_games.csv", dtype=str, keep_default_na=False)
        self.credits["reviews"] = self.credits.reviews.astype(int)
        self.credits = self.credits.sort_values(["reviews", "title"], ascending=[False, True], kind="stable")
        self.studios = {row.studio_id: row for row in self.credits.drop_duplicates("studio_id").itertuples()}
        self.games = {row.game_id: row for row in self.credits.drop_duplicates("game_id").itertuples()}
        self.openings = pd.read_csv(data_dir / "openings.csv", dtype=str, keep_default_na=False)
        self.jobs = {row.posting_url: row for row in self.openings.drop_duplicates("posting_url").itertuples()}
        self.tags = self.game_tags()
        counts = self.tags.groupby("tool").studio_id.nunique().sort_values(ascending=False, kind="stable")
        self.tools = [tool for tool in counts.index if tool != "Unreported"]
        present_genres = set(self.tags.genre)
        self.genres = [genre for genre in [*GENRES, "Other"] if genre in present_genres]

    def game_tags(self):
        tags = []
        for game in self.credits.itertuples():
            genres = set(GENRES).intersection(game.genres.split("|")) or {"Other"}
            tools = {tool_family(t) for t in game.game_tools.split("|") if t} or {"Unreported"}
            tools.update(t + " (studio)" for t in game.studio_tools.split("|") if t)
            for genre in genres:
                for tool in tools:
                    tags.append((game.studio_id, game.game_id, genre, tool))
        return pd.DataFrame(tags, columns=["studio_id", "game_id", "genre", "tool"])

    def update_charts(self):
        # Filter the map and table using the heatmap and dropdowns
        local_tags = self.filter_studios()
        self.draw_map()
        self.draw_heatmap(local_tags)
        self.draw_table()
        self.canvas.draw_idle()

    def filter_studios(self):
        self.plotted_cities = self.cities
        openings = self.openings
        scope = self.scope.currentData()
        if self.location.startswith("cc:"):
            country = self.location[3:]
            self.plotted_cities = self.cities[self.cities.country == country]
            in_country = openings.country == country
            if scope != "catalog":
                in_country |= openings.place_type == "worldwide"
            openings = openings[in_country]
        elif self.location == "remote":
            self.plotted_cities = self.cities.iloc[:0]
            openings = openings[openings.place_type.str.startswith("remote_") | (openings.place_type == "worldwide")]
        elif self.location:
            self.plotted_cities = self.cities[self.cities.index == self.location]
            openings = openings[openings.city_id == self.location]

        # Browse studios by workplace and browse job postings by work or remote eligibility.
        if self.location.startswith("cc:"):
            workplaces = set(self.plotted_cities.studios.explode().dropna())
            workplaces.update(openings.loc[openings.place_type == "work_country", "studio_id"])
            if scope == "catalog":
                openings = openings[openings.studio_id.isin(workplaces)]
        elif self.location:
            workplaces = set(self.plotted_cities.studios.explode().dropna())
        else:
            workplaces = set(self.studios)

        if scope not in {"all", "catalog"}:
            openings = openings[openings.level == scope]
        local_studios = set(openings.studio_id)
        if scope == "catalog":
            local_studios.update(workplaces)
        local_tags = self.tags[self.tags.studio_id.isin(local_studios)]
        credits = self.credits[self.credits.studio_id.isin(local_studios)]
        original_count = len(credits)
        if "app_type" in credits:
            credits = credits[credits.app_type != "auxiliary"]
        query = self.search.text().strip()
        if query:
            matching_names = credits.studio_name.str.contains(query, case=False, regex=False)
            matching_titles = credits.title.str.contains(query, case=False, regex=False)
            credits = credits[matching_names | matching_titles]
        # Apply title and app-type filters to the heatmap as well as the details.
        if len(credits) < original_count:
            local_tags = local_tags.merge(credits[["studio_id", "game_id"]], on=["studio_id", "game_id"])

        # OR the clicked cells together, then count each matching game once per studio.
        if self.selected_cells:
            keep = pd.Series(False, index=local_tags.index)
            for genre, tool in self.selected_cells:
                match = local_tags.genre == genre
                if tool:
                    match &= local_tags.tool == tool
                keep |= match
            matches = local_tags.loc[keep, ["studio_id", "game_id"]].drop_duplicates()
            credits = credits.merge(matches, on=["studio_id", "game_id"], sort=False)
        self.visible_games = credits.groupby("studio_id").game_id.agg(list).to_dict()
        self.selected = set(self.visible_games)
        self.visible_openings = openings[openings.studio_id.isin(self.selected)]
        self.local_jobs = set(self.visible_openings.posting_url)
        return local_tags

    def draw_map(self):
        # 
        games_mode = self.metric.currentIndex() == 0
        self.openings_legend.set_visible(not games_mode)
        self.games_legend.set_visible(games_mode)
        scope = self.scope.currentData()
        country = self.location[3:] if self.location.startswith("cc:") else ""
        self.map_ax.clear()
        self.map_ax.set_axis_off()
        cities = self.plotted_cities
        city_jobs = self.visible_openings[self.visible_openings.place_type == "city"]
        jobs_by_city = city_jobs.groupby("city_id").posting_url.agg(set).to_dict()
        self.city_counts = {}
        for city in cities.itertuples():
            jobs = jobs_by_city.get(city.Index, set())
            if scope == "catalog":
                studios = self.selected.intersection(city.studios)
            else:
                studios = {self.jobs[url].studio_id for url in jobs}
            if studios:
                games = {game for studio in studios for game in self.visible_games[studio]}
                self.city_counts[city.Index] = len(games) if games_mode else len(jobs)

        self.country_counts = {}
        if not games_mode:
            remote = self.visible_openings[self.visible_openings.place_type == "remote_country"]
            self.country_counts = remote.groupby("country").posting_url.nunique().to_dict()

        def bucket(count):
            return int(np.searchsorted([1, 5, 25, 100] if games_mode else [1, 2, 5, 15], count, side="right"))
        
        colors = [COUNTRY_COLORS[bucket(self.country_counts.get(cc, 0))] if not country or cc == country
                  else "#f5f6f6" for cc in self.world.country]
        self.world.plot(ax=self.map_ax, color=colors, linewidth=.34, edgecolor="#b4c1c7", aspect="equal")
        self.points = cities.loc[cities.index.isin(self.city_counts)]
        title = self.places.currentText() if self.location else "Studio locations"
        self.map_title.set_text(title)
        bins = [bucket(self.city_counts.get(p, 0)) for p in self.points.index]
        self.map_ax.scatter(self.points.geometry.x, self.points.geometry.y, s=[POINT_AREAS[i] for i in bins],
                            c=[CITY_COLORS[i] for i in bins], edgecolors="#533e30", linewidths=.7, zorder=3)
        if self.location in self.cities.index:
            p = self.cities.at[self.location, "geometry"]
            self.map_ax.scatter([p.x], [p.y], s=105, facecolors="none", edgecolors="#122e40", linewidths=1.8, zorder=4)
        border = self.world[self.world.country == country]
        if country and not border.empty:
            border.boundary.plot(ax=self.map_ax, color="#27475a", linewidth=1)
        west, south, east, north = self.world.total_bounds
        self.map_ax.set_xlim(west * .999, east * 1.01)
        self.map_ax.set_ylim(south - 120000, north + 120000)
        mapped = set(self.points.studios.explode().dropna()) & self.selected
        game_count = len({game for games in self.visible_games.values() for game in games})
        developer_count = len(self.selected)
        developer_label = "developer" if developer_count == 1 else "developers"
        matched, total = len(self.local_jobs), len(self.jobs)
        job_count = f"{matched:,} of {total:,}" if matched != total else f"{total:,}"
        self.result_count.setText(f"{game_count:,} titles · {developer_count:,} {developer_label} · {len(mapped):,} mapped · "
                                  f"{job_count} postings")
        self.result_count.setToolTip("Mapped counts developers with a plotted city in this selection.")

    def draw_heatmap(self, local_tags):
        """Count distinct studios in each genre/tool cell for the selected location and career level."""
        ax = self.heat_ax
        ax.clear()
        counts = local_tags.groupby(["genre", "tool"]).studio_id.nunique().unstack(fill_value=0)
        values = counts.reindex(index=self.genres, columns=self.column_tools, fill_value=0).to_numpy()
        palette = LinearSegmentedColormap.from_list("counts", ["#eff4f3", "#98c7c3", "#388782", "#175557"])
        norm = PowerNorm(.55, vmin=0, vmax=max(1, values.max()))
        ax.imshow(values, cmap=palette, norm=norm, aspect="auto")
        ax.set_xticks([])
        ax.set_yticks(range(len(self.genres)), self.genres, fontsize=9)
        ax.tick_params(length=0, pad=5)
        ax.spines[:].set_visible(False)
        for (row, col), count in np.ndenumerate(values):
            genre, tool = self.genres[row], self.column_tools[col]
            if count:
                color = "white" if norm(count) > .63 else "#153c40"
                ax.text(col, row, str(count), ha="center", va="center", fontsize=9, color=color)
            if (genre, tool) in self.selected_cells or (genre, "") in self.selected_cells:
                border = Rectangle((col - .48, row - .48), .96, .96, fill=False, edgecolor="#223b48", linewidth=1.5)
                ax.add_patch(border)
        ax.set_xticks(np.arange(len(self.column_tools) + 1) - .5, minor=True)
        ax.set_yticks(np.arange(len(self.genres) + 1) - .5, minor=True)
        ax.grid(which="minor", color="white", linewidth=1.2)
        ax.tick_params(which="minor", length=0)

    def game_links(self, studio_id):
        titles = []
        for app in self.visible_games[studio_id][:3]:
            game = self.games[app]
            genre = escape(", ".join(g for g in game.genres.split("|") if g not in {"Free To Play", "Early Access"}))
            tech = escape(game.game_tools.replace("|", ", "))
            details = " · ".join(filter(None, (genre, tech)))
            details_line = f"<br><small>{details}</small>" if details else ""
            titles.append(f'<a href="https://store.steampowered.com/app/{app}/">{escape(game.title)}</a>'
                          f'{details_line}')
        return "<br>".join(titles)

    def draw_table(self):
        elements = []
        ordered = sorted(self.selected, key=lambda sid: self.studios[sid].studio_name.casefold())
        listings = self.visible_openings.drop_duplicates("posting_url").sort_values(
            "role", key=lambda col: col.str.casefold(), kind="stable")
        listings = listings.sort_values("posted_date", key=lambda col: col.str[:10], ascending=False, kind="stable")
        by_studio = listings.groupby("studio_id").posting_url.agg(list)
        for sid in ordered[:self.panel_limit]:
            studio = self.studios[sid]
            links = by_studio.get(sid, [])
            roles = []
            for u in links if sid in self.expanded else links[:3]:
                row = self.jobs[u]
                details = [row.location]
                if row.date_label != "Date unreported":
                    details.append(row.date_label)
                details = " · ".join(filter(None, details))
                line = f'<a href="{escape(row.apply_url or u)}">{escape(row.role)}</a>'
                roles.append(line + (f"<br><small>{escape(details)}</small>" if details else ""))
            if len(links) > 3:
                more = "Show fewer" if sid in self.expanded else f"Show all {len(links)} openings"
                roles.append(f'<a href="studio:{sid}">{more}</a>')
            label = escape(studio.studio_name)
            cities = self.developer_cities.get(sid, [])
            if cities:
                location = ", ".join(cities[:3])
                if len(cities) > 3:
                    location += f" (+{len(cities) - 3})"
                label += f'<br><small title="{escape(", ".join(cities))}">{escape(location)}</small>'
            if studio.website:
                roles.append(f'<a href="{escape(studio.website)}">Website</a>')
            elements.append(f'<tr><td width="23%"><b>{label}</b></td><td width="37%">{self.game_links(sid)}</td>'
                            f'<td width="40%">{"<br>".join(roles)}</td></tr>')
        # TODO: show more studios should NOT jump the user back to the top
        more = ('<p><a href="more:studios">Show more studios</a></p>' if len(ordered) > self.panel_limit else "")
        if not elements:
            self.panel.setPlainText("No studios match this selection.")
            return
        style = "<style>a{color:#17696d;text-decoration:none} td{padding:5px} small{color:#596e7b}</style>"
        headers = "<tr><td>Studio</td><td>Games · genres · tools</td><td>Openings &amp; contact</td></tr>"
        self.panel.setHtml(f'{style}<table width="100%" cellspacing="3">{headers}{"".join(elements)}</table>{more}')

    def build_view(self):
        self.setWindowTitle("Game developer atlas")
        self.resize(1260, 730)
        root = QVBoxLayout(self)
        root.setContentsMargins(18, 12, 18, 10)
        root.addLayout(self.filter_controls())
        catalog_bar = QHBoxLayout()
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search a developer or game, then press Enter")
        self.search.setAccessibleName("Search developers and games")
        self.search.setClearButtonEnabled(True)
        self.search.returnPressed.connect(self.refresh_catalog)
        self.search.textChanged.connect(self.clear_search)
        catalog_bar.addWidget(self.search)
        self.result_count = QLabel()
        self.result_count.setStyleSheet("color: #506777")
        catalog_bar.addWidget(self.result_count)
        root.addLayout(catalog_bar)
        self.fig = Figure(facecolor="white")
        self.canvas = FigureCanvasQTAgg(self.fig)
        self.canvas.setAccessibleName("Studio map and technology by genre heatmap. Use the selectors to filter by keyboard.")
        root.addWidget(self.canvas, 5)
        self.map_ax = self.fig.add_axes([.008, .12, .54, .76])
        self.heat_ax = self.fig.add_axes([.645, .14, .345, .59])
        self.map_title = self.fig.text(.016, .935, "Studio locations", size=13, weight="bold", color="#203747")
        self.fig.text(.615, .935, "Technology × genre", size=13, weight="bold", color="#203747")
        self.fig.text(.615, .877, "Studios per cell · click to filter", size=9, color="#516978")
        self.default_columns = [t for t in self.tools if not t.endswith(" (studio)")][:4] or ["Unreported"]
        self.column_tools = self.default_columns.copy()
        self.column_boxes = []
        for col, tool in enumerate(self.column_tools):
            box = QComboBox(self.canvas)
            box.setAccessibleName(f"Tool in heatmap column {col + 1}")
            box.addItems([*self.tools, "Unreported"])
            box.setCurrentText(tool)
            box.currentTextChanged.connect(lambda value, col=col: self.change_column(col, value))
            self.column_boxes.append(box)
        self.canvas.mpl_connect("draw_event", self.position_column_headers)
        self.canvas.mpl_connect("resize_event", self.position_column_headers)
        self.add_legends()
        self.canvas.mpl_connect("button_press_event", self.click)
        self.canvas.mpl_connect("motion_notify_event", self.hover)
        self.panel = QTextBrowser()
        self.panel.setOpenLinks(False)
        self.panel.anchorClicked.connect(self.follow_link)
        self.panel.setAccessibleName("Studios, most-reviewed games, tools and matching opportunities")
        root.addWidget(self.panel, 3)
        self.note = QLabel(f"Steam developer credits · {self.postings_note} · Wikidata · GeoNames · Natural Earth")
        self.note.setStyleSheet("font-size: 10px; color: #617583")
        self.note.setToolTip("Cities show headquarters and listed workplaces. Steam credits identify studios, not individual offices. "
                             "Country shading counts remote listings. Game credits and company names are matched across datasets. "
                             "GeoNames coordinates licensed CC BY 4.0.")
        root.addWidget(self.note)

    def filter_controls(self):
        bar = QHBoxLayout()
        title = QLabel("Game developer atlas")
        title.setStyleSheet("font-size: 22px; font-weight: 650")
        bar.addWidget(title)
        bar.addStretch()
        self.metric = QComboBox()
        self.metric.setAccessibleName("Map measure")
        self.metric.addItems(["Number of games", "Number of openings"])
        bar.addWidget(self.metric)
        self.scope = QComboBox()
        self.scope.setAccessibleName("Opportunity level or full studio catalog")
        for label, value in [("All studios", "catalog"), ("With openings", "all"), ("With entry-level openings", "Entry-level"),
                             ("With internships & apprenticeships", "Internship / apprenticeship")]:
            self.scope.addItem(label, value)
        bar.addWidget(self.scope)
        self.places = QComboBox()
        self.places.addItem("All locations", "")
        self.places.addItem("Remote openings", "remote")
        for country in self.world.sort_values("name").itertuples():
            if country.country != "-99":
                self.places.addItem(country.name, "cc:" + country.country)
        self.places.insertSeparator(self.places.count())
        for c in self.cities.sort_values(["name", "country", "admin"]).itertuples():
            self.places.addItem(f"{c.name}, {c.admin or c.country} ({c.country})", c.Index)
        self.places.setAccessibleName("Location")
        self.places.setMaximumWidth(245)
        bar.addWidget(self.places)
        self.genres_box = QComboBox()
        self.genres_box.setAccessibleName("Genre")
        self.genres_box.addItems(["All genres", *self.genres])
        self.genres_box.setPlaceholderText("Multiple genres")
        bar.addWidget(self.genres_box)
        reset = QPushButton("Reset")
        reset.clicked.connect(self.reset)
        bar.addWidget(reset)
        self.places.currentIndexChanged.connect(
            lambda: self.apply_selection(self.places.currentData(), self.selected_cells))
        self.metric.currentIndexChanged.connect(self.update_charts)
        self.scope.currentIndexChanged.connect(lambda: self.apply_selection(self.location, self.selected_cells))
        self.genres_box.currentIndexChanged.connect(lambda i: self.apply_selection(
            self.location, {(self.genres_box.itemText(i), "")} if i > 0 else set()))
        return bar

    def add_legends(self):
        circles = [Line2D([], [], marker="o", linestyle="", markerfacecolor=color,
                          markeredgecolor="#533e30", markersize=area ** .5)
                   for color, area in zip(CITY_COLORS, POINT_AREAS)]
        fills = [Patch(facecolor=color, edgecolor="#748c99", linewidth=.5) for color in COUNTRY_COLORS]
        layout = dict(loc="lower left", bbox_to_anchor=(.01, .006), ncols=5, frameon=False, fontsize=8, title_fontsize=8)
        self.openings_legend = self.fig.legend(
            list(zip(circles, fills)), ["0", "1", "2–4", "5–14", "15+"],
            title="Openings · work city (circle) / remote country (fill)",
            handler_map={tuple: HandlerTuple(ndivide=None)}, handlelength=2.2, columnspacing=1.1, **layout)
        self.games_legend = self.fig.legend(
            circles, ["0", "1–4", "5–24", "25–99", "100+"],
            title="Distinct Steam games credited to studios in each city", **layout)

    def refresh_catalog(self):
        self.apply_selection(self.location, self.selected_cells)

    def clear_search(self, text):
        if not text:
            self.refresh_catalog()

    def reset(self):
        self.metric_before_remote = 0
        with QSignalBlocker(self.metric):
            self.metric.setCurrentIndex(0)
        with QSignalBlocker(self.scope):
            self.scope.setCurrentIndex(0)
        self.column_tools = self.default_columns.copy()
        self.apply_selection("", set())

    def position_column_headers(self, event=None):
        bounds = self.heat_ax.get_position()
        width, height = self.canvas.width(), self.canvas.height()
        step = bounds.width * width / len(self.column_boxes)
        for i, box in enumerate(self.column_boxes):
            left = round(bounds.x0 * width + i * step)
            right = round(bounds.x0 * width + (i + 1) * step)
            h = box.sizeHint().height()
            box.setGeometry(left, round((1 - bounds.y1) * height) - h - 3, right - left, h)

    def change_column(self, col, tool):
        old = self.column_tools[col]
        cells = self.selected_cells
        if tool in self.column_tools:
            # Swapping two visible columns keeps the same genre/tool pairs selected.
            self.column_tools[self.column_tools.index(tool)] = old
        else:
            cells = {(g, tool if t == old else t) for g, t in cells}
        self.column_tools[col] = tool
        self.apply_selection(self.location, cells)

    def apply_selection(self, place, cells):
        if place == "remote" and self.location != "remote":
            self.metric_before_remote = self.metric.currentIndex()
            with QSignalBlocker(self.metric):
                self.metric.setCurrentIndex(1)
        elif self.location == "remote" and place != "remote":
            with QSignalBlocker(self.metric):
                self.metric.setCurrentIndex(self.metric_before_remote)
        self.location = place
        self.metric.setEnabled(place != "remote")
        self.panel_limit = 25
        self.selected_cells = cells
        genres = {g for g, _ in cells}
        for box, tool in zip(self.column_boxes, self.column_tools):
            with QSignalBlocker(box):
                box.setCurrentText(tool)
                box.setToolTip(f"{tool} · choose the tool for this column")
        with QSignalBlocker(self.places):
            self.places.setCurrentIndex(self.places.findData(place))
        with QSignalBlocker(self.genres_box):
            index = self.genres_box.findText(next(iter(genres), "All genres"))
            self.genres_box.setCurrentIndex(index if len(genres) <= 1 else -1)
        self.expanded.clear()
        self.update_charts()

    def follow_link(self, url):
        if url.scheme() == "more":
            self.panel_limit += 25
            self.draw_table()
        elif url.scheme() == "studio":
            self.expanded.symmetric_difference_update({url.path()})
            self.draw_table()
        elif url.scheme() in {"http", "https"}:
            QDesktopServices.openUrl(url)

    def hit(self, event):
        """Find the cell, city marker or country under the mouse."""
        if event.inaxes is self.heat_ax:
            row, col = np.floor([event.ydata + .5, event.xdata + .5]).astype(int)
            if 0 <= row < len(self.genres) and 0 <= col < len(self.column_tools):
                return "cell", (self.genres[row], self.column_tools[col])

        if event.inaxes is self.map_ax:
            if not self.points.empty:
                centers = np.column_stack([self.points.geometry.x, self.points.geometry.y])
                pixels = self.map_ax.transData.transform(centers)
                distance = np.hypot(pixels[:, 0] - event.x, pixels[:, 1] - event.y)
                if distance.min() < 6 * self.fig.dpi / 100:
                    return "city", self.points.index[distance.argmin()]

            point = Point(event.xdata, event.ydata)
            countries = self.world.sindex.query(point, predicate="intersects")
            if len(countries):
                country = self.world.iloc[countries[0]]
                if country.country != "-99":
                    return "country", country
        return "", None

    def click(self, event):
        if event.button != 1:
            return
        kind, value = self.hit(event)
        if kind == "cell":
            # A click starts a cell selection or toggles one cell in the current selection.
            cells = {cell for cell in self.selected_cells if all(cell)}
            self.apply_selection(self.location, cells ^ {value})
        elif kind in {"city", "country"}:
            place = value if kind == "city" else "cc:" + value.country
            self.apply_selection("" if place == self.location else place, self.selected_cells)

    def hover(self, event):
        kind, value = self.hit(event)
        if kind == "city":
            # Count games for tooltip
            row = self.cities.loc[value]
            unit = "credited games" if self.metric.currentIndex() == 0 else "work-city openings"
            message = f"{row['name']}, {row.country} · {self.city_counts[value]} {unit}"
        elif kind == "country":
            # Count openings for tooltip
            message = value["name"]
            if self.metric.currentIndex() == 1:
                message += f" · {self.country_counts.get(value.country, 0)} remote openings"
        elif kind == "cell":
            # Show technology/genre in the tooltip
            genre, tool = value
            message = f"{tool} · {genre}"
            if tool.endswith(" (studio)"):
                message += " — tool listed in the studio profile or a job title"
        else:
            QToolTip.hideText()
            return
        QToolTip.showText(QCursor.pos(), message, self.canvas)


def employer_key(name):
    text = unicodedata.normalize("NFKD", name.casefold().strip())
    text = re.sub(r"(?:[\s,.]+(?:llc|inc|ltd|limited|corp|gmbh)\.?)+$", "", text)
    return "".join(char for char in text if char.isalnum())


def board_link(url):
    """Recognize board URLs in the OpenJobs directory and extract their account names."""
    site = urlsplit(url)
    host = site.hostname or ""
    # List of job boards used by OpenJobs
    direct = ("greenhouse.io", "jobs.lever.co", "jobs.eu.lever.co", "jobs.ashbyhq.com",
              "careers.smartrecruiters.com", "jobs.smartrecruiters.com", "apply.workable.com")
    if host.endswith(".greenhouse.io") and site.path.startswith("/embed/"):
        slug = parse_qs(site.query).get("for", [""])[0]
        if re.fullmatch(r"[\w.-]+", slug):
            return "https://job-boards.greenhouse.io/" + slug, slug
        return url, ""
    if host in direct or host.endswith(".greenhouse.io"):
        return url, site.path.strip("/").split("/")[0]
    if host.endswith((".teamtailor.com", ".recruitee.com", ".breezy.hr", ".bamboohr.com", ".personio.de")):
        return url, host.split(".")[0]
    return url, ""


def harvest_openjobs(data_dir, discover=False):
    """Run the stock OpenJobs harvester on the employer boards linked to Steam credits."""
    openjobs = data_dir.parent / "OpenJobs"
    profiles = json.loads((openjobs / "data/companies_v2.json").read_text(encoding="utf8"))
    studios = pd.read_csv(data_dir / "studio_games.csv", usecols=["studio_id", "studio_name"],
                          dtype=str, keep_default_na=False)
    names = defaultdict(set)
    for studio in studios.drop_duplicates("studio_id").itertuples():
        names[employer_key(studio.studio_name)].add(studio.studio_id)
    with (data_dir / "board_owners.csv").open(encoding="utf8") as file:
        reviewed = {row["studio_key"]: row["board_slug"] for row in csv.DictReader(file)}
    probes = defaultdict(list)
    for file in sorted((openjobs / "output").glob("ats-probe-*.csv")):
        with file.open(encoding="utf8") as stream:
            for hit in csv.DictReader(stream):
                if hit["matched_ats"] == "breezy" and re.fullmatch(r"[\w.-]+", hit["slug_tried"]):
                    probes[employer_key(hit["company_name"])].append(f'https://{hit["slug_tried"]}.breezy.hr/')
    boards, missing = {}, {}
    for profile in profiles:
        name = employer_key(profile.get("name") or "")
        # A reviewed board can have a different account name from the Steam developer.
        expected = reviewed.get(name, name if (profile.get("type") or "").casefold() == "gaming" else "")
        if not expected or len(names[name]) != 1:
            continue
        studio = next(iter(names[name]))
        links = (profile.get("ats_links") or []) + (profile.get("list_urls") or []) + probes[name]
        for link in links:
            url, account = board_link(link)
            if account and employer_key(account) == employer_key(expected):
                boards.setdefault(studio, {"name": studio, "display_name": profile["name"], "ats_links": [url]})
        if studio not in boards and name in reviewed:
            missing[studio] = {"name": studio, "display_name": profile["name"], "slug": expected}

    with TemporaryDirectory(prefix="openjobs-atlas-") as folder:
        run = Path(folder)
        for filename in ("adapters", "node_modules"):
            (run / filename).symlink_to(openjobs / filename)
        # Node resolves the main script's symlink by default. Copy it so its output
        # and URL history are isolated from the user's normal OpenJobs runs.
        copy2(openjobs / "harvest.mjs", run / "harvest.mjs")
        (run / "data").mkdir()
        companies_file = run / "data/companies_v2.json"
        if discover and missing:
            boards.update(discover_openjobs_boards(openjobs, run, companies_file, missing))
        companies_file.write_text(json.dumps(list(boards.values())), encoding="utf8")
        (run / "portals.yml").write_text("{}\n", encoding="utf8")
        print(f"Checking {len(boards)} Steam-matched employer boards with OpenJobs.", flush=True)
        result = subprocess.run(["node", str(run / "harvest.mjs"), "--no-filter"], cwd=run, check=True,
                                env={**os.environ, "HARVEST_VERBOSE": "1"}, stderr=subprocess.PIPE, text=True)
        failed = {employer_key(message.split(":", 1)[0].split()[-1])
                  for message in result.stderr.splitlines() if message.startswith("[warn] ") and ":" in message}
        snapshots = list((run / "output").glob("jobs-2*.csv"))
        if not snapshots:
            raise RuntimeError("OpenJobs returned no listings. The existing atlas was preserved.")
        with snapshots[0].open(encoding="utf8", newline="") as file:
            rows = list(csv.DictReader(file))
        for row in rows:
            _, account = board_link(row["detail_url"])
            row["board_complete"] = employer_key(account) not in failed
        return rows, len(boards)


def discover_openjobs_boards(openjobs, run, companies_file, missing):
    """Use the OpenJobs probes for names with a reviewed board account."""
    for script in ("probe-ats.mjs", "merge-probe-hits.mjs"):
        copy2(openjobs / script, run / script)
    companies_file.write_text(json.dumps(list(missing.values())), encoding="utf8")
    subprocess.run(["node", "probe-ats.mjs"], cwd=run, check=True)
    hits = next((run / "output").glob("ats-probe-*.csv"))
    with hits.open(encoding="utf8") as file:
        reader = csv.DictReader(file)
        fields = reader.fieldnames
        confirmed = [row for row in reader if row["company_name"] in missing
                     and row["slug_tried"].casefold() == missing[row["company_name"]]["slug"].casefold()]
    with hits.open("w", encoding="utf8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=fields)
        writer.writeheader()
        writer.writerows(confirmed)
    subprocess.run(["node", "merge-probe-hits.mjs", "--csv", str(hits), "--write"], cwd=run, check=True)
    return {row["name"]: row for row in json.loads(companies_file.read_text(encoding="utf8"))
            if row.get("ats_links")}


DEVELOPMENT_ROLE = re.compile(
    r"\b(artist|animat\w*|designer|programming|programmer|engineer|developer|produc(?:er|tion)|"
    r"director|gameplay|cinematic|qa|qc|tester|rigg\w*|audio|sound|narrative|locali[sz]ation|vfx|"
    r"motion capture|mocap|live[ -]?ops)\b", re.I)
OTHER_ROLE = re.compile(
    r"\b(sales|marketing|recruit\w*|finance|accounting|legal|human resources|talent|payroll|merchandis\w*|"
    r"business development|customer support|community|communications|enterprise|advertising|industrial design\w*|"
    r"speculative|open application|general application|site reliability|corporate IT|IT support|"
    r"information security|security engineer|infrastructure automation)\b", re.I)


def opening_level(role, employment):
    if re.search(r"\b(senior|sr|lead|principal|staff|director|head of|intermediate|mid[ -]level)\b", role, re.I):
        return "Experienced"
    if re.search(r"\b(intern(?:ship)?|apprentice(?:ship)?|co[ -]?op|stagiaire|alternance)\b", role + " " + employment, re.I):
        return "Internship / apprenticeship"
    if re.search(r"\b(junior|jr|entry[ -]level|new grad\w*|recent graduate|associate|débutant)\b", role, re.I):
        return "Entry-level"
    return "Unspecified"


def locations_for(job, places, country_codes):
    """Resolve a listing against known city coordinates and country names."""
    location = job["location"].strip()
    is_remote = job["remote"] == "yes" or bool(re.search(r"\bremote\b", location, re.I))
    found = set()
    for label in re.split(r"[;|\n]|\s+\/\s+", location):
        name = re.sub(r"\b(remote(?:/flexible)?|hybrid|on[ -]?site|flexible)\b", "", label, flags=re.I)
        parts = [part.strip(" ,()–-") for part in re.split(r"[,()]|\s+-\s+", name) if part.strip(" ,()–-")]
        if is_remote and len(parts) == 1 and re.fullmatch(r"worldwide|anywhere(?: in the world)?", parts[0], re.I):
            found.add(("worldwide", "", ""))
            continue
        labels = [employer_key(part) for part in parts]
        city = [entry for name in labels for entry in places.get(name, [])
                if set(labels) - {name} <= entry[2]]
        if len(city) == 1:
            city_id, country, _ = city[0]
            if is_remote:
                found.add(("remote_country", "", country))
            else:
                found.add(("city", city_id, country))
            continue
        for part in parts:
            country = country_codes.get(employer_key(part))
            if country and (len(part) > 2 or part.lower() == part or part.upper() in {"US", "UK", "GB"}):
                found.add(("remote_country" if is_remote else "work_country", "", country))
    return found or {("remote_unknown" if is_remote else "unplaced", "", "")}


def import_openjobs(data_dir, rows, board_count):
    """Update the atlas CSV with OpenJobs results. Keep earlier data for unconfirmed boards."""
    import pycountry

    jobs_file = data_dir / "openings.csv"
    geo_file = data_dir / "studio_atlas.geojson"
    with jobs_file.open(encoding="utf8", newline="") as file:
        reader = csv.DictReader(file)
        fields = list(reader.fieldnames)
        old = list(reader)
    if "checked_on" not in fields:
        fields.append("checked_on")
    dates = date.today()
    checked = dates.isoformat()
    atlas = json.loads(geo_file.read_text(encoding="utf8"))
    codes = {"usa": "US", "uk": "GB", "unitedstatesofamerica": "US", "southkorea": "KR"}
    for country in pycountry.countries:
        for name in (country.alpha_2, country.alpha_3, country.name, getattr(country, "common_name", country.name)):
            codes[employer_key(name)] = country.alpha_2
    country_names = defaultdict(set)
    for name, code in codes.items():
        country_names[code].add(name)
    regions = defaultdict(set)
    for region in pycountry.subdivisions:
        regions[region.country_code, employer_key(region.name)].add(region.code.split("-", 1)[1].lower())
    cities = {f["properties"]["id"]: f["properties"] for f in atlas["features"] if f["geometry"]["type"] == "Point"}
    places = defaultdict(list)
    for city_id, city in cities.items():
        country, admin = city["country"], employer_key(city["admin"])
        match = country_names[country] | {admin} | regions[country, admin]
        places[employer_key(city["name"])].append((city_id, country, match))

    earlier = defaultdict(list)
    for job in old:
        earlier[job["posting_url"]].append(job)
    checked_boards = set()
    latest = {}
    for job in rows:
        studio, url, role = job["company"], job["detail_url"], job["role"]
        if not url.startswith(("https://", "http://")):
            continue
        _, board = board_link(url)
        if board and job.get("board_complete", True):
            checked_boards.add((studio, job["ats"], employer_key(board)))
        previous = earlier.get(url, [])
        if previous:
            studio = previous[0]["studio_id"]
        if not DEVELOPMENT_ROLE.search(role) or OTHER_ROLE.search(role):
            continue
        if studio == "climaxstudios" and " - MPG - " in role or studio == "atari" and "Early Morning Studio" in job["location"]:
            continue
        level = opening_level(role, job["employment_type"])
        if previous and previous[0]["role"] == role and level == "Unspecified":
            level = previous[0]["level"]
        if previous and previous[0]["location"] == job["location"]:
            locations = {(p["place_type"], p["city_id"], p["country"]) for p in previous}
        else:
            locations = locations_for(job, places, codes)
        try:
            posted = f"{date.fromisoformat(job['posted_date'][:10]):%d %b %Y}"
            date_label = ("Updated " if job["ats"] == "greenhouse" else "Listed ") + posted
        except ValueError:
            date_label = f"Checked {dates:%d %b %Y}"
        latest[url] = [dict(studio_id=studio, role=role, level=level, location=job["location"], place_type=kind,
                            city_id=city, country=country, posted_date=job["posted_date"], ats=job["ats"],
                            posting_url=url, apply_url=job["apply_url"], date_label=date_label, checked_on=checked)
                       for kind, city, country in sorted(locations)]
    if not latest:
        raise RuntimeError("No game development listings passed the filter. The existing atlas was preserved.")

    kept = []
    for job in old:
        if job["posting_url"] in latest:
            continue
        _, board = board_link(job["posting_url"])
        if (job["studio_id"], job["ats"], employer_key(board)) not in checked_boards:
            kept.append(job)
    # The map reads city workplace membership from these features.
    for listings in latest.values():
        for job in listings:
            if job["place_type"] == "city":
                city = cities[job["city_id"]]
                members = city["studios"]
                if job["studio_id"] not in members:
                    members.append(job["studio_id"])
                    city.setdefault("workplace_sources", {})[job["studio_id"]] = job["posting_url"]

    earlier_count = len({job["posting_url"] for job in kept})
    atlas["sources"]["snapshot_date"] = dates.strftime("%d %b %Y")
    atlas["sources"]["postings_note"] = (
        f"OpenJobs last checked {dates:%d %b %Y}")
    atlas["sources"]["openjobs_refresh"] = {
        "checked": checked, "boards_routed": board_count, "boards_with_rows": len({row["company"] for row in rows}),
        "refreshed_postings": len(latest), "earlier_postings": earlier_count,
    }
    with TemporaryDirectory(dir=data_dir) as folder:
        saved = Path(folder)
        with (saved / jobs_file.name).open("w", encoding="utf8", newline="") as file:
            writer = csv.DictWriter(file, fieldnames=fields)
            writer.writeheader()
            writer.writerows(kept)
            for listings in latest.values():
                writer.writerows(listings)
        (saved / geo_file.name).write_text(json.dumps(atlas, ensure_ascii=False, separators=(",", ":")), encoding="utf8")
        (saved / geo_file.name).replace(geo_file)
        (saved / jobs_file.name).replace(jobs_file)
    print(f"Updated {len(latest)} listings. Retained {earlier_count} earlier listings from other or unconfirmed boards.")