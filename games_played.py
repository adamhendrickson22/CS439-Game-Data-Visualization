# Adam
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import matplotlib.colors as mcolors
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QComboBox, QCheckBox, QHBoxLayout, QVBoxLayout, QLabel, QWidget, QFrame, QSlider, QScrollArea

class GamesPlayed:
    def __init__(self, data: pd.DataFrame, fig, parent=None):
        self.data = data
        self.fig = fig
        self.axs = None

        print(self.data.columns)

        self.controls = QWidget(parent)
        self.controls_layout = QVBoxLayout(self.controls)
        self.controls_layout.setAlignment(Qt.AlignmentFlag.AlignTop)

        self.dropdown_layout = QHBoxLayout()
        self.view_dropdown = QComboBox(self.controls)
        self.view_dropdown.addItems(["Number of Games", "User Engagement", "User Playtime"])
        self.view_dropdown.currentTextChanged.connect(self.on_view_changed)
        self.dropdown_layout.addWidget(QLabel("Views"))
        self.dropdown_layout.addWidget(self.view_dropdown)
        self.controls_layout.addLayout(self.dropdown_layout)

        self.scroll_area = QScrollArea(self.controls)
        self.scroll_area.setWidgetResizable(True)
        self.scroll_area.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

        self.scroll_content = QWidget()
        self.view_controls_layout = QVBoxLayout(self.scroll_content)
        self.view_controls_layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.view_controls_layout.setContentsMargins(0, 0, 4, 0)

        self.scroll_area.setWidget(self.scroll_content)
        self.controls_layout.addWidget(self.scroll_area)

        self.initial_overview()

        # colorbar and original axs layout for restoration
        self.cbar = None
        self.orig_subplotspec = self.axs.get_subplotspec()
        self.orig_pos = self.axs.get_position()
    
    def clear_cbar(self):
        if self.cbar is not None:
            self.cbar.remove()
            self.cbar = None

        self.axs.set_subplotspec(self.orig_subplotspec)
        self.axs.set_position(self.orig_pos)

    def position_annotation(self, annot, event, dx=12, dy=12):
        bbox = self.axs.get_window_extent()
        on_right_half = event.x > (bbox.x0 + bbox.width * 0.5)

        if on_right_half:
            annot.xytext = (-abs(dx), dy)
            annot.set_ha("right")
        else:
            annot.xytext = (abs(dx), dy)
            annot.set_ha("left")
        annot.xy = (event.xdata, event.ydata)

    def clear_view_controls(self):
        while (self.view_controls_layout.count() > 0):
            item = self.view_controls_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.setParent(None)
                widget.deleteLater()

    def on_view_changed(self, option):
        print("Changed to:", option)
        self.clear_view_controls()
        self.clear_cbar()
        self.axs.clear()

        if (option == "Number of Games"):
            self.categorical_relevancy(n=5, column="categories", include_other=True, normalize=True)
        elif (option == "User Engagement"):
            self.user_engagement(max_games=250, x_metric="estimated_owners", group_col="genres", selected_group="All", log_x=True, log_y=True)
        elif (option == "User Playtime"):
            self.playtime_relevancy(n=15, metric="average", window="forever", log_scale=False, sort_by="peak_ccu")

        self.fig.canvas.draw()

    def initial_overview(self):
        print("games_played")
        self.axs = self.fig.add_subplot()
        self.categorical_relevancy(n=5, column="categories", normalize=True, include_other=True)

    def playtime_relevancy(self, n, metric, window, log_scale, sort_by):
        MAX_N_GAMES = 25

        # different playtime variants based on the dataset
        playtime_cols = {
            ("average", "forever"): "average_playtime_forever",
            ("average", "2weeks"): "average_playtime_2weeks",
            ("median", "forever"): "median_playtime_forever",
            ("median", "2weeks"): "median_playtime_2weeks",
        }

        # different metrics to sort by
        sort_map = {
            "peak_ccu": "peak_ccu",
            "playtime": "playtime",
            "positive": "positive",
            "recommendations": "recommendations",
        }

        def get_target_col(m, w):
            return playtime_cols.get((m, w), "average_playtime_forever")

        def rebuild_view(m, w, top_n, use_log, sort_key):
            capped_n = max(1, min(top_n, MAX_N_GAMES))
            self.axs.clear()
            self.clear_view_controls()
            self.playtime_relevancy(capped_n, m, w, use_log, sort_key)
            self.fig.canvas.draw()

        def on_metric_changed(val):
            rebuild_view(val, window, n, log_scale, sort_by)

        def on_window_changed(val):
            rebuild_view(metric, val, n, log_scale, sort_by)

        def on_sort_changed(val):
            rebuild_view(metric, window, n, log_scale, val)

        def on_n_changed(val):
            rebuild_view(metric, window, val, log_scale, sort_by)

        def on_log_toggled(checked):
            rebuild_view(metric, window, n, checked, sort_by)

        target_col = get_target_col(metric, window)
        active_sort_key = sort_by if sort_by in sort_map else "peak_ccu"
        extra_cols = ["positive", "negative", "recommendations"]
        required_cols = ["name", "peak_ccu", "release_date", target_col] + extra_cols
        available_cols = [c for c in required_cols if c in self.data.columns]

        # parse the data values
        df = self.data[available_cols].copy()
        df["peak_ccu"] = pd.to_numeric(df.get("peak_ccu", 0)).fillna(0)
        df["playtime"] = pd.to_numeric(df.get(target_col, 0)).fillna(0)
        df["positive"] = pd.to_numeric(df.get("positive", 0)).fillna(0)
        df["negative"] = pd.to_numeric(df.get("negative", 0)).fillna(0)
        df["recommendations"] = pd.to_numeric(df.get("recommendations", 0)).fillna(0)
        df = df.dropna(subset=["name"])

        # get the df for the top n games
        grouped = df.groupby("name", as_index=False)[["peak_ccu", "playtime", "positive", "negative", "recommendations", "release_date"]].max()
        sort_col = sort_map[active_sort_key]
        grouped = grouped.sort_values(sort_col, ascending=False)

        max_allowed = max(1, min(len(grouped), MAX_N_GAMES))
        n = max(1, min(n, max_allowed))
        plot_df = grouped.head(n).iloc[::-1]

        # create widgets
        organizer = QFrame(self.scroll_content)
        organizer_layout = QVBoxLayout(organizer)

        sort_row = QWidget(organizer)
        sort_layout = QHBoxLayout(sort_row)
        sort_layout.setContentsMargins(0, 0, 0, 0)
        sort_layout.addWidget(QLabel("Rank by", sort_row))
        sort_dropdown = QComboBox(sort_row)
        sort_dropdown.addItems(["peak_ccu", "playtime", "positive", "recommendations"])
        sort_dropdown.setCurrentText(active_sort_key)
        sort_dropdown.currentTextChanged.connect(on_sort_changed)
        sort_layout.addWidget(sort_dropdown)
        organizer_layout.addWidget(sort_row)

        metric_row = QWidget(organizer)
        metric_layout = QHBoxLayout(metric_row)
        metric_layout.setContentsMargins(0, 0, 0, 0)
        metric_layout.addWidget(QLabel("Playtime stat", metric_row))
        metric_dropdown = QComboBox(metric_row)
        metric_dropdown.addItems(["average", "median"])
        metric_dropdown.setCurrentText(metric)
        metric_dropdown.currentTextChanged.connect(on_metric_changed)
        metric_layout.addWidget(metric_dropdown)
        organizer_layout.addWidget(metric_row)

        window_row = QWidget(organizer)
        window_layout = QHBoxLayout(window_row)
        window_layout.setContentsMargins(0, 0, 0, 0)
        window_layout.addWidget(QLabel("Time window", window_row))
        window_dropdown = QComboBox(window_row)
        window_dropdown.addItems(["forever", "2weeks"])
        window_dropdown.setCurrentText(window)
        window_dropdown.currentTextChanged.connect(on_window_changed)
        window_layout.addWidget(window_dropdown)
        organizer_layout.addWidget(window_row)

        log_checkbox = QCheckBox("Log scale", organizer)
        log_checkbox.setChecked(log_scale)
        log_checkbox.toggled.connect(on_log_toggled)
        organizer_layout.addWidget(log_checkbox)

        slider_widget = QWidget(organizer)
        n_slider_layout = QVBoxLayout(slider_widget)
        n_slider_label = QLabel(f"Top games: {n}", slider_widget)
        n_slider = QSlider(Qt.Orientation.Horizontal, slider_widget)
        n_slider.setMinimum(1)
        n_slider.setMaximum(max_allowed)
        n_slider.setValue(n)
        n_slider.valueChanged.connect(on_n_changed)
        n_slider_layout.addWidget(n_slider_label)
        n_slider_layout.addWidget(n_slider)
        organizer_layout.addWidget(slider_widget)

        self.view_controls_layout.addWidget(organizer)

        # get the playtime values
        vals = plot_df[sort_col].to_numpy(dtype=float)
        playtime_vals = plot_df["playtime"].to_numpy(dtype=float)
        max_playtime = max(float(np.max(playtime_vals)) if len(playtime_vals) else 1.0, 1.0)
        color_vals = playtime_vals / max_playtime # average playtime for colorbar

        # get colormap colors in increasing saturation
        cmap = mcolors.LinearSegmentedColormap.from_list("playtime_color", ["#eef4ff", "#7aa6f0", "#1d5fd6", "#0b3c9d"])
        norm = mcolors.Normalize(vmin=0.0, vmax=1.0)
        sm = plt.cm.ScalarMappable(cmap=cmap, norm=norm)

        # make the colorbar
        if self.cbar is None:
            self.cbar = self.fig.colorbar(sm, ax=self.axs, fraction=0.05)
        self.cbar.set_label(f"{metric} playtime ({window})")

        y_pos = np.arange(len(plot_df))
        max_val = max(float(np.max(vals)) if len(vals) else 1.0, 1.0)

        # set the scale
        if log_scale:
            self.axs.set_xscale("log")
            plot_vals = np.maximum(vals, 1.0)
            upper = max(float(np.max(plot_vals)) * 3.0, 10.0)
            self.axs.set_xlim(left=1.0, right=upper)
            ticks = [t for t in [1, 10, 100, 1_000, 10_000, 100_000, 1_000_000, 10_000_000] if t <= upper]
            self.axs.set_xticks(ticks)
            self.axs.set_xticklabels([f"{t:,}" for t in ticks])
        else:
            self.axs.set_xscale("linear")
            self.axs.xaxis.set_major_formatter(plt.ScalarFormatter())
            plot_vals = vals
            self.axs.set_xlim(left=0.0, right=max_val * 1.25)
        
        # draw the bars
        bar_colors = cmap(norm(color_vals))
        bars = self.axs.barh(y_pos, plot_vals, color=bar_colors, edgecolor="black")

        # draw the text for the values
        for idx, bar in enumerate(bars):
            raw_val = vals[idx]
            x_text = plot_vals[idx] * 1.05 if log_scale else plot_vals[idx]
            label_txt = f"{raw_val:.1f}" if sort_col == "playtime" else f"{int(raw_val):,}"
            self.axs.text(x_text, bar.get_y() + bar.get_height() / 2.0, label_txt, va="center", ha="left")

        # set up plot
        metric_title = f"{metric}_playtime ({window})" if sort_col == "playtime" else sort_col
        self.axs.set_yticks(y_pos)
        self.axs.set_yticklabels(plot_df["name"])
        self.axs.set_xlabel(metric_title)
        self.axs.set_title(f"Top {n} games by {metric_title}")

        # mouse events
        default_a = 1.0
        ignored_a = 0.45
        annot = self.axs.annotate("", xy=(0, 0), xytext=(10, 10), textcoords="offset points",
            bbox=dict(boxstyle="round", fc="white", alpha=0.92), annotation_clip=False, zorder=10)
        annot.set_visible(False)

        def reset_bars():
            for bar in bars:
                bar.set_alpha(default_a)

        def on_hover(event):
            if event.inaxes != self.axs or event.xdata is None or event.ydata is None:
                if annot.get_visible():
                    annot.set_visible(False)
                    reset_bars()
                    self.fig.canvas.draw_idle()
                return

            matched_idx = None
            for idx, bar in enumerate(bars):
                contains, _ = bar.contains(event)
                if contains:
                    matched_idx = idx
                    break

            if matched_idx is not None:
                for i, bar in enumerate(bars):
                    bar.set_alpha(default_a if i == matched_idx else ignored_a)

                row = plot_df.iloc[matched_idx]
                total_reviews = row["positive"] + row["negative"]
                pos_percent = (row["positive"] / total_reviews * 100.0) if total_reviews > 0 else 0.0
                lines = [
                    f"Game: {row["name"]}",
                    f"Release date: {str(row["release_date"])}",
                    f"Peak CCU: {int(row["peak_ccu"]):,}",
                    f"{metric.capitalize()} playtime ({window}): {row["playtime"]:.1f}",
                    f"Positive reviews: {int(row["positive"]):,} ({pos_percent:.0f}%)",
                    f"Reccomendations: {int(row["recommendations"]):,}",
                ]
                self.position_annotation(annot, event, dx=12, dy=12)
                annot.set_text("\n".join(lines))
                annot.set_visible(True)
            else:
                reset_bars()
                annot.set_visible(False)

            self.fig.canvas.draw_idle()

        self.fig.canvas.mpl_connect("motion_notify_event", on_hover)

    def categorical_relevancy(self, n, column, normalize, include_other):
        # custom legend widget to get hover events from a row
        def highlight_from_legend(idx):
            set_alphas(idx)
            self.fig.canvas.draw_idle()

        def clear_legend_highlight():
            reset_alphas()
            annot.set_visible(False)
            hover_line.set_visible(False)
            self.fig.canvas.draw_idle()

        def rebuild_view(new_n, c, norm, other):
            self.axs.clear()
            self.clear_view_controls()
            self.categorical_relevancy(new_n, c, norm, other)
            self.fig.canvas.draw()
    
        def on_normalize_toggled(checked):
            rebuild_view(n, column, checked, include_other)

        def on_other_toggled(checked):
            rebuild_view(n, column, normalize, checked)

        def on_category_changed(new_column):
            rebuild_view(n, new_column, normalize, include_other)

        def on_n_changed(new_n):
            rebuild_view(new_n, column, normalize, include_other)

        # make a df from the potential categories
        base_cols = [column, "release_date", "appID", "name"]
        df = self.data[base_cols].copy().dropna()
        df["year"] = pd.to_datetime(df["release_date"]).dt.year

        plot_df = df.explode(column)
        plot_df = plot_df.drop_duplicates(subset=[column, "year", "appID", "name"])

        total_cats = max(1, plot_df[column].nunique())
        n = max(1, min(n, total_cats))

        # create widgets
        organizer = QFrame(self.scroll_content)
        organizer_layout = QVBoxLayout(organizer)

        column_container = QWidget(organizer)
        column_widget = QHBoxLayout(column_container)
        column_widget.setContentsMargins(0, 0, 0, 0)
        column_widget.addWidget(QLabel("Group by", column_container))
        column_dropdown = QComboBox(column_container)
        column_dropdown.addItems(["categories", "genres"])
        column_dropdown.setCurrentText(column)
        column_dropdown.currentTextChanged.connect(on_category_changed)
        column_widget.addWidget(column_dropdown)
        organizer_layout.addWidget(column_container)

        normalize_checkbox = QCheckBox("Normalize", organizer)
        normalize_checkbox.setChecked(normalize)
        normalize_checkbox.toggled.connect(on_normalize_toggled)
        organizer_layout.addWidget(normalize_checkbox)

        other_checkbox = QCheckBox("Include \"Other\"", organizer)
        other_checkbox.setChecked(include_other)
        other_checkbox.toggled.connect(on_other_toggled)
        organizer_layout.addWidget(other_checkbox)

        slider_widget = QWidget(organizer)
        n_slider_layout = QVBoxLayout(slider_widget)
        n_slider_label = QLabel(f"Top categories: {n}", slider_widget)
        n_slider = QSlider(Qt.Orientation.Horizontal, slider_widget)
        n_slider.setMinimum(1)
        n_slider.setMaximum(total_cats)
        n_slider.setValue(n)
        n_slider.valueChanged.connect(on_n_changed)
        n_slider_layout.addWidget(n_slider_label)
        n_slider_layout.addWidget(n_slider)
        organizer_layout.addWidget(slider_widget)

        self.view_controls_layout.addWidget(organizer)

        unique_years = np.sort(plot_df["year"].unique())

        # construct plot df
        n_categories = plot_df[column].value_counts().head(n).index.to_list()
        if include_other:
            plot_categories = n_categories + ["Other"]
            groups = plot_df[column].where(plot_df[column].isin(n_categories), "Other")
        else:
            plot_categories = n_categories
            plot_df = plot_df[plot_df[column].isin(n_categories)]
            groups = plot_df[column]

        # get the total number of games from every year for each category
        counts_per_year = []
        for c in plot_categories:
            item_years = plot_df.loc[groups == c, "year"]
            counts = item_years.value_counts().reindex(unique_years, fill_value=0)
            counts_per_year.append(counts)

        raw_counts_arr = np.asarray(counts_per_year, dtype=float) # for the annotation counts
        counts_arr = np.asarray(counts_per_year, dtype=float)
        if (normalize):
            totals = counts_arr.sum(axis=0, keepdims=True)
            counts_arr = counts_arr / totals

        # sum the totals
        cat_totals = raw_counts_arr.sum(axis=1)
        full_total = cat_totals.sum()

        # create the graph
        streamgraph = self.axs.stackplot(unique_years, counts_arr, labels=plot_categories, baseline="wiggle", alpha=0.9)
        self.axs.set_xlim(unique_years[0], unique_years[-1])

        legend_box = QFrame(self.scroll_content) # using a frame for a legend with hover events
        legend_layout = QVBoxLayout(legend_box)
        legend_label = QLabel("Legend")
        legend_layout.addWidget(legend_label)
        legend_box.setObjectName("LegendBox")
        legend_box.setStyleSheet("QFrame#LegendBox { border: 1px solid #bdbdbd; border-radius: 6px; background: #fff; }")

        # calculate the percentage for the n games of the category
        for idx, cat_name in enumerate(plot_categories):
            hex_color = mcolors.to_hex(streamgraph[idx].get_facecolor()[0])

            total_val = cat_totals[idx]
            if normalize:
                percent = (total_val / full_total) * 100
                legend_text = f"{cat_name} - {total_val:,} ({percent:.1f}%)"
            else:
                legend_text = f"{cat_name} - {int(total_val)}"

            legend_row = LegendRow(idx, hex_color, legend_text, highlight_from_legend, clear_legend_highlight, legend_box)
            legend_layout.addWidget(legend_row)

        self.view_controls_layout.addWidget(legend_box)

        # mouse events
        default_a = 1.0
        ignored_a = 0.5
        hover_line = self.axs.axvline(x=unique_years[0], color="gray", linewidth=1.5, alpha=0.8, visible=False, zorder=9)
        annot = self.axs.annotate("", xy=(0,0), xytext=(12,12), textcoords="offset points",
                                  bbox=dict(boxstyle="round", fc="white", alpha=0.9), zorder=10)

        def reset_alphas():
            for graph in streamgraph:
                graph.set_alpha(default_a)

        def set_alphas(idx):
            for i, graph in enumerate(streamgraph):
                graph.set_alpha(default_a if i == idx else ignored_a)

        def format_cat_line(idx, year_idx):
            cat_name = plot_categories[idx]
            raw_val = int(raw_counts_arr[idx, year_idx])
            if normalize:
                share = counts_arr[idx, year_idx] * 100
                return f"{cat_name}: {raw_val} ({share:.1f}%)"
            return f"{cat_name}: {raw_val}"
        
        def on_hover(event):
            if (event.inaxes != self.axs or event.xdata is None or event.ydata is None):
                if annot.get_visible():
                    annot.set_visible(False)
                    self.fig.canvas.draw_idle()
                    hover_line.set_visible(False)
                return

            year_idx = int(np.argmin(np.abs(unique_years - event.xdata)))
            hovered_year = int(unique_years[year_idx])

            hover_line.set_xdata([hovered_year])
            hover_line.set_visible(True)

            matched_idx = None
            for idx, graph in enumerate(streamgraph):
                contains, _ = graph.contains(event)
                if contains:
                    matched_idx = idx
                    break

            if matched_idx is not None:            
                set_alphas(matched_idx)
                lines = [f"Year: {hovered_year}",
                     format_cat_line(matched_idx, year_idx)]
            else:
                reset_alphas()
                lines = [f"Year: {hovered_year}"]
                for idx in range(len(plot_categories)):
                    if raw_counts_arr[idx, year_idx] > 0:
                        lines.append(format_cat_line(idx, year_idx))

            self.position_annotation(annot, event, dx=12, dy=12)
            annot.set_text("\n".join(lines))
            annot.set_visible(True)
            self.fig.canvas.draw_idle()

        self.fig.canvas.mpl_connect("motion_notify_event", on_hover)

    def user_engagement(self, max_games, x_metric, group_col, selected_group, log_x, log_y):
        MAX_GAMES = 500

        def rebuild_view(new_max_games, new_x, new_col, new_group, new_log_x, new_log_y):
            self.axs.clear()
            self.clear_view_controls()
            self.user_engagement(new_max_games, new_x, new_col, new_group, new_log_x, new_log_y)
            self.fig.canvas.draw()

        def on_max_games_changed(val):
            rebuild_view(val, x_metric, group_col, selected_group, log_x, log_y)

        def on_x_changed(val):
            rebuild_view(max_games, val, group_col, selected_group, log_x, log_y)

        def on_col_changed(val):
            rebuild_view(max_games, x_metric, val, "All", log_x, log_y)

        def on_group_changed(val):
            rebuild_view(max_games, x_metric, group_col, val, log_x, log_y)

        def on_log_x_toggled(checked):
            rebuild_view(max_games, x_metric, group_col, selected_group, checked, log_y)

        def on_log_y_toggled(checked):
            rebuild_view(max_games, x_metric, group_col, selected_group, log_x, checked)

        # make a df from the potential categories
        cols = [group_col, "name", "peak_ccu", "estimated_owners", "price", "positive", "negative"]
        df = self.data[cols].copy().dropna(subset=["name", group_col])
        df["peak_ccu"] = df["peak_ccu"].astype(float)
        df["estimated_owners"] = df["estimated_owners"].astype(str).str.split("-").str[0].str.strip().astype(float)
        df["price"] = df["price"].astype(float)

        # get the metrics per game and assign the category
        exploded = df.explode(group_col).dropna(subset=[group_col])
        exploded[group_col] = exploded[group_col].astype(str).str.strip()
        exploded = exploded[exploded[group_col] != ""]
    
        primary = exploded.groupby("name", as_index=False)[group_col].first()
        games = df.groupby("name", as_index=False)[["peak_ccu", "estimated_owners", "price", "positive", "negative"]].max()
        games[group_col] = games["name"].map(primary.set_index("name")[group_col])
        games = games.dropna(subset=[group_col])

        total_cats = max(1, games[group_col].nunique())

        # get the top games from the desired group
        top_cats = games[group_col].value_counts().head(total_cats).index.to_list()
        games["group"] = games[group_col].where(games[group_col].isin(top_cats))

        filter_options = ["All"] + top_cats
        if selected_group not in filter_options:
            selected_group = "All"

        max_games = max(1, min(max_games, MAX_GAMES))

        organizer = QFrame(self.scroll_content)
        organizer_layout = QVBoxLayout(organizer)

        # create the filtering widgets
        for label_text, items, current, handler in [
            ("Group by", ["genres", "categories"], group_col, on_col_changed),
            ("Filter", filter_options, selected_group, on_group_changed),
            ("X-axis", ["estimated_owners", "price"], x_metric, on_x_changed),
        ]:
            row = QWidget(organizer)
            row_layout = QHBoxLayout(row)
            row_layout.setContentsMargins(0, 0, 0, 0)
            row_layout.addWidget(QLabel(label_text, row))
            dropdown = QComboBox(row)
            dropdown.addItems(items)
            dropdown.setCurrentText(current)
            dropdown.currentTextChanged.connect(handler)
            row_layout.addWidget(dropdown)
            organizer_layout.addWidget(row)

        log_x_cb = QCheckBox("Log scale X", organizer)
        log_x_cb.setChecked(log_x)
        log_x_cb.toggled.connect(on_log_x_toggled)
        organizer_layout.addWidget(log_x_cb)

        log_y_cb = QCheckBox("Log scale Y", organizer)
        log_y_cb.setChecked(log_y)
        log_y_cb.toggled.connect(on_log_y_toggled)
        organizer_layout.addWidget(log_y_cb)

        games_widget = QWidget(organizer)
        games_layout = QVBoxLayout(games_widget)
        games_layout.addWidget(QLabel(f"Total games: {max_games}", games_widget))
        games_slider = QSlider(Qt.Orientation.Horizontal, games_widget)
        games_slider.setMinimum(1)
        games_slider.setMaximum(MAX_GAMES)
        games_slider.setValue(max_games)
        games_slider.valueChanged.connect(on_max_games_changed)
        games_layout.addWidget(games_slider)
        organizer_layout.addWidget(games_widget)

        self.view_controls_layout.addWidget(organizer)

        # create a df of the selected games
        plot_df = games if selected_group == "All" else games[games["group"] == selected_group]
        if log_x:
            plot_df = plot_df[plot_df[x_metric] > 0]
        if log_y:
            plot_df = plot_df[plot_df["peak_ccu"] > 0]
        plot_df = plot_df.sort_values("peak_ccu", ascending=False).head(max_games).reset_index(drop=True)

        # set the color and size for the points based on the filtered options
        palette = [mcolors.to_hex(c) for c in plt.rcParams["axes.prop_cycle"].by_key()["color"]]
        color_map = {cat: palette[i % len(palette)] for i, cat in enumerate(top_cats)}

        sizes = 35 + np.clip(plot_df["price"].to_numpy(dtype=float), 0, 60) * 3.0
        point_colors = plot_df["group"].map(color_map).to_numpy()

        x_vals = plot_df[x_metric].to_numpy(dtype=float)
        scatter = self.axs.scatter(x_vals, plot_df["peak_ccu"], s=sizes, c=point_colors, edgecolor="black")

        # plot setup
        self.axs.set_xscale("log" if log_x else "linear")
        self.axs.set_yscale("log" if log_y else "linear")
        if log_x:
            x_min, x_max = self.axs.get_xlim()
            xticks = [t for t in [0.01, 0.1, 1, 10, 100, 1_000, 10_000, 100_000, 1_000_000, 10_000_000, 100_000_000] if x_min <= t <= x_max]
            self.axs.set_xticks(xticks)
            if x_metric == "price":
                self.axs.set_xticklabels([f"${t:,.0f}" if t >= 1 else f"${t:g}" for t in xticks])
            else:
                self.axs.set_xticklabels([f"{int(t):,}" if t >= 1 else f"{t:g}" for t in xticks])
        else:
            self.axs.xaxis.set_major_formatter(plt.ScalarFormatter())

        if log_y:
            y_min, y_max = self.axs.get_ylim()
            yticks = [t for t in [1, 10, 100, 1_000, 10_000, 100_000, 1_000_000] if y_min <= t <= y_max]
            self.axs.set_yticks(yticks)
            self.axs.set_yticklabels([f"{t:,}" for t in yticks])
        else:
            self.axs.yaxis.set_major_formatter(plt.ScalarFormatter())

        self.axs.set_xlabel(x_metric)
        self.axs.set_ylabel("peak_ccu")
        self.axs.set_title(f"peak_ccu vs {x_metric}")

        # set alpha values on highlight
        default_a = 1.0
        ignored_a = 0.15
        def set_alphas(active_group=None, hovered_idx=None):
            rgba = mcolors.to_rgba_array(point_colors).copy()
            edge_rgba = np.array([mcolors.to_rgba("black")] * len(rgba))
            for i in range(len(rgba)):
                if hovered_idx is not None:
                    if i == hovered_idx:
                        rgba[i, 3] = default_a
                        edge_rgba[i, 3] = default_a
                    else:
                        rgba[i, 3] = ignored_a
                        edge_rgba[i, 3] = ignored_a
                elif active_group is not None:
                    if plot_df["group"].to_numpy()[i] == active_group:
                        rgba[i, 3] = default_a
                        edge_rgba[i, 3] = default_a
                    else:
                        rgba[i, 3] = ignored_a
                        edge_rgba[i, 3] = ignored_a
                else:
                    rgba[i, 3] = default_a
                    edge_rgba[i, 3] = default_a
            scatter.set_facecolors(rgba)
            scatter.set_edgecolors(edge_rgba)

        def highlight_from_legend(cat_name):
            set_alphas(active_group=cat_name)
            self.fig.canvas.draw_idle()

        def clear_legend_highlight():
            set_alphas()
            annot.set_visible(False)
            self.fig.canvas.draw_idle()

        legend_box = QFrame(self.scroll_content)
        legend_layout = QVBoxLayout(legend_box)
        legend_layout.addWidget(QLabel("Legend"))
        legend_box.setObjectName("LegendBox")
        legend_box.setStyleSheet("QFrame#LegendBox { border: 1px solid #bdbdbd; border-radius: 6px; background: #fff; }")

        # make category legend rows
        visible_cats = top_cats if selected_group == "All" else [selected_group]
        for cat in visible_cats:
            count = int((plot_df["group"] == cat).sum())
            if (count == 0): continue
            row_text = f"{cat} ({count})"
            legend_row = LegendRow(cat, color_map[cat], row_text, highlight_from_legend, clear_legend_highlight, legend_box)
            legend_layout.addWidget(legend_row)

        self.view_controls_layout.addWidget(legend_box)

        size_box = QFrame(self.scroll_content)
        size_layout = QVBoxLayout(size_box)
        size_layout.addWidget(QLabel("Price"))
        size_box.setObjectName("SizeBox")
        size_box.setStyleSheet("QFrame#SizeBox { border: 1px solid #bdbdbd; border-radius: 6px; background: #fff; }")

        # make size legend rows
        for price_val, label_txt in [(0, "Free"), (20, "$19.99"), (60, "$59.99")]:
            d = int(2 * np.sqrt((35 + price_val * 3.0) / np.pi))
            row = QWidget(size_box)
            row_layout = QHBoxLayout(row)
            row_layout.setContentsMargins(4, 2, 4, 2)
            row_layout.setSpacing(8)
            dot = QFrame(row)
            dot.setFixedSize(d, d)
            dot.setStyleSheet(f"QFrame {{ background-color: #cccccc; border-radius: {d // 2}px; border: 1px solid #333333; }}")
            row_layout.addWidget(dot)
            row_layout.addWidget(QLabel(label_txt, row))
            row_layout.addStretch()
            size_layout.addWidget(row)

        self.view_controls_layout.addWidget(size_box)

        # create annotations
        annot = self.axs.annotate("", xy=(0, 0), xytext=(12, 12), textcoords="offset points",
            bbox=dict(boxstyle="round", fc="white", alpha=0.9), zorder=10)
        annot.set_visible(False)

        # mouse events
        def on_hover(event):
            if event.inaxes != self.axs or event.xdata is None or event.ydata is None:
                if annot.get_visible():
                    annot.set_visible(False)
                    set_alphas()
                    self.fig.canvas.draw_idle()
                return

            matched_idx = None
            contains, info = scatter.contains(event)
            if contains and len(info["ind"]) > 0:
                matched_idx = int(info["ind"][0])

            if matched_idx is not None:
                set_alphas(hovered_idx=matched_idx)

                row = plot_df.iloc[matched_idx]
                self.position_annotation(annot, event, dx=12, dy=12)
                annot.set_text("\n".join([
                    f"Game: {row["name"]}",
                    f"{group_col}: {row["group"]}",
                    f"Peak CCU: {int(row["peak_ccu"]):,}",
                    f"Estimated owners: {int(row["estimated_owners"]):,}",
                    f"Price: ${row["price"]:.2f}",
                ]))
                annot.set_visible(True)
            else:
                annot.set_visible(False)
                set_alphas()

            self.fig.canvas.draw_idle()

        self.fig.canvas.mpl_connect("motion_notify_event", on_hover)

class LegendRow(QWidget):
    def __init__(self, key, hex_color, text, on_enter, on_leave, parent=None):
        super().__init__(parent)
        self.key = key
        self.on_enter = on_enter
        self.on_leave = on_leave

        layout = QHBoxLayout(self)
        layout.setContentsMargins(4, 2, 4, 2)
        layout.setSpacing(8)

        circle = QFrame(self)
        circle.setMinimumSize(14, 14)
        circle.setMaximumSize(14, 14)
        circle.setStyleSheet(f"QFrame {{ background-color: {hex_color}; border-radius: 7px; }}")

        label = QLabel(str(text), self)

        layout.addWidget(circle)
        layout.addWidget(label)
        layout.addStretch()

    def enterEvent(self, event):
        self.on_enter(self.key)
        super().enterEvent(event)

    def leaveEvent(self, event):
        self.on_leave()
        super().leaveEvent(event)