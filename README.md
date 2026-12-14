# CS439-Game-Data-Visualization

## Overview
This is a visualization of the Steam Games Dataset at https://huggingface.co/datasets/FronkonGames/steam-games-dataset and a snapshot of the OpenJobs dataset at https://github.com/outscal/OpenJobs/tree/main/.

It addresses 4 questions:
- What games are being played?
- For how long are games being played? 
- Who is publishing games? 
- What opportunities are out there within the industry?

We hope it can be helpful for aspiring game developers and students looking to break into the game development industry.

## Usage
Many external dependencies are bundled in and loaded with the software – you'll need python installed on your system in order to run it though. 

First, clone this repository: 

```git clone https://github.com/adamhendrickson22/CS439-Game-Data-Visualization```

Next, create and activate a virtual environment: 

```python –m venv venv```

```source venv/bin/activate # mac/linux -> for windows, venv\Scripts\activate```

After initializing the environment, install requirements: 

```pip install –r requirements.txt```

And finally run the project: 

```python main.py```

This will load the datasets mentioned above as you view the different tabs. 

## Future Work
Job Opportunities for the visualization do not update - and so the snapshot is fixed to December 5th so the visualization will become out of data without maintanence.
