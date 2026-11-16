# Adam
import pandas as pd
import matplotlib.pyplot as plt

class GamesPlayed:
    def __init__(self, data, fig):
        self.data = data
        self.fig = fig
        self.axs = None
        self.initial_overview()

    def initial_overview(self):
        print("games_played")

        layout = [
            ["top", "top"],
            ["bottom_left", "bottom_right"]
        ]

        self.axs = self.fig.subplot_mosaic(layout)

        self.axs["top"].set_title("User Engagement")
        self.axs["bottom_left"].set_title("Relevancy by Playtime")
        self.axs["bottom_right"].set_title("Relevancy by Category")