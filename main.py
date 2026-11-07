import pandas as pd
import matplotlib.pyplot as plt

from publishing import Publishing
from playtime import Playtime
from games_played import GamesPlayed
from recieved import Recieved
from developers import Developers

if (__name__ == "__main__"):
    print("main class")

    df: pd.DataFrame = {}

    # handle ui and whatnot to choose what class to construct/draw
    publishing = Publishing(df)

    fig, axs = plt.subplots(1, 1)
    plt.show()