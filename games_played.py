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
            self.playtime_relevancy()

        self.fig.canvas.draw()

    def initial_overview(self):
        print("games_played")
        self.axs = self.fig.add_subplot()
        self.categorical_relevancy("categories", normalize=True, include_other=True, n=5)

    def user_engagement(self):
        pass

    def playtime_relevancy(self):
        pass

    def categorical_relevancy(self, column, normalize, include_other, n):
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
    
        def on_normalize_toggled(checked):
            self.axs.clear()
            self.clear_view_controls()
            self.categorical_relevancy(column, checked, include_other, n)
            self.fig.canvas.draw()

        def on_other_toggled(checked):
            self.axs.clear()
            self.clear_view_controls()
            self.categorical_relevancy(column, normalize, checked, n)
            self.fig.canvas.draw()

        def on_category_changed(new_column):
            self.axs.clear()
            self.clear_view_controls()
            self.categorical_relevancy(new_column, normalize, include_other, n)
            self.fig.canvas.draw()

        def on_n_changed(new_n):
            self.axs.clear()
            self.clear_view_controls()
            self.categorical_relevancy(column, normalize, include_other, new_n)
            self.fig.canvas.draw()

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
    
        n_categories = categories[column].value_counts().head(n).index.to_list()
        if include_other:
            plot_categories = n_categories + ["Other"]
            groups = categories[column].where(categories[column].isin(n_categories), "Other")
        else:
            plot_categories = n_categories
            categories = categories[categories[column].isin(n_categories)]
            groups = categories[column]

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

        cat_totals = raw_counts_arr.sum(axis=1)
        full_total = cat_totals.sum()

        streamgraph = self.axs.stackplot(unique_years, counts_arr, labels=plot_categories, baseline="wiggle", alpha=0.9)
        self.axs.set_xlim(unique_years[0], unique_years[-1])

        legend_box = QFrame(self.scroll_content)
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