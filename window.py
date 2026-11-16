import matplotlib.pyplot as plt
from matplotlib.backends.backend_qtagg import FigureCanvas
from PyQt6.QtWidgets import QWidget, QPushButton, QVBoxLayout, QHBoxLayout

from publishing import Publishing
from playtime import Playtime
from games_played import GamesPlayed
from recieved import Recieved
from developers import Developers

class Window(QWidget):
    def __init__(self, df):
        super().__init__()
        self.df = df
        self.setWindowTitle("Data Vis")
        self.resize(1280, 720)

        main_layout = QVBoxLayout(self)
        button_layout = QHBoxLayout()

        # we can clean up the layout later, this is just to swap between them
        self.button_games_played = QPushButton("Games Played")
        self.button_playtime = QPushButton("Playtime")
        self.button_publishing = QPushButton("Publishing")
        self.button_developers = QPushButton("Developers")
        self.button_recieved = QPushButton("Recieved")
    
        button_layout.addWidget(self.button_games_played)
        button_layout.addWidget(self.button_playtime)
        button_layout.addWidget(self.button_publishing)
        button_layout.addWidget(self.button_developers)
        button_layout.addWidget(self.button_recieved)
    
        self.button_games_played.clicked.connect(self.load_games_played)
        self.button_playtime.clicked.connect(self.load_playtime)
        self.button_publishing.clicked.connect(self.load_publishing)
        self.button_developers.clicked.connect(self.load_developers)
        self.button_recieved.clicked.connect(self.load_recieved)

        main_layout.addLayout(button_layout, 1)
        self.figure = plt.figure(figsize=(12, 8))
        self.canvas = FigureCanvas(self.figure)
        main_layout.addWidget(self.canvas, 4)

        self.load_games_played()

    def clear_canvas(self):
        self.figure.clear()

    def load_games_played(self):
        self.clear_canvas()
        GamesPlayed(self.df, self.figure)
        self.canvas.draw()  # Refresh the canvas to render the new figure

    def load_playtime(self):
        self.clear_canvas()
        Playtime(self.df, self.figure)
        self.canvas.draw()

    def load_publishing(self):
        self.clear_canvas()
        Publishing(self.df, self.figure)
        self.canvas.draw()

    def load_developers(self):
        self.clear_canvas()
        Developers(self.df, self.figure)
        self.canvas.draw()

    def load_recieved(self):
        self.clear_canvas()
        Recieved(self.df, self.figure)
        self.canvas.draw()