# Xander
# Who is working on games? A map, heatmap and table of studios

# Data was preprocessed into 3 files to make it easy to work with:
# Studio_games.csv: Steam game/developer/tools from HuggingFace SteamDB snapshot
# Studio_atlas.csv: Lat Long for cities from Natural Earth and GeoNames
# Openings.csv: Job listings with studio ID and career level from OpenJobs

import json
import sys
from html import escape
from pathlib import Path

import geopandas as gpd
import pandas as pd
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
from matplotlib.figure import Figure
from matplotlib.patches import Rectangle
from PyQt6.QtGui import QCursor, QDesktopServices
from PyQt6.QtWidgets import (
    QApplication, QComboBox, QHBoxLayout, QLabel, QLineEdit, QPushButton,
    QTextBrowser, QToolTip, QVBoxLayout, QWidget,
)
from shapely.geometry import Point


DATA = Path(__file__).resolve().parent / "developers"
GENRES = ["Action", "Adventure", "RPG", "Strategy", "Simulation", "Casual", "Racing", "Sports"]
AREA_PER_GAME = 5  # Matplotlib scatter measures marker size in square points.
PAGE_SIZE = 25


def tool_family(tool):
    """Group engine versions so Unreal Engine 4 and 5 share a column."""
    if tool.startswith("Rockstar Advanced Game Engine"):
        return "RAGE"
    for family in ["Unreal Engine", "Unity", "CryEngine", "RPG Maker", "GameMaker", "id Tech"]:
        if tool.casefold().startswith(family.casefold()):
            return family
    return tool


def game_tags(credits):
    """Make one row per genre/tool pair on a credit, for counting and filtering."""
    rows = []
    for game in credits.itertuples():
        genres = set(GENRES).intersection(game.genres.split("|"))
        tools = {tool_family(tool) for tool in game.game_tools.split("|") if tool}
        if not tools:
            tools.add("Unreported")
        for tool in game.studio_tools.split("|"):
            if tool:
                tools.add(tool + " (studio)")
        for genre in genres or {"Other"}:
            for tool in tools:
                rows.append((game.Index, game.studio_id, genre, tool))
    return pd.DataFrame(rows, columns=["credit", "studio_id", "genre", "tool"])


def link(url, label):
    # For linking table
    return f'<a href="{escape(url)}">{escape(label)}</a>'


def detail_line(text, *details):
    # Tooltip single line utility
    description = " - ".join(filter(None, details))
    if description:
        return text + "<br><small>" + escape(description) + "</small>"
    return text


