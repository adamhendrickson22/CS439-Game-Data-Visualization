import sys
import pandas as pd
import matplotlib.pyplot as plt
from PyQt6.QtWidgets import QApplication

from window import Window

if (__name__ == "__main__"):
    print("Please wait for the dataset to load")

    # You may have to install required packages to read from the online database
    # pip install huggingface_hub pyarrow fastparquet
    # alternatively, you can create a virtualenvironment and install dependencies, i.e.
    # python -m venv venv
    # source venv/bin/activate  # On Windows: venv\Scripts\activate
    # pip install -r requirements.txt
    # reading can also take a while...
    # NOTE: requires python > 3.12 due to syntax
    df = pd.read_parquet("hf://datasets/FronkonGames/steam-games-dataset/data/train-00000-of-00001.parquet")

    app = QApplication(sys.argv)
    window = Window(df) # see window.py for main implementation
    window.show()
    sys.exit(app.exec())