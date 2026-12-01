# Gabriel
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt

class Publishing:
    def __init__(self, data, fig):
        self.data = data
        self.fig = fig
        self.axs = None
        self.initial_overview()

    def initial_overview(self):
        df = self.data[["publishers", "developers", "genres", "appID"]].copy()
        df = df.dropna(subset=["genres"])

        df = df.explode("genres")
        df["genres"] = df["genres"].astype(str).str.strip()
        df = df[df["genres"] != ""]

        top_genres = df["genres"].value_counts().head(10).index.tolist()

        recognizable = {
            "publishers": [
                "Valve", "Valve Corporation",
                "Electronic Arts", "EA",
                "Ubisoft", "Ubisoft Entertainment",
                "Activision",
                "Bethesda Softworks",
                "Rockstar Games",
                "2K",
                "SEGA",
                "Bandai Namco Entertainment",
                "Square Enix",
                "Warner Bros. Games",
                "Sony Interactive Entertainment",
                "Devolver Digital",
                "Paradox Interactive",
                "THQ Nordic"
            ],
            "developers": [
                "Valve", "Valve Corporation",
                "Rockstar North", "Rockstar Games",
                "CD Projekt Red", "CD PROJEKT RED",
                "FromSoftware", "FromSoftware, Inc.",
                "Larian Studios",
                "Bethesda Game Studios",
                "Ubisoft",
                "Capcom",
                "Klei Entertainment",
                "Supergiant Games",
                "Remedy Entertainment",
                "ConcernedApe",
                "Respawn Entertainment",
                "Arkane Studios",
                "Obsidian Entertainment",
                "Firaxis Games",
                "Mojang Studios"
            ]
        }

        # --------------------------------------------------
        # TOP SECTION: NORMALIZED PUBLISHER/DEVELOPER CHARTS
        # --------------------------------------------------

        def create_data(column):
            temp = df.dropna(subset=[column]).copy()
            temp = temp.explode(column)

            temp[column] = temp[column].astype(str).str.strip()
            temp = temp[temp[column] != ""]

            # Keep recognizable companies
            temp = temp[temp[column].isin(recognizable[column])]

            # Rank companies by total catalog size
            ranked = (
                temp.groupby(column)["appID"]
                .nunique()
                .sort_values(ascending=False)
            )

            top_entities = ranked.head(12).index.tolist()

            # Filter to selected companies and genres
            filtered = temp[
                temp[column].isin(top_entities) &
                temp["genres"].isin(top_genres)
            ]

            genre_counts = filtered.groupby(
                [column, "genres"]
            )["appID"].nunique().unstack(fill_value=0)

            genre_counts = genre_counts.reindex(
                index=top_entities,
                columns=top_genres,
                fill_value=0
            )

            # Normalize to percentages
            normalized = genre_counts.div(
                genre_counts.sum(axis=1).replace(0, 1),
                axis=0
            ) * 100

            totals = ranked.reindex(top_entities).fillna(0).astype(int)

            return normalized, totals

        publisher_data, publisher_totals = create_data("publishers")
        developer_data, developer_totals = create_data("developers")

        # Clear shared figure
        self.fig.clear()

        # --------------------------------------------------
        # MANUAL LAYOUT: TOP CHARTS
        # --------------------------------------------------

        self.axs = [
            self.fig.add_axes([0.28, 0.62, 0.23, 0.29]),  # Publisher
            self.fig.add_axes([0.74, 0.62, 0.23, 0.29])   # Developer
        ]

        cmap = plt.get_cmap("tab20")

        genre_colors = {
            genre: cmap(i % 20)
            for i, genre in enumerate(top_genres)
        }

        def plot_stacked_bars(ax, data, totals, title):
            y_positions = np.arange(len(data.index))
            left = np.zeros(len(data.index))

            for genre in top_genres:
                values = data[genre].values

                ax.barh(
                    y_positions,
                    values,
                    left=left,
                    color=genre_colors[genre],
                    label=genre,
                    height=0.75
                )

                # Percentage labels for larger segments
                for i, value in enumerate(values):
                    if value >= 8:
                        ax.text(
                            left[i] + value / 2,
                            i,
                            f"{value:.0f}%",
                            ha="center",
                            va="center",
                            fontsize=6
                        )

                left += values

            # Company names and catalog sizes
            labels = [
                f"{name} ({totals.loc[name]:,})"
                for name in data.index
            ]

            ax.set_yticks(y_positions)
            ax.set_yticklabels(labels, fontsize=7)
            ax.tick_params(axis="y", pad=3)

            ax.set_xlim(0, 100)
            ax.set_xticks(np.arange(0, 101, 20))
            ax.set_xlabel("Genre Share (%)", fontsize=8)
            ax.set_title(title, fontsize=11)

            ax.grid(axis="x", linestyle="--", alpha=0.3)
            ax.set_axisbelow(True)
            ax.invert_yaxis()

        plot_stacked_bars(
            self.axs[0],
            publisher_data,
            publisher_totals,
            "Publisher Genre Composition"
        )

        plot_stacked_bars(
            self.axs[1],
            developer_data,
            developer_totals,
            "Developer Genre Composition"
        )

        # Shared legend for top charts
        handles, labels = self.axs[0].get_legend_handles_labels()

        self.fig.legend(
            handles,
            labels,
            loc="upper center",
            bbox_to_anchor=(0.5, 0.56),
            ncol=5,
            fontsize=8,
            frameon=False
        )

                # --------------------------------------------------
        # BOTTOM SECTION: DEVELOPER QUALITY VS QUANTITY
        # --------------------------------------------------

        ax_scatter = self.fig.add_axes([0.15, 0.08, 0.80, 0.37])

        if {"positive", "negative"}.issubset(self.data.columns):

            dev_df = self.data[
                ["developers", "appID", "positive", "negative"]
            ].copy()

            dev_df = dev_df.dropna(subset=["developers", "appID"])
            dev_df = dev_df.explode("developers")

            dev_df["developers"] = (
                dev_df["developers"].astype(str).str.strip()
            )

            dev_df = dev_df[dev_df["developers"] != ""]

            dev_df["positive"] = pd.to_numeric(
                dev_df["positive"], errors="coerce"
            ).fillna(0)

            dev_df["negative"] = pd.to_numeric(
                dev_df["negative"], errors="coerce"
            ).fillna(0)

            # Prevent duplicate developer-game entries
            dev_df = dev_df.drop_duplicates(
                subset=["developers", "appID"]
            )

            # Aggregate developer statistics
            dev_stats = dev_df.groupby("developers").agg(
                game_count=("appID", "nunique"),
                positive=("positive", "sum"),
                negative=("negative", "sum")
            )

            # Calculate positive review percentage
            total_reviews = (
                dev_stats["positive"] + dev_stats["negative"]
            )

            dev_stats["quality"] = (
                dev_stats["positive"] /
                total_reviews.replace(0, np.nan)
            ) * 100

            # Filter out small catalogs and developers
            # with no reviews
            dev_stats = dev_stats[
                (dev_stats["game_count"] >= 15) &
                (total_reviews > 0)
            ].dropna(subset=["quality"])

            # Only display the 30 largest developers
            dev_stats = dev_stats.sort_values(
                "game_count", ascending=False
            ).head(30)

            # Scatter plot with fixed marker size
            ax_scatter.scatter(
                dev_stats["game_count"],
                dev_stats["quality"],
                s=45,
                alpha=0.65,
                edgecolors="black",
                linewidths=0.4
            )

            # Label only the 10 largest developers
            labeled_devs = dev_stats.head(10)

            for name, row in labeled_devs.iterrows():
                ax_scatter.annotate(
                    name,
                    (row["game_count"], row["quality"]),
                    xytext=(5, 4),
                    textcoords="offset points",
                    fontsize=8
                )

            # Log scale to spread out lower game counts
            ax_scatter.set_xscale("log")

            ax_scatter.set_xlabel(
                "Number of Games Developed (Log Scale)"
            )

            ax_scatter.set_ylabel(
                "Positive Reviews (%)"
            )

            ax_scatter.set_ylim(0, 100)

            ax_scatter.set_title(
                "Developer Quality vs. Quantity",
                fontsize=13,
                pad=10
            )

            ax_scatter.grid(
                linestyle="--",
                alpha=0.3
            )

            # Median reference lines
            median_games = dev_stats["game_count"].median()
            median_quality = dev_stats["quality"].median()

            ax_scatter.axhline(
                median_quality,
                linestyle="--",
                alpha=0.6,
                label=f"Median quality ({median_quality:.1f}%)"
            )

            ax_scatter.axvline(
                median_games,
                linestyle=":",
                alpha=0.6,
                label=f"Median games ({median_games:.0f})"
            )

            ax_scatter.legend(
                fontsize=8,
                loc="lower right"
            )

        else:
            ax_scatter.text(
                0.5, 0.5,
                "Quality vs. Quantity unavailable:\n"
                "Review columns not found.",
                ha="center",
                va="center"
            )

            ax_scatter.axis("off")

        # --------------------------------------------------
        # OVERALL TITLE
        # --------------------------------------------------

        self.fig.suptitle(
            "Publisher & Developer Analysis",
            fontsize=16,
            y=0.98
        )