class Developers(QWidget):
    def __init__(self, parent=None, data_dir=DATA):
        super().__init__(parent)
        self.city_parent = ""
        self.city_press = None
        self.selected_cells = set()
        self.selected_studio = None
        self.table_limit = PAGE_SIZE
        self.expanded_jobs = set()
        self.expanded_games = set()
        self.load_data(data_dir)
        self.build_window()
        self.draw_views()

    def load_data(self, folder):
        atlas = json.loads((folder / "studio_atlas.geojson").read_text(encoding="utf-8"))
        self.postings_note = atlas["sources"]["postings_note"]
        shapes = gpd.GeoDataFrame.from_features(atlas["features"])
        # Both layers already use longitude and latitude, like the HW3 airport map.
        is_city = shapes.geometry.type == "Point"
        self.countries = shapes[~is_city & (shapes.country != "AQ")]
        self.cities = shapes[is_city].set_index("id").sort_values(["name", "country"])
        self.workplaces = self.cities[["name", "country", "studios"]].explode("studios")
        self.workplaces = self.workplaces.rename(columns={"studios": "studio_id"})

        credits = pd.read_csv(folder / "studio_games.csv", dtype=str, keep_default_na=False)
        credits = credits[credits.app_type != "auxiliary"].copy()
        credits["reviews"] = credits.reviews.astype(int)
        self.credits = credits.sort_values(["reviews", "title"], ascending=[False, True])
        self.tags = game_tags(self.credits)
        counts = self.tags.groupby("tool").studio_id.nunique().sort_values(ascending=False)
        self.tools = list(counts.index)
        game_tools = [t for t in self.tools if t != "Unreported" and not t.endswith(" (studio)")]
        self.default_tools = game_tools[:4] or ["Unreported"]
        self.openings = pd.read_csv(folder / "openings.csv", dtype=str, keep_default_na=False)
        self.openings = self.openings.sort_values("posted_date", ascending=False)

    def build_window(self):
        self.resize(1200, 740)
        page = QVBoxLayout(self)
        controls = QHBoxLayout()
        self.search = QLineEdit()
        self.search.setPlaceholderText("Find a studio or game - press Enter")
        self.search.setClearButtonEnabled(True)
        controls.addWidget(self.search, 1)

        self.place = QComboBox()
        self.place.addItem("All locations", "")
        self.place.addItem("Remote openings", "remote")
        for country in self.countries.sort_values("name").itertuples():
            if country.country != "-99":
                self.place.addItem(country.name, country.country)
        self.place.insertSeparator(self.place.count())
        for city in self.cities.itertuples():
            parts = [city.name, city.admin, city.country]
            self.place.addItem(", ".join(filter(None, parts)), city.Index)
        self.place.setMaximumWidth(260)
        controls.addWidget(self.place)

        self.scope = QComboBox()
        self.scope.addItems([
            "All studios", "With openings", "Entry-level", "Internship / apprenticeship",
        ])
        controls.addWidget(self.scope)
        reset = QPushButton("Reset")
        controls.addWidget(reset)
        page.addLayout(controls)

        charts = QHBoxLayout()
        map_panel = QVBoxLayout()
        map_figure = Figure(layout="constrained")
        self.map_ax = map_figure.subplots()
        map_panel.addWidget(FigureCanvasQTAgg(map_figure))
        charts.addLayout(map_panel, 3)

        heat_panel = QVBoxLayout()
        heat_figure = Figure()
        heat_canvas = FigureCanvasQTAgg(heat_figure)
        heat_figure.suptitle("Technology × genre - click to filter", fontweight="bold")
        self.heat_ax = heat_figure.subplots()
        self.tool_boxes = []
        self.columns = self.default_tools.copy()
        for tool in self.default_tools:
            box = QComboBox(heat_canvas)
            box.addItems(self.tools)
            box.setMinimumContentsLength(6)
            box.setSizeAdjustPolicy(
                QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon
            )
            box.setCurrentText(tool)
            box.setAccessibleName(f"Tool for column {len(self.tool_boxes) + 1}")
            self.tool_boxes.append(box)
            box.activated.connect(self.change_tool)
        heat_figure.subplots_adjust(left=0.18, right=0.99, top=0.76)
        heat_canvas.mpl_connect("draw_event", self.position_tool_headers)
        heat_panel.addWidget(heat_canvas)
        charts.addLayout(heat_panel, 2)
        page.addLayout(charts, 3)

        self.summary = QLabel()
        page.addWidget(self.summary)
        self.table = QTextBrowser()
        self.table.setOpenLinks(False)
        self.table.anchorClicked.connect(self.table_click)
        page.addWidget(self.table, 2)
        page.addWidget(QLabel("Last jobs update: Dec 5th, 2026"))

        self.map_click_id = map_figure.canvas.mpl_connect("button_press_event", self.map_click)
        self.map_hover_id = map_figure.canvas.mpl_connect("motion_notify_event", self.map_hover)
        self.heat_click_id = heat_figure.canvas.mpl_connect("button_press_event", self.heatmap_click)
        for box in [self.place, self.scope]:
            box.activated.connect(self.draw_views)
        self.search.returnPressed.connect(self.draw_views)
        self.search.textChanged.connect(self.search_changed)
        reset.clicked.connect(self.reset)

    def disconnect(self):
        # Disconnect events when switching to another visualization
        self.map_ax.figure.canvas.mpl_disconnect(self.map_click_id)
        self.map_ax.figure.canvas.mpl_disconnect(self.map_hover_id)
        self.heat_ax.figure.canvas.mpl_disconnect(self.heat_click_id)

    def city_postings(self, jobs, offices):
        # Handle remote jobs differently - remote jobs should be linked to the country rather than particular cities
        local = jobs[jobs.place_type == "city"].rename(columns={"city_id": "id"})
        remote = jobs[jobs.place_type.isin(["remote_country", "worldwide"])]
        remote = offices.reset_index().merge(remote, on="studio_id", suffixes=("_office", ""))
        eligible = (remote.country_office == remote.country) | (remote.place_type == "worldwide")
        columns = ["id", "studio_id", "posting_url", "place_type"]
        return pd.concat([local[columns], remote.loc[eligible, columns]])

    def filter_data(self):
        place = self.place.currentData()
        jobs = self.openings
        offices = self.workplaces
        if place == "remote":
            remote = jobs.place_type.str.startswith("remote") | (jobs.place_type == "worldwide")
            jobs = jobs[remote]
        elif place in self.cities.index:
            offices = offices.loc[[place]]
            local = (jobs.place_type == "city") & (jobs.city_id == place)
            country = self.cities.at[place, "country"]
            remote = (jobs.place_type == "remote_country") & (jobs.country == country)
            eligible = remote | (jobs.place_type == "worldwide")
            local |= eligible & jobs.studio_id.isin(offices.studio_id)
            jobs = jobs[local]
        elif place:
            offices = offices[offices.country == place]
            eligible = jobs.country == place
            if self.scope.currentText() != "All studios":
                eligible |= jobs.place_type == "worldwide"
            jobs = jobs[eligible]

        credits = self.credits
        scope = self.scope.currentText()
        if scope in ["Entry-level", "Internship / apprenticeship"]:
            jobs = jobs[jobs.level == scope]
        if scope != "All studios" or place == "remote":
            credits = credits[credits.studio_id.isin(jobs.studio_id)]
            offices = self.city_postings(jobs, offices).drop_duplicates(["id", "studio_id"])
            offices = offices.set_index("id")
        elif place:
            local_studios = set(offices.studio_id)
            # Some workplaces have a known country but no city to plot.
            country_jobs = jobs[jobs.place_type == "work_country"]
            local_studios.update(country_jobs.studio_id)
            credits = credits[credits.studio_id.isin(local_studios)]
        if self.selected_studio:
            credits = credits[credits.studio_id == self.selected_studio]
        query = self.search.text().strip()
        if query:
            studio = credits.studio_name.str.contains(query, case=False, regex=False)
            title = credits.title.str.contains(query, case=False, regex=False)
            credits = credits[studio | title]

        tags = self.tags[self.tags.credit.isin(credits.index)]
        # Keep all local cells visible so the user can add another pair to the brush.
        if self.selected_cells:
            matches = set()
            for genre, tool in self.selected_cells:
                pair = (tags.genre == genre) & (tags.tool == tool)
                matches.update(tags.loc[pair, "credit"])
            credits = credits[credits.index.isin(matches)]
        jobs = jobs[jobs.studio_id.isin(credits.studio_id)]
        return credits, tags, offices, jobs

    def draw_views(self):
        credits, tags, offices, jobs = self.filter_data()
        self.draw_map(credits, offices, jobs)
        self.draw_heatmap(tags)
        self.table_credits = credits

        # Can be some duplicate postings - drop them
        self.table_jobs = jobs.drop_duplicates(["studio_id", "posting_url"])
        self.table_limit = PAGE_SIZE
        self.expanded_jobs.clear()
        self.expanded_games.clear()
        self.draw_table()
        summary = (
            f"Games {credits.game_id.nunique():,} - Studios {credits.studio_id.nunique():,} - "
            f"Mapped cities {len(self.points):,} - Saved openings {jobs.posting_url.nunique():,}"
        )
        if self.selected_studio:
            summary = self.selected_studio_name + " - " + summary
        self.summary.setText(summary)

    def draw_map(self, credits, offices, jobs):
        ax = self.map_ax
        ax.clear()
        self.countries.plot(ax=ax, color="whitesmoke", edgecolor="silver", linewidth=0.5)
        place = self.place.currentData()
        country_code = self.cities.at[place, "country"] if place in self.cities.index else place
        country = self.countries[self.countries.country == country_code]
        if not country.empty:
            country.boundary.plot(ax=ax, color="dimgray", linewidth=1)
        # A game with two credited studios in the same city counts only once there.
        local = offices.reset_index().merge(credits[["studio_id", "game_id"]], on="studio_id")
        counts = local.groupby("id").game_id.nunique().rename("games")
        self.points = self.cities.join(counts, how="inner")
        city_jobs = jobs[jobs.place_type == "city"]
        openings = city_jobs.groupby("city_id").posting_url.nunique()
        self.points["openings"] = self.points.index.map(openings).fillna(0).astype(int)
        linked = self.city_postings(jobs, self.workplaces)
        remote = linked[linked.place_type != "city"].groupby("id").posting_url.nunique()
        self.points["remote"] = self.points.index.map(remote).fillna(0).astype(int)
        shades = ["#CBD5E1", "#E6AB02", "#5E3C99"]
        self.points["tier"] = pd.cut(self.points.openings, [-1, 0, 4, float("inf")], labels=False)
        # Later markers sit on top: hiring tier first, then smaller circles within each tier.
        self.points = self.points.sort_values(["tier", "games"], ascending=[True, False])
        colors = [shades[tier] for tier in self.points.tier]
        self.markers = ax.scatter(
            self.points.geometry.x, self.points.geometry.y,
            s=AREA_PER_GAME * self.points.games, color=colors, alpha=0.7,
            edgecolors="#37434b", linewidths=0.5, picker=4,
        )
        for count in [1, 10, 50]:
            ax.scatter([], [], s=AREA_PER_GAME * count, color="gray", label=str(count))
        sizes = ax.legend(title="Credited games", ncols=3, frameon=False, fontsize=8,
                          loc="upper right", bbox_to_anchor=(0.49, 0))
        ax.add_artist(sizes)
        swatches = []
        for shade in shades:
            swatches.append(ax.scatter([], [], s=30, color=shade, alpha=0.7))
        ax.legend(swatches, ["0", "1–4", "5+"], title="Local openings", ncols=3,
                  frameon=False, fontsize=8, loc="upper left", bbox_to_anchor=(0.51, 0))
        ax.set_axis_off()
        if not country.empty:
            # Fit the mainland and every known studio city, including island offices.
            parts = country.geometry.explode()
            mainland = max(parts, key=lambda polygon: polygon.area)
            bounds = self.cities[self.cities.country == country_code].geometry
            west, south, east, north = mainland.bounds
            if not bounds.empty:
                left, bottom, right, top = bounds.total_bounds
                west, south = min(west, left), min(south, bottom)
                east, north = max(east, right), max(north, top)
            padding = max(east - west, north - south) * 0.06
            ax.set_xlim(west - padding, east + padding)
            ax.set_ylim(south - padding, north + padding)
        ax.set_title("Games & Openings - Click to Filter", fontweight="bold", loc="center")
        ax.figure.canvas.draw_idle()

    def position_tool_headers(self, event):
        bounds = self.heat_ax.get_position()
        canvas = event.canvas
        width = bounds.width * canvas.width() / len(self.tool_boxes)
        top = (1 - bounds.y1) * canvas.height()
        for column, box in enumerate(self.tool_boxes):
            left = bounds.x0 * canvas.width() + column * width
            height = box.sizeHint().height()
            box.setGeometry(round(left), round(top) - height, round(width), height)

    def draw_heatmap(self, tags):
        ax = self.heat_ax
        ax.clear()
        genres = GENRES + ["Other"]
        tools = self.columns
        counts = tags.groupby(["genre", "tool"]).studio_id.nunique().unstack(fill_value=0)
        counts = counts.reindex(index=genres, columns=tools, fill_value=0)
        maximum = max(1, counts.to_numpy().max())
        ax.imshow(counts, cmap="Blues", vmin=0, vmax=maximum, aspect="auto")
        ax.set_yticks(range(len(genres)), genres)
        ax.set_xticks([])
        ax.tick_params(length=0, labelsize=8)
        for row, genre in enumerate(genres):
            for col, tool in enumerate(tools):
                count = counts.iloc[row, col]
                if count:
                    ink = "white" if count > maximum * 0.6 else "black"
                    ax.text(col, row, str(count), ha="center", va="center", color=ink)
                if (genre, tool) in self.selected_cells:
                    outline = Rectangle((col - 0.5, row - 0.5), 1, 1, fill=False, linewidth=2)
                    ax.add_patch(outline)
        ax.figure.canvas.draw_idle()

    def draw_table(self):
        # Studios are limited to the top 3 most-reviewed games to keep it clean 
        studios = self.table_credits.drop_duplicates("studio_id").copy()
        jobs = self.table_jobs.groupby("studio_id").posting_url.nunique()
        games = self.table_credits.groupby("studio_id").game_id.nunique()
        studios["openings"] = studios.studio_id.map(jobs).fillna(0)
        studios["games"] = studios.studio_id.map(games)
        studios["name_order"] = studios.studio_name.str.casefold()
        studios = studios.sort_values(["openings", "games", "name_order"],
                                     ascending=[False, False, True])
        if studios.empty:
            self.table.setPlainText("No studios match these filters.")
            return
        rows = ["<tr><th>Studio</th><th>Most-reviewed games</th>"
                "<th>Development Openings and URLs</th></tr>"]
        page = studios.head(self.table_limit)
        games = self.table_credits[self.table_credits.studio_id.isin(page.studio_id)]
        for studio in page.itertuples():
            sid = studio.studio_id
            name = link("studio:" + sid, studio.studio_name)
            cities = self.workplaces[self.workplaces.studio_id == sid]
            places = cities.name + " (" + cities.country + ")"
            name = detail_line(name, ", ".join(places))
            titles = []
            studio_games = games[games.studio_id == sid].drop_duplicates("game_id")
            shown_games = studio_games if sid in self.expanded_games else studio_games.head(3)
            for game in shown_games.itertuples():
                url = "https://store.steampowered.com/app/" + game.game_id + "/"
                labels = game.genres.split("|")
                genres = [g for g in labels if g not in ["Early Access", "Free To Play"]]
                tools = game.game_tools.replace("|", ", ")
                titles.append(detail_line(link(url, game.title), ", ".join(genres), tools))
            if len(studio_games) > 3:
                label = f"Show all {len(studio_games)} matching games"
                if sid in self.expanded_games:
                    label = "Show fewer games"
                titles.append(link("games:" + sid, label))
            jobs = self.table_jobs[self.table_jobs.studio_id == sid]
            shown = jobs if sid in self.expanded_jobs else jobs.head(3)
            roles = []
            for job in shown.itertuples():
                date = job.date_label if job.date_label != "Date unreported" else ""
                opening = link(job.apply_url or job.posting_url, job.role)
                location = job.location
                if job.place_type == "remote_country" and "remote" not in location.lower():
                    location = "Remote - " + location
                roles.append(detail_line(opening, location, date))
            if len(jobs) > 3:
                label = f"Show all {len(jobs)} openings"
                if sid in self.expanded_jobs:
                    label = "Show fewer"
                roles.append(link("jobs:" + sid, label))
            if studio.website:
                roles.append(link(studio.website, "Website"))
            rows.append(
                f'<tr><td width="23%">{name}</td>'
                f'<td width="37%">{"<br>".join(titles)}</td><td>{"<br>".join(roles)}</td></tr>'
            )
        html = '<table width="100%" cellspacing="6">' + "".join(rows) + "</table>"
        if len(studios) > self.table_limit:
            html += link("more:studios", "Show more studios")
        self.table.setHtml(html)

    def city_at(self, event):
        hit, details = self.markers.contains(event)
        if hit:
            # For overlapping circles, choose the center nearest the pointer.
            cities = self.points.iloc[details["ind"]]
            dx = cities.geometry.x - event.xdata
            dy = cities.geometry.y - event.ydata
            distance = dx ** 2 + dy ** 2
            return cities.loc[distance.idxmin()]
        return None

    def map_hover(self, event):
        if event.inaxes == self.map_ax:
            city = self.city_at(event)
            if city is not None:
                tip = f"{city['name']}, {city.country} - {city.games} credited games"
                tip += f" - {city.openings} local openings"
                if city.remote:
                    tip += f" - {city.remote} eligible remote openings"
                QToolTip.showText(QCursor.pos(), tip)
                return
        QToolTip.hideText()

    def map_click(self, event):
        # Qt sends the first press before the double-click. The first press can
        # redraw the map, so use the original city even if it moved on screen.
        if event.button == 1 and event.dblclick and self.city_press is not None:
            city_id, was_selected = self.city_press
            self.city_press = None
            if was_selected and self.place.currentData() == city_id:
                self.place.setCurrentIndex(self.place.findData(self.city_parent))
                self.draw_views()
            return
        self.city_press = None
        if event.inaxes != self.map_ax or event.button != 1:
            return
        city = self.city_at(event)
        if city is not None:
            place = city.name  # The row index is the city's GeoNames ID.
            current = self.place.currentData()
            self.city_press = (place, current == place)
            if current != place:
                self.city_parent = current if current not in self.cities.index else city.country
            elif event.dblclick:
                place = self.city_parent
        else:
            point = Point(event.xdata, event.ydata)
            country = self.countries[self.countries.geometry.covers(point)]
            if country.empty:
                return
            place = country.iloc[0].country
            current = self.place.currentData()
            if current in self.cities.index:
                current = self.cities.at[current, "country"]
            if place == current:
                place = ""
        index = self.place.findData(place)
        if index >= 0:
            self.place.setCurrentIndex(index)
            self.draw_views()

    def heatmap_click(self, event):
        if event.inaxes != self.heat_ax or event.button != 1:
            return
        row = int(event.ydata + 0.5)
        col = int(event.xdata + 0.5)
        genres = GENRES + ["Other"]
        if row < len(genres) and col < len(self.tool_boxes):
            cell = (genres[row], self.columns[col])
            if cell in self.selected_cells:
                self.selected_cells.remove(cell)
            else:
                self.selected_cells.add(cell)
            self.draw_views()

    def change_tool(self):
        box = self.sender()
        column = self.tool_boxes.index(box)
        tool = box.currentText()
        if tool in self.columns:
            other = self.columns.index(tool)
            self.tool_boxes[other].setCurrentText(self.columns[column])
        self.columns = [box.currentText() for box in self.tool_boxes]
        # Keep only brushes that still have a visible column.
        self.selected_cells = {cell for cell in self.selected_cells if cell[1] in self.columns}
        self.draw_views()

    def table_click(self, url):
        if url.scheme() == "studio":
            studio = url.path()
            row = self.table_credits[self.table_credits.studio_id == studio].iloc[0]
            self.selected_studio_name = row.studio_name
            self.selected_studio = None if self.selected_studio == studio else studio
            self.draw_views()
        elif url.scheme() in ["more", "jobs", "games"]:
            scroll = self.table.verticalScrollBar().value()
            if url.scheme() == "more":
                self.table_limit += PAGE_SIZE
            elif url.scheme() == "games":
                self.expanded_games.symmetric_difference_update([url.path()])
            else:
                self.expanded_jobs.symmetric_difference_update([url.path()])
            self.draw_table()
            self.table.verticalScrollBar().setValue(scroll)
        elif url.scheme() in ["http", "https"]:
            QDesktopServices.openUrl(url)

    def search_changed(self, text):
        if not text:
            self.draw_views()

    def reset(self):
        self.selected_cells.clear()
        self.selected_studio = None
        for box in [self.place, self.scope]:
            box.setCurrentIndex(0)
        for box, tool in zip(self.tool_boxes, self.default_tools):
            box.setCurrentText(tool)
        self.columns = self.default_tools.copy()
        self.search.clear()
        self.draw_views()


if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = Developers()
    window.show()
    sys.exit(app.exec())
