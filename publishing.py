# Gabriel
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from matplotlib.widgets import RectangleSelector
from matplotlib.figure import Figure
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg, NavigationToolbar2QT
from PyQt6.QtWidgets import (QWidget, QLabel, QSpinBox, QComboBox,
                             QPushButton, QCheckBox, QDialog, QVBoxLayout,
                             QTableWidget, QTableWidgetItem, QSizePolicy, QSlider,
                             QLineEdit, QListWidget, QListWidgetItem, QTabWidget,
                             QHBoxLayout, QDialogButtonBox)
from PyQt6.QtCore import Qt


class Publishing:
    recognizable = {
        'publishers': ['Valve', 'Valve Corporation', 'Electronic Arts', 'EA', 'Ubisoft', 'Ubisoft Entertainment', 'Activision', 'Bethesda Softworks', 'Rockstar Games', '2K', 'SEGA', 'Bandai Namco Entertainment', 'Square Enix', 'Warner Bros. Games', 'Sony Interactive Entertainment', 'Devolver Digital', 'Paradox Interactive', 'THQ Nordic'],
        'developers': ['Valve', 'Valve Corporation', 'Rockstar North', 'Rockstar Games', 'CD Projekt Red', 'FromSoftware', 'FromSoftware, Inc.', 'Larian Studios', 'Bethesda Game Studios', 'Ubisoft', 'Capcom', 'Klei Entertainment', 'Supergiant Games', 'Remedy Entertainment', 'ConcernedApe', 'Respawn Entertainment', 'Arkane Studios', 'Obsidian Entertainment', 'Firaxis Games', 'Mojang Studios']
    }

    def __init__(self, data, fig):
        self.data, self.fig = data, fig
        self.selected, self.muted = set(), set()
        self.canvas = fig.canvas
        self.selector = None
        self.dialog = None
        self.analysis_dialog = None
        self.games = {}
        self.metrics = {'Review-weighted positivity (%)': 'weighted', 'Mean game positivity (%)': 'mean_score', 'Median game positivity (%)': 'median_score'}
        for label, col in [('Mean playtime (minutes)', 'average_playtime_forever'), ('Median playtime (minutes)', 'median_playtime_forever'), ('Mean peak CCU', 'peak_ccu'), ('Mean recommendations', 'recommendations')]:
            if col in data.columns:
                self.metrics[label] = col
        for role in self.recognizable:
            d = data.dropna(subset=[role, 'appID']).explode(role).dropna(subset=[role]).copy()
            d[role] = d[role].astype(str).str.strip()
            d = d[d[role] != ''].drop_duplicates([role, 'appID'])
            for c in ['positive', 'negative', *self.metrics.values()]:
                if c in d.columns:
                    d[c] = pd.to_numeric(d[c], errors='coerce')
            if {'positive','negative'}.issubset(d.columns):
                d['reviews'] = d['positive'] + d['negative']
                d['score'] = 100*d['positive']/d['reviews'].where(d['reviews'] > 0)
            else:
                d['positive'] = d['negative'] = d['reviews'] = d['score'] = np.nan
            self.games[role] = d
        genres = data[['appID','genres']].explode('genres').dropna().copy()
        genres['genres'] = genres['genres'].astype(str).str.strip()
        genres = genres[genres['genres'] != ''].drop_duplicates()
        self.genres = genres.groupby('genres')['appID'].nunique().nlargest(10).index.tolist()
        self.colors = dict(zip(self.genres, plt.get_cmap('tab10').colors))
        self.stats, self.counts = {}, {}
        for role, d in self.games.items():
            g = d.groupby(role)
            s = g.agg(game_count=('appID','nunique'), positive=('positive','sum'), reviews=('reviews','sum'), mean_score=('score','mean'), median_score=('score','median'))
            s['weighted'] = 100*s['positive']/s['reviews'].where(s['reviews'] > 0)
            for c in self.metrics.values():
                if c in d.columns and c not in s.columns:
                    s[c] = g[c].mean()
            self.stats[role] = s
            t = d[[role,'appID']].merge(genres, on='appID')
            self.counts[role] = t.groupby([role,'genres'])['appID'].nunique().unstack(fill_value=0).reindex(index=s.index, columns=self.genres, fill_value=0)
        self.custom_companies = {role: set() for role in self.stats}
        self.controls = QWidget()

        self.controls.setMinimumWidth(210)
        self.controls.setMaximumWidth(260)

        self.controls.setSizePolicy(
            QSizePolicy.Policy.Preferred,
            QSizePolicy.Policy.Maximum
        )

        layout = QVBoxLayout(self.controls)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(8)

        # Controls heading
        heading = QLabel("Visualization Controls")
        heading.setStyleSheet(
            "font-size: 14px; font-weight: bold;"
        )
        layout.addWidget(heading)

        # Minimum games
        self.minimum = QSpinBox()
        self.minimum.setRange(1, 10000)
        self.minimum.setValue(15)

        # Maximum companies
        self.maximum = QSpinBox()
        self.maximum.setRange(1, 100)
        self.maximum.setValue(30)

        # Minimum total reviews across the company catalog
        self.min_reviews = QSlider(Qt.Orientation.Horizontal)
        self.min_reviews.setRange(0, 100000)
        self.min_reviews.setSingleStep(100)
        self.min_reviews.setPageStep(1000)
        self.min_reviews.setValue(1000)
        self.min_reviews.setTracking(False)
        self.review_label = QLabel("Minimum reviews: 1,000")

        # Company selection
        self.mode = QComboBox()
        self.mode.addItems([
            "Recognizable companies",
            "Largest catalogs",
            "Highest rated",
            "Custom selection"
        ])

        # Company type displayed in the bottom scatter plot
        self.scatter_mode = QComboBox()
        self.scatter_mode.addItem("Developers", "developers")
        self.scatter_mode.addItem("Publishers", "publishers")

        # Quality metric
        self.metric = QComboBox()
        self.metric.addItems(self.metrics)

        # Additional options
        self.log = QCheckBox("Log X")
        self.log.setChecked(True)

        self.box = QCheckBox("Box select")

        reset = QPushButton("Reset selection")

        # Stack labels above their respective controls
        for label, widget in [
            ("Minimum games", self.minimum),
            ("Maximum companies", self.maximum),
            ("Company selection", self.mode),
            ("Bottom graph", self.scatter_mode),
            ("Quality metric", self.metric)
        ]:
            layout.addWidget(QLabel(label))
            layout.addWidget(widget)

        self.custom_button = QPushButton("Choose companies...")
        self.custom_button.hide()
        self.custom_button.clicked.connect(self.choose_companies)
        layout.addWidget(self.custom_button)
        self.custom_summary = QLabel("")
        self.custom_summary.setWordWrap(True)
        self.custom_summary.hide()
        layout.addWidget(self.custom_summary)

        layout.addWidget(self.review_label)
        layout.addWidget(self.min_reviews)

        layout.addSpacing(10)
        layout.addWidget(self.log)
        layout.addWidget(self.box)
        layout.addWidget(reset)
        self.more_info = QPushButton("See more info")
        self.more_info.hide()
        layout.addWidget(self.more_info)
        self.more_info.clicked.connect(self.open_selected_analysis)

        layout.addStretch(1)

        for widget in [self.minimum,self.maximum]: widget.valueChanged.connect(self.initial_overview)
        self.mode.currentIndexChanged.connect(self.change_company_mode)
        self.metric.currentIndexChanged.connect(self.initial_overview)
        self.scatter_mode.currentIndexChanged.connect(self.change_scatter_role)
        self.min_reviews.sliderMoved.connect(self.update_review_label)
        self.min_reviews.valueChanged.connect(self.update_min_reviews)
        self.log.toggled.connect(self.initial_overview)
        self.box.toggled.connect(self.toggle_box)
        reset.clicked.connect(self.reset_selection)
        self.cids = [self.canvas.mpl_connect('motion_notify_event',self.hover), self.canvas.mpl_connect('button_press_event',self.click), self.canvas.mpl_connect('pick_event',self.pick)]
        self.initial_overview()

    def change_scatter_role(self, *_):
        # Clear company selection so the new plot is not dimmed.
        self.selected.clear()
        self.initial_overview()

    def update_review_label(self, value):
        self.review_label.setText(f"Minimum reviews: {value:,}")

    def update_min_reviews(self, value):
        self.update_review_label(value)
        self.initial_overview()

    def change_company_mode(self, *_):
        custom = self.mode.currentIndex() == 3
        self.custom_button.setVisible(custom)
        self.custom_summary.setVisible(custom)
        self.maximum.setEnabled(not custom)
        self.initial_overview()
        if custom and not any(self.custom_companies.values()):
            self.choose_companies()

    def choose_companies(self):
        dialog = QDialog(self.controls)
        dialog.setWindowTitle("Choose visible companies")
        dialog.resize(650, 650)
        layout = QVBoxLayout(dialog)
        layout.addWidget(QLabel("Choose companies in either tab. Minimum game and review filters still apply."))
        tabs = QTabWidget()
        layout.addWidget(tabs)
        lists = {}

        def make_tab(role):
            page = QWidget()
            panel = QVBoxLayout(page)
            search = QLineEdit()
            search.setPlaceholderText(f"Search {role}...")
            panel.addWidget(search)
            listing = QListWidget()
            lists[role] = listing
            panel.addWidget(listing)
            count = QLabel()
            panel.addWidget(count)
            buttons = QHBoxLayout()
            select_all = QPushButton("Select search results")
            clear = QPushButton("Clear selection")
            buttons.addWidget(select_all)
            buttons.addWidget(clear)
            panel.addLayout(buttons)
            for name in sorted(self.stats[role].index, key=str.casefold):
                row = self.stats[role].loc[name]
                item = QListWidgetItem(f"{name} ({int(row.game_count):,} games)")
                item.setData(Qt.ItemDataRole.UserRole, name)
                item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
                item.setCheckState(Qt.CheckState.Checked if name in self.custom_companies[role] else Qt.CheckState.Unchecked)
                listing.addItem(item)

            def update_count(*_):
                n = sum(listing.item(i).checkState() == Qt.CheckState.Checked for i in range(listing.count()))
                count.setText(f"{n:,} selected")

            def filter_items(query):
                query = query.strip().casefold()
                for i in range(listing.count()):
                    item = listing.item(i)
                    item.setHidden(query not in item.data(Qt.ItemDataRole.UserRole).casefold())

            def bulk(check, visible_only):
                listing.blockSignals(True)
                try:
                    for i in range(listing.count()):
                        item = listing.item(i)
                        if not visible_only or not item.isHidden():
                            item.setCheckState(check)
                finally:
                    listing.blockSignals(False)
                update_count()

            search.textChanged.connect(filter_items)
            listing.itemChanged.connect(update_count)
            select_all.clicked.connect(lambda: bulk(Qt.CheckState.Checked, True))
            clear.clicked.connect(lambda: bulk(Qt.CheckState.Unchecked, False))
            update_count()
            tabs.addTab(page, role.title())

        for role in ('publishers', 'developers'):
            make_tab(role)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Apply | QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QDialogButtonBox.StandardButton.Apply).clicked.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        layout.addWidget(buttons)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            for role, listing in lists.items():
                self.custom_companies[role] = {
                    listing.item(i).data(Qt.ItemDataRole.UserRole)
                    for i in range(listing.count())
                    if listing.item(i).checkState() == Qt.CheckState.Checked
                }
            self.initial_overview()
        dialog.deleteLater()

    def subset(self, role):
        s = self.stats[role]
        s = s[
            (s.game_count >= self.minimum.value()) &
            (s.reviews >= self.min_reviews.value())
        ]
        if self.mode.currentIndex() == 3:
            return s[s.index.isin(self.custom_companies[role])].sort_values('game_count', ascending=False)
        if self.mode.currentIndex() == 0:
            names = {n.casefold() for n in self.recognizable[role]}
            s = s[s.index.str.casefold().isin(names)]
        key = 'weighted' if self.mode.currentIndex() == 2 else 'game_count'
        return s.sort_values(key, ascending=False).head(self.maximum.value())

    def initial_overview(self, *_):
        if self.mode.currentIndex() == 3:
            self.custom_summary.setText("\n".join(
                f"{role.title()}: {len(self.subset(role)):,} of {len(self.custom_companies[role]):,} visible"
                for role in ('publishers', 'developers')
            ))
        if self.selector is not None:
            self.selector.set_active(False); self.selector.disconnect_events()
        self.fig.clear()
        self.fig.set_layout_engine('constrained')
        gs = self.fig.add_gridspec(3,2,height_ratios=[1.2,.18,1])
        self.axs = [self.fig.add_subplot(gs[0,0]),self.fig.add_subplot(gs[0,1])]
        legend_ax = self.fig.add_subplot(gs[1,:]); legend_ax.axis('off')
        self.scatter_ax = self.fig.add_subplot(gs[2,:])
        self.bars, self.legend_map, self.tips = {}, {}, {}
        from matplotlib.patches import Patch
        for role, ax in zip(['publishers','developers'],self.axs):
            s = self.subset(role)
            if self.mode.currentIndex() != 3:
                s = s.head(12)
            counts = self.counts[role].reindex(s.index)
            shares = counts.div(counts.sum(axis=1).replace(0,np.nan),axis=0).fillna(0)*100
            y = np.arange(len(s)); left = np.zeros(len(s))
            for genre in self.genres:
                vals = shares[genre].to_numpy()
                bars = ax.barh(y,vals,left=left,color=self.colors[genre],height=.75)
                for i,p in enumerate(bars):
                    name = s.index[i]
                    self.bars[p] = (role,name,genre,counts.loc[name,genre],vals[i],s.loc[name,'game_count'])
                left += vals
            ax.set_yticks(y,[f'{n} ({s.loc[n,"game_count"]})' for n in s.index],fontsize=8)
            ax.invert_yaxis(); ax.set_xlim(0,100); ax.set_xlabel('Genre assignments (%)'); ax.set_title(role.title()+' by Genre')
            if s.empty: ax.text(.5,.5,'No matching companies',transform=ax.transAxes,ha='center')
        legend = legend_ax.legend(handles=[Patch(color=self.colors[g],label=g) for g in self.genres],loc='center',ncol=5,fontsize=8,frameon=False)
        for p,t,g in zip(legend.get_patches(),legend.get_texts(),self.genres):
            for artist in (p,t): artist.set_picker(True); self.legend_map[artist]=g
        metric = self.metrics[self.metric.currentText()]
        self.scatter_role = self.scatter_mode.currentData()
        s = self.subset(self.scatter_role).dropna(subset=[metric])
        role_label = 'Developer' if self.scatter_role == 'developers' else 'Publisher'
        activity = 'developed' if self.scatter_role == 'developers' else 'published'
        self.scatter_data = s
        self.scatter = self.scatter_ax.scatter(s.game_count,s[metric],s=48,edgecolors='black',linewidths=.4)
        if self.log.isChecked(): self.scatter_ax.set_xscale('log')
        self.scatter_ax.set_xlabel(f'Number of games {activity}'); self.scatter_ax.set_ylabel(self.metric.currentText()); self.scatter_ax.set_title(f'{role_label} Quality vs. Quantity')
        self.scatter_ax.grid(alpha=.2)
        if len(s):
            self.scatter_ax.axvline(s.game_count.median(),ls=':',color='gray',alpha=.5)
            self.scatter_ax.axhline(s[metric].median(),ls=':',color='gray',alpha=.5)
        else: self.scatter_ax.text(.5,.5,f'No matching {self.scatter_role} with metric data',transform=self.scatter_ax.transAxes,ha='center')
        for ax in [*self.axs,self.scatter_ax]:
            tip = ax.annotate('',xy=(0,0),xytext=(10,12),textcoords='offset points',bbox=dict(boxstyle='round',fc='white',alpha=.95),fontsize=8,zorder=20)
            tip.set_visible(False); self.tips[ax]=tip
        self.selector = RectangleSelector(self.scatter_ax,self.select_rectangle,button=[1],minspanx=5,minspany=5,spancoords='pixels',useblit=False)
        self.toggle_box(self.box.isChecked())
        self.fig.suptitle('Publisher & Developer Analysis')
        self.highlight()

    def highlight(self):
        visible = {(role, name) for role, name, *_ in self.bars.values()}
        visible.update((self.scatter_role, name) for name in self.scatter_data.index)
        self.selected.intersection_update(visible)
        self.more_info.setVisible(len(self.selected) == 1)
        if len(self.selected) == 1:
            role, name = next(iter(self.selected))
            self.more_info.setToolTip(f"See more info: {name} ({role})")
        for p,(role,name,genre,*_) in self.bars.items():
            p.set_alpha((.12 if genre in self.muted else 1)*(.2 if self.selected and (role,name) not in self.selected else 1))
        for artist,g in self.legend_map.items(): artist.set_alpha(.25 if g in self.muted else 1)
        self.scatter.set_facecolors([('#e69f00' if (self.scatter_role,n) in self.selected else '#4477aa') for n in self.scatter_data.index] or ['#4477aa'])
        self.scatter.set_alpha(np.array([1 if not self.selected or (self.scatter_role,n) in self.selected else .15 for n in self.scatter_data.index]) if len(self.scatter_data) else 1)
        self.canvas.draw_idle()

    def hit(self,event):
        if event.inaxes == self.scatter_ax:
            found, info = self.scatter.contains(event)
            if found and len(info['ind']):
                inds = info['ind']; xy = self.scatter_ax.transData.transform(self.scatter.get_offsets()[inds]); i = inds[np.argmin(np.sum((xy-[event.x,event.y])**2,axis=1))]
                name = self.scatter_data.index[i]; row = self.scatter_data.iloc[i]; metric = self.metrics[self.metric.currentText()]
                return (self.scatter_role,name,(row.game_count,row[metric]),f'{name}\nGames: {row.game_count}\n{self.metric.currentText()}: {row[metric]:.2f}\nReviews: {row.reviews:,.0f}')
        elif event.inaxes in self.axs:
            for p,(role,name,genre,count,share,total) in self.bars.items():
                if p.axes == event.inaxes and p.get_width()>0 and p.contains(event)[0]:
                    return (role,name,(event.xdata,event.ydata),f'{name}\n{genre}: {count} games\nGenre assignment share: {share:.1f}%\nCatalog: {total} games')
        return None

    def hover(self,event):
        hit = self.hit(event)
        changed = any(t.get_visible() for t in self.tips.values())
        for t in self.tips.values(): t.set_visible(False)
        if hit:
            tip = self.tips[event.inaxes]; tip.xy=hit[2]; tip.set_text(hit[3]); tip.set_visible(True)
            tip.set_position((-10 if event.x > event.inaxes.bbox.x0+event.inaxes.bbox.width*.65 else 10,12))
            tip.set_ha('right' if event.x > event.inaxes.bbox.x0+event.inaxes.bbox.width*.65 else 'left'); changed=True
        if changed: self.canvas.draw_idle()

    def click(self,event):
        if event.button != 1 or (self.box.isChecked() and event.inaxes == self.scatter_ax): return
        hit = self.hit(event)
        if hit:
            key = hit[:2]
            if event.dblclick:
                self.drilldown(*key)
                return
            if event.key in ('control','ctrl','shift'): self.selected.symmetric_difference_update({key})
            else: self.selected = set() if self.selected == {key} else {key}
            self.highlight()

    def pick(self,event):
        g = self.legend_map.get(event.artist)
        if g is not None: self.muted.symmetric_difference_update({g}); self.highlight()

    def toggle_box(self,enabled):
        if self.selector is not None: self.selector.set_active(enabled)

    def select_rectangle(self,a,b):
        if None in (a.xdata,a.ydata,b.xdata,b.ydata): return
        s=self.scatter_data; metric=self.metrics[self.metric.currentText()]
        mask=s.game_count.between(*sorted([a.xdata,b.xdata])) & s[metric].between(*sorted([a.ydata,b.ydata]))
        self.selected={(self.scatter_role,n) for n in s.index[mask]}; self.highlight()

    def reset_selection(self):
        self.selected.clear(); self.muted.clear(); self.highlight()

    def open_selected_analysis(self):
        if len(self.selected) == 1:
            self.company_analysis(*next(iter(self.selected)))

    def company_analysis(self, role, name):
        if self.analysis_dialog is not None:
            self.analysis_dialog.close()
        d = self.games[role].loc[self.games[role][role] == name].copy()
        dialog = QDialog(self.controls)
        dialog.setWindowTitle(f'{name} — Company Analysis')
        dialog.resize(950, 720)
        layout = QVBoxLayout(dialog)
        layout.addWidget(QLabel(f'{name} | {len(d):,} unique games'))
        metric = QComboBox()
        metric.addItem('Annual game releases', 'count')
        metric.addItem('Mean game positivity (%)', 'score')
        metric.addItem('Review-weighted positivity (%)', 'weighted')
        for label, col in [('Mean playtime (minutes)', 'average_playtime_forever'),
                           ('Mean peak CCU', 'peak_ccu'),
                           ('Mean recommendations', 'recommendations')]:
            if col in d.columns:
                metric.addItem(label, col)
        layout.addWidget(QLabel('Performance metric by release year'))
        layout.addWidget(metric)
        fig = Figure(figsize=(9, 6), layout='constrained')
        canvas = FigureCanvasQTAgg(fig)
        layout.addWidget(NavigationToolbar2QT(canvas, dialog))
        layout.addWidget(canvas, 1)
        quality_ax, trend_ax = fig.subplots(2, 1)
        if 'release_date' in d.columns:
            raw = d['release_date']
            try:
                dates = pd.to_datetime(raw, errors='coerce', format='mixed', utc=True)
                if not dates.notna().any():
                    dates = pd.to_datetime(raw, errors='coerce', utc=True)
            except (TypeError, ValueError):
                dates = pd.to_datetime(raw, errors='coerce', utc=True)
            d['year'] = dates.dt.year
        else:
            d['year'] = np.nan
        rated = d.dropna(subset=['score']).reset_index(drop=True)
        scores = rated['score']
        if len(scores):
            quality_ax.boxplot(scores.to_numpy(), vert=False, widths=.35,
                               showfliers=False, patch_artist=True,
                               boxprops={'facecolor':'#aac5df'},
                               medianprops={'color':'#d97706','linewidth':2})
            jitter = np.random.default_rng(42).uniform(-.12, .12, len(scores))
            q1, q3 = scores.quantile([.25, .75])
            iqr = q3 - q1
            outliers = ((scores < q1 - 1.5*iqr) | (scores > q3 + 1.5*iqr)).to_numpy()
            points = quality_ax.scatter(scores, 1+jitter,
                s=np.where(outliers, 30, 12), alpha=.65,
                c=np.where(outliers, '#d97706', '#4477aa'), picker=5)
            tip = quality_ax.annotate('', xy=(0, 0), xytext=(10, 12),
                textcoords='offset points', fontsize=9, zorder=20,
                bbox=dict(boxstyle='round', fc='white', alpha=.95))
            tip.set_visible(False)
            tip.set_in_layout(False)

            def hover_game(event):
                if event.inaxes == quality_ax:
                    found, info = points.contains(event)
                    if found and len(info['ind']):
                        inds = info['ind']
                        xy = quality_ax.transData.transform(points.get_offsets()[inds])
                        i = inds[np.argmin(np.sum((xy - [event.x, event.y])**2, axis=1))]
                        row = rated.iloc[i]
                        name = row.get('name', None)
                        if pd.isna(name) or not str(name).strip():
                            name = f"App ID: {row['appID']}"
                        tip.xy = tuple(points.get_offsets()[i])
                        year = str(int(row['year'])) if pd.notna(row['year']) else "Unknown"
                        tip.set_text(f"{name}\nRelease year: {year}\nPositive reviews: {row['score']:.1f}%\nTotal reviews: {row['reviews']:,.0f}" + ('\nOutlier' if outliers[i] else ''))
                        right = event.x > quality_ax.bbox.x0 + quality_ax.bbox.width*.65
                        tip.set_position((-10 if right else 10, 12))
                        tip.set_ha('right' if right else 'left')
                        tip.set_visible(True)
                        canvas.draw_idle()
                        return
                if tip.get_visible():
                    tip.set_visible(False)
                    canvas.draw_idle()

            canvas.mpl_connect('motion_notify_event', hover_game)
            quality_ax.set_yticks([])
            quality_ax.set_xlim(-2,102)
            quality_ax.set_title(f'Game quality distribution | {len(scores):,} rated games | Median: {scores.median():.1f}%')
        else:
            quality_ax.text(.5,.5,'No reviewed games',ha='center',transform=quality_ax.transAxes)
            quality_ax.set_title('Game quality distribution')
        quality_ax.set_xlabel('Positive reviews (%) per game')
        quality_ax.grid(axis='x',alpha=.2)
        dated = d.dropna(subset=['year']).copy()
        dated['year'] = dated['year'].astype(int)

        trend_line = None
        trend_tip = None

        def redraw_trend(*_):
            nonlocal trend_line, trend_tip
            trend_ax.clear()
            trend_line = None
            col = metric.currentData()
            if not dated.empty:
                g = dated.groupby('year')
                if col == 'count':
                    values = g['appID'].nunique()
                elif col == 'weighted':
                    totals = g[['positive','reviews']].sum()
                    values = 100*totals.positive/totals.reviews.where(totals.reviews>0)
                else:
                    values = g[col].mean()
                years = range(int(dated.year.min()), int(dated.year.max())+1)
                values = values.reindex(years, fill_value=0 if col=='count' else np.nan)
                if values.notna().any():
                    trend_line, = trend_ax.plot(values.index, values.values, marker='o', color='#4477aa', picker=5)
                else:
                    trend_ax.text(.5,.5,'No metric data',ha='center',transform=trend_ax.transAxes)
            else:
                trend_ax.text(.5,.5,'No valid release dates',ha='center',transform=trend_ax.transAxes)
            trend_ax.set_title('Company performance by release year')
            trend_ax.set_xlabel('Game release year')
            trend_ax.set_ylabel(metric.currentText())
            if col in ('score','weighted'): trend_ax.set_ylim(0,100)
            trend_ax.grid(alpha=.2)
            from matplotlib.ticker import MaxNLocator
            trend_ax.xaxis.set_major_locator(MaxNLocator(integer=True))
            trend_tip = trend_ax.annotate('', xy=(0, 0), xytext=(10, 12),
                textcoords='offset points', fontsize=9, zorder=20,
                bbox=dict(boxstyle='round', fc='white', alpha=.95))
            trend_tip.set_visible(False)
            trend_tip.set_in_layout(False)
            canvas.draw_idle()

        def hover_trend(event):
            if trend_tip is None:
                return
            if event.inaxes == trend_ax and trend_line is not None:
                found, info = trend_line.contains(event)
                if found and len(info['ind']):
                    xy = trend_line.get_xydata()
                    inds = np.asarray(info['ind'], dtype=int)
                    inds = inds[np.isfinite(xy[inds]).all(axis=1)]
                    if len(inds):
                        pixels = trend_ax.transData.transform(xy[inds])
                        distances = np.sum((pixels - [event.x, event.y])**2, axis=1)
                        nearest = np.argmin(distances)
                        if distances[nearest] <= 10**2:
                            year, value = xy[inds[nearest]]
                            col = metric.currentData()
                            formatted = (f'{value:,.0f}' if col == 'count' else
                                         f'{value:.2f}%' if col in ('score', 'weighted') else
                                         f'{value:,.2f}')
                            trend_tip.xy = (year, value)
                            trend_tip.set_text(f'Release year: {int(year)}\n{metric.currentText()}: {formatted}')
                            right = event.x > trend_ax.bbox.x0 + trend_ax.bbox.width*.65
                            trend_tip.set_position((-10 if right else 10, 12))
                            trend_tip.set_ha('right' if right else 'left')
                            trend_tip.set_visible(True)
                            canvas.draw_idle()
                            return
            if trend_tip.get_visible():
                trend_tip.set_visible(False)
                canvas.draw_idle()

        canvas.mpl_connect('motion_notify_event', hover_trend)
        metric.currentIndexChanged.connect(redraw_trend)
        redraw_trend()
        layout.addWidget(QLabel('Ratings and engagement are current dataset values grouped by release year, not historical measurements.'))
        self.analysis_dialog = dialog
        dialog.show()

    def drilldown(self,role,name):
        d=self.games[role]; d=d[d[role]==name].copy()
        cols=[c for c in ['name','appID','score','reviews','recommendations','peak_ccu','price','release_date'] if c in d.columns]
        dialog=QDialog(self.controls); dialog.setWindowTitle(name+' — Game Catalog'); dialog.resize(850,500)
        layout=QVBoxLayout(dialog); layout.addWidget(QLabel(f'{len(d)} unique games. Click a column header to sort.'))
        table=QTableWidget(len(d),len(cols)); table.setHorizontalHeaderLabels(cols)
        for i,values in enumerate(d[cols].itertuples(index=False,name=None)):
            for j,v in enumerate(values):
                item=QTableWidgetItem()
                if pd.isna(v): item.setText('N/A')
                elif isinstance(v,(int,float,np.number)): item.setData(Qt.ItemDataRole.DisplayRole,round(float(v),2))
                else: item.setText(str(v))
                table.setItem(i,j,item)
        table.setSortingEnabled(True); table.resizeColumnsToContents(); layout.addWidget(table)
        self.dialog=dialog; dialog.show()

    def disconnect(self):
        if self.analysis_dialog is not None: self.analysis_dialog.close()
        for cid in self.cids: self.canvas.mpl_disconnect(cid)
        if self.selector is not None: self.selector.set_active(False); self.selector.disconnect_events()
        if self.dialog is not None: self.dialog.close()
        self.controls.deleteLater()
