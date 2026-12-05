import sys
import pandas as pd
import matplotlib.pyplot as plt
from PyQt6.QtWidgets import QApplication

from window import Window

if (__name__ == "__main__"):
    print("Please wait for the dataset to load")

    # You may have to install required packages to read from the online database
    # pip install huggingface_hub pyarrow fastparquet
    # reading can also take a while...
    df = pd.read_parquet("hf://datasets/FronkonGames/steam-games-dataset/data/train-00000-of-00001.parquet")

    app = QApplication(sys.argv)
    window = Window(df) # see window.py for main implementation
    window.show()
    sys.exit(app.exec())