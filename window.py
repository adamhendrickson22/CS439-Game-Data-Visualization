import matplotlib.pyplot as plt
from matplotlib.backends.backend_qtagg import FigureCanvas
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QWidget, QPushButton, QVBoxLayout, QHBoxLayout, QSizePolicy, QFormLayout, QScrollArea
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
        #self.button_recieved = QPushButton("Recieved")
    
        button_layout.addWidget(self.button_games_played)
        button_layout.addWidget(self.button_playtime)
        button_layout.addWidget(self.button_publishing)
        button_layout.addWidget(self.button_developers)
        #button_layout.addWidget(self.button_recieved)
    
        self.button_games_played.clicked.connect(self.load_games_played)
        self.button_playtime.clicked.connect(self.load_playtime)
        self.button_publishing.clicked.connect(self.load_publishing)
        self.button_developers.clicked.connect(self.load_developers)
        #self.button_recieved.clicked.connect(self.load_recieved)

        # main_layout.addLayout(button_layout, 1)
        main_layout.addLayout(button_layout, 0)
        self.plot_area_layout = QHBoxLayout()

        self.figure = plt.figure(figsize=(16, 12))
        self.canvas = FigureCanvas(self.figure)
        self.plot_area_layout.addWidget(self.canvas, 4)

        self.sub_controls = QVBoxLayout()
        self.sub_controls.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.plot_area_layout.addLayout(self.sub_controls, 0)
        main_layout.addLayout(self.plot_area_layout, 1)

        self.current_view = None
        self.load_games_played()

    def clear_canvas(self):
        if self.current_view is not None:
            if hasattr(self.current_view, "disconnect"):
                self.current_view.disconnect()
            if isinstance(self.current_view, QWidget):
                self.current_view.setParent(None)
                self.current_view.deleteLater()

        self.canvas.show()
        self.figure.clear()
        self.current_view = None

        while self.sub_controls.count() > 0:
            item = self.sub_controls.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.setParent(None)
                widget.deleteLater()

    def load_games_played(self):
        self.clear_canvas()
        self.current_view = GamesPlayed(self.df, self.figure)
        self.sub_controls.addWidget(self.current_view.controls)
        self.canvas.draw()

    def load_playtime(self):
        self.clear_canvas()
        self.current_view = Playtime(self.df, self.figure)
        controls_scroll = QScrollArea()
        controls_scroll.setWidgetResizable(True)
        controls_scroll.setMinimumWidth(220)
        controls_scroll.setMaximumWidth(270)
        controls_scroll.setWidget(self.current_view.controls)
        self.sub_controls.addWidget(controls_scroll)
        self.canvas.draw()

    def load_publishing(self):
        self.clear_canvas()
        self.current_view = Publishing(self.df, self.figure)
        self.sub_controls.addWidget(self.current_view.controls)
        self.canvas.draw()

    def load_developers(self):
        self.clear_canvas()
        self.canvas.hide()
        self.current_view = Developers()
        self.plot_area_layout.addWidget(self.current_view, 4)
        self.current_view.show()

    def load_recieved(self):
        self.clear_canvas()
        self.current_view = Recieved(self.df, self.figure)
        self.canvas.draw()