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
        self.view_dropdown.addItems(["Categorical Relevancy", "User Engagement", "Playtime Relevancy"])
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
        self.axs.clear()

        if (option == "Categorical Relevancy"):
            self.categorical_relevancy("categories", n=5, include_other=True, normalize=True)
        elif (option == "User Engagement"):
            self.user_engagement()
        elif (option == "Playtime Relevancy"):
            self.playtime_relevancy(n=7, metric="average", window="forever", log_scale=False)

        self.fig.canvas.draw()

    def initial_overview(self):
        print("games_played")
        self.axs = self.fig.add_subplot()
        self.categorical_relevancy("categories", normalize=True, include_other=True, n=5)

    def playtime_relevancy(self, n, metric, window, log_scale, sort_by="peak_ccu"):
        MAX_N_GAMES = 25

        playtime_cols = {
            ("average", "forever"): "average_playtime_forever",
            ("average", "2weeks"): "average_playtime_2weeks",
            ("median", "forever"): "median_playtime_forever",
            ("median", "2weeks"): "median_playtime_2weeks",
        }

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
            self.playtime_relevancy(n=capped_n, metric=m, window=w, log_scale=use_log, sort_by=sort_key)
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
        required_cols = ["name", "peak_ccu", target_col] + extra_cols
        available_cols = [c for c in required_cols if c in self.data.columns]

        df = self.data[available_cols].copy()
        df["peak_ccu"] = pd.to_numeric(df.get("peak_ccu", 0)).fillna(0)
        df["playtime"] = pd.to_numeric(df.get(target_col, 0)).fillna(0)
        df["positive"] = pd.to_numeric(df.get("positive", 0)).fillna(0)
        df["negative"] = pd.to_numeric(df.get("negative", 0)).fillna(0)
        df["recommendations"] = pd.to_numeric(df.get("recommendations", 0)).fillna(0)
        df = df.dropna(subset=["name"])

        grouped = df.groupby("name", as_index=False)[["peak_ccu", "playtime", "positive", "negative", "recommendations"]].max()
        sort_col = sort_map[active_sort_key]
        grouped = grouped.sort_values(sort_col, ascending=False)

        max_allowed = max(1, min(len(grouped), MAX_N_GAMES))
        n = max(1, min(n, max_allowed))
        top_df = grouped.head(n).iloc[::-1]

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

        # make room for the colorbar
        if not hasattr(self, "cbar") or self.cbar_ax is None:
            self.cbar_ax = self.fig.add_axes([0.90, 0.15, 0.025, 0.80])
            self.cbar = None
        self.axs.set_position([0.25, 0.15, 0.60, 0.80])

        # get the playtime values
        vals = top_df[sort_col].to_numpy(dtype=float)
        playtime_vals = top_df["playtime"].to_numpy(dtype=float)
        max_playtime = max(float(np.max(playtime_vals)) if len(playtime_vals) else 1.0, 1.0)
        color_vals = playtime_vals / max_playtime # average playtime for colorbar

        # get colormap colors in increasing saturation
        cmap = mcolors.LinearSegmentedColormap.from_list("playtime_color", ["#eef4ff", "#7aa6f0", "#1d5fd6", "#0b3c9d"])
        norm = mcolors.Normalize(vmin=0.0, vmax=1.0)
        bar_colors = cmap(norm(color_vals))

        y_pos = np.arange(len(top_df))
        max_val = max(float(np.max(vals)) if len(vals) else 1.0, 1.0)

        # set the scale
        if log_scale:
            self.axs.set_xscale("log")
            plot_vals = np.maximum(vals, 1.0)
            self.axs.set_xlim(left=1.0, right=max(float(np.max(plot_vals)) * 3.0, 10.0))
        else:
            self.axs.set_xscale("linear")
            plot_vals = vals
            self.axs.set_xlim(left=0.0, right=max_val * 1.25)

        # draw the bars
        bars = self.axs.barh(y_pos, plot_vals, color=bar_colors, edgecolor="#333333")

        # draw the text for the values
        for idx, bar in enumerate(bars):
            raw_val = vals[idx]
            x_text = plot_vals[idx] * 1.05 if log_scale else plot_vals[idx]
            label_txt = f"{raw_val:.1f}" if sort_col == "playtime" else f"{int(raw_val):,}"
            self.axs.text(x_text, bar.get_y() + bar.get_height() / 2.0, label_txt, va="center", ha="left")


        metric_title = f"{metric}_playtime ({window})" if sort_col == "playtime" else sort_col
        self.axs.set_yticks(y_pos)
        self.axs.set_yticklabels(top_df["name"])
        self.axs.set_xlabel(metric_title)
        self.axs.set_title(f"Top {n} games by {metric_title}")

        # update the color bar
        sm = plt.cm.ScalarMappable(cmap=cmap, norm=norm)
        if self.cbar is None:
            self.cbar = self.fig.colorbar(sm, cax=self.cbar_ax)
        else:
            self.cbar.update_normal(sm)
        self.cbar.set_label(f"{metric} playtime ({window})")

        # mouse events
        default_a = 1.0
        ignored_a = 0.45
        annot = self.axs.annotate("", xy=(0, 0), xytext=(10, 10), textcoords="offset points",
            bbox=dict(boxstyle="round", fc="white", alpha=0.92), annotation_clip=False, zorder=10)
        annot.set_visible(False)

        records = top_df.to_dict("records")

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

                row = records[matched_idx]
                total_reviews = row["positive"] + row["negative"]
                pos_percent = (row["positive"] / total_reviews * 100.0) if total_reviews > 0 else 0.0
                lines = [
                    f"Game: {row['name']}",
                    f"Peak CCU: {int(row['peak_ccu']):,}",
                    f"{metric.capitalize()} Playtime ({window}): {row['playtime']:.1f}",
                    f"Positive Reviews: {int(row['positive']):,} ({pos_percent:.0f}%)",
                    f"Recommendations: {int(row['recommendations']):,}",
                ]
                annot.xy = (event.xdata, event.ydata)
                annot.set_text("\n".join(lines))
                annot.set_visible(True)
            else:
                reset_bars()
                annot.set_visible(False)

            self.fig.canvas.draw_idle()

        self.fig.canvas.mpl_connect("motion_notify_event", on_hover)

    def categorical_relevancy(self, column, normalize, include_other, n):
        # custom legend widget to get hover events from a row
        class LegendRow(QWidget):
            def __init__(self, idx, hex_color, cat_name, on_enter, on_leave, parent=None):
                super().__init__(parent)
                self.idx = idx
                self.on_enter = on_enter
                self.on_leave = on_leave

                layout = QHBoxLayout(self)
                layout.setContentsMargins(4, 2, 4, 2)
                layout.setSpacing(8)

                circle = QFrame(self)
                circle.setMinimumSize(14, 14)
                circle.setMaximumSize(14, 14)
                circle.setStyleSheet(f"QFrame {{ background-color: {hex_color}; border-radius: 7px; }}")

                label = QLabel(str(cat_name), self)

                layout.addWidget(circle)
                layout.addWidget(label)
                layout.addStretch()

            def enterEvent(self, event):
                self.on_enter(self.idx)
                super().enterEvent(event)

            def leaveEvent(self, event):
                self.on_leave()
                super().leaveEvent(event)

        def highlight_from_legend(idx):
            set_highlighted_alpha(idx)
            self.fig.canvas.draw_idle()

        def clear_legend_highlight():
            reset_alphas()
            annot.set_visible(False)
            hover_line.set_visible(False)
            self.fig.canvas.draw_idle()

        def rebuild_view(c, norm, other, new_n):
            self.axs.clear()
            self.clear_view_controls()
            self.categorical_relevancy(c, norm, other, new_n)
            self.fig.canvas.draw()
    
        def on_normalize_toggled(checked):
            rebuild_view(column, checked, include_other, n)

        def on_other_toggled(checked):
            rebuild_view(column, normalize, checked, n)

        def on_category_changed(new_column):
            rebuild_view(new_column, normalize, include_other, n)

        def on_n_changed(new_n):
            rebuild_view(column, normalize, include_other, new_n)

        base_cols = [column, "release_date", "appID", "name"]
        df = self.data[base_cols].copy().dropna()
        df["year"] = pd.to_datetime(df["release_date"]).dt.year

        categories = df.explode(column)
        categories = categories.drop_duplicates(subset=[column, "year", "appID", "name"])

        total_cats = max(1, categories[column].nunique())
        n = max(1, min(n, total_cats))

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

        unique_years = np.sort(categories["year"].unique())

        # construct categories df
        n_categories = categories[column].value_counts().head(n).index.to_list()
        if include_other:
            plot_categories = n_categories + ["Other"]
            groups = categories[column].where(categories[column].isin(n_categories), "Other")
        else:
            plot_categories = n_categories
            categories = categories[categories[column].isin(n_categories)]
            groups = categories[column]

        # get the total number of games from every year for each category
        counts_per_year = []
        for c in plot_categories:
            item_years = categories.loc[groups == c, "year"]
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
        legend_box.setStyleSheet("""
            QFrame#LegendBox {
                border: 1px solid #bdbdbd;
                border-radius: 6px;
                background-color: #ffffff;
            }
        """)

        # calculate the percentage for the n games of the category
        for idx, cat_name in enumerate(plot_categories):
            hex_color = mcolors.to_hex(streamgraph[idx].get_facecolor()[0])

            total_val = cat_totals[idx]
            if normalize:
                percent = (total_val / full_total) * 100
                legend_text = f"{cat_name} - {total_val:,} ({percent:.1f}%)"
            else:
                legend_text = f"{cat_name} - {int(total_val)}"

            row = LegendRow(idx, hex_color, legend_text, highlight_from_legend, clear_legend_highlight, legend_box)
            legend_layout.addWidget(row)

        self.view_controls_layout.addWidget(legend_box)

        # mouse events
        default_a = 1.0
        ignored_a = 0.5
        hover_line = self.axs.axvline(x=unique_years[0], color="#444444", linewidth=1.5, alpha=0.8, visible=False, zorder=9)
        annot = self.axs.annotate("", xy=(0,0), xytext=(12,12), textcoords="offset points",
                                  bbox=dict(boxstyle="round", fc="white", alpha=0.9), zorder=10)

        def reset_alphas():
            for graph in streamgraph:
                graph.set_alpha(default_a)

        def set_highlighted_alpha(idx):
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
                set_highlighted_alpha(matched_idx)
                lines = [f"Year: {hovered_year}",
                     format_cat_line(matched_idx, year_idx)]
            else:
                reset_alphas()
                lines = [f"Year: {hovered_year}"]
                for idx in range(len(plot_categories)):
                    if raw_counts_arr[idx, year_idx] > 0:
                        lines.append(format_cat_line(idx, year_idx))

            annot.xy = (event.xdata, event.ydata)
            annot.set_text("\n".join(lines))
            annot.set_visible(True)
            self.fig.canvas.draw_idle()

        self.fig.canvas.mpl_connect("motion_notify_event", on_hover)

    def user_engagement(self):
        pass