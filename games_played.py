# Adam
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QComboBox, QCheckBox, QHBoxLayout, QVBoxLayout, QLabel, QWidget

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
        self.view_dropdown.addItems(['Categorical Relevancy', 'User Engagement', 'Playtime Relevancy'])
        self.view_dropdown.currentTextChanged.connect(self.on_view_changed)
        self.dropdown_layout.addWidget(QLabel('Views:'))
        self.dropdown_layout.addWidget(self.view_dropdown)
        self.controls_layout.addLayout(self.dropdown_layout)

        self.view_controls_layout = QVBoxLayout()
        self.controls_layout.addLayout(self.view_controls_layout)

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

        if (option == 'Categorical Relevancy'):
            self.categorical_relevancy('categories', n=5, normalize=False)
        elif (option == 'User Engagement'):
            self.user_engagement()
        elif (option == 'Playtime Relevancy'):
            self.playtime_relevancy()

        self.fig.canvas.draw()

    def initial_overview(self):
        print("games_played")
        self.axs = self.fig.add_subplot()
        self.categorical_relevancy('categories', normalize=False, n=5)

    def user_engagement(self):
        pass

    def playtime_relevancy(self):
        pass

    def categorical_relevancy(self, column, normalize, n=5):
        def on_normalize_toggled(checked):
            self.axs.clear()
            self.clear_view_controls()
            self.categorical_relevancy(column, checked, n)
            self.fig.canvas.draw()

        def on_category_changed(new_column):
            self.axs.clear()
            self.clear_view_controls()
            self.categorical_relevancy(new_column, normalize, n)
            self.fig.canvas.draw()

        normalize_checkbox = QCheckBox('Normalize', self.controls)
        normalize_checkbox.setChecked(normalize)
        normalize_checkbox.toggled.connect(on_normalize_toggled)
        self.view_controls_layout.addWidget(normalize_checkbox)

        base_cols = [column, 'release_date', 'appID']
        df = self.data[base_cols].copy().dropna()
        df['year'] = pd.to_datetime(df['release_date']).dt.year

        categories = df.explode(column)
        categories = categories.drop_duplicates(subset=[column, 'year', 'appID'])

        column_dropdown = QComboBox(self.controls)
        column_dropdown.addItems(['categories', 'genres'])
        column_dropdown.setCurrentText(column)
        column_dropdown.currentTextChanged.connect(on_category_changed)
        self.view_controls_layout.addWidget(column_dropdown)

        unique_years = np.sort(categories['year'].unique())
    
        n_categories = categories[column].value_counts().head(n).index.to_list()
        plot_categories = n_categories + ['Other']
        groups = categories[column].where(categories[column].isin(n_categories), 'Other')

        counts_per_year = []
        for c in plot_categories:
            item_years = categories.loc[groups == c, 'year']
            counts = item_years.value_counts().reindex(unique_years, fill_value=0)
            counts_per_year.append(counts)

        if (normalize):
            counts_per_year = np.asarray(counts_per_year, dtype=float)
            totals = counts_per_year.sum(axis=0, keepdims=True)
            counts_per_year = counts_per_year / totals

        self.axs.stackplot(unique_years, counts_per_year, labels=plot_categories, baseline='zero', alpha=0.9)