# Gabriel

import pandas as pd
import matplotlib.pyplot as plt

class Publishing:
    def __init__(self, data, fig):
        self.data = data
        self.fig = fig
        self.axs = None
        self.initial_overview()

    def initial_overview(self):
        print("publishing")