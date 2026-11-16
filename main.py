import pandas as pd
import matplotlib.pyplot as plt

from publishing import Publishing
from playtime import Playtime
from games_played import GamesPlayed
from recieved import Recieved
from developers import Developers

if (__name__ == "__main__"):
    print("main class")


    # You may have to install required packages to read from the online database
    # pip install huggingface_hub pyarrow fastparquet
    # reading can also take a while...
    df = pd.read_parquet("hf://datasets/FronkonGames/steam-games-dataset/data/train-00000-of-00001.parquet")

    # Handle ui and whatnot to choose what class to construct/draw
    publishing = GamesPlayed(df)

    fig, axs = plt.subplots(1, 1)
    plt.show()