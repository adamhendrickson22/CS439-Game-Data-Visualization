# Gabriel

import pandas as pd
import matplotlib.pyplot as plt

class Publishing:
    data: pd.DataFrame

    def __init__(self, data):
        if (data): self.data = data
        self.initial_overview()
    
    def initial_overview(self):
        print("publishing")