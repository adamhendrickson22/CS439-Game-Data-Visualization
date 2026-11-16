# Adam

import pandas as pd
import matplotlib.pyplot as plt

class GamesPlayed:
    data: pd.DataFrame

    def __init__(self, data):
        self.data = data
        self.initial_overview()

    def initial_overview(self):
        print(self.data)
        print("games_played")