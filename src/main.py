from model import FakeModel, GeminiModel
from simulation import Simulation

USE_FAKE = False

model = FakeModel(seed=0) if USE_FAKE else GeminiModel("gemini-3.5-flash-lite")

for seed in [0, 1]:
    for ratio in [0, 0.5, 1]:
        for memory_on in [False, True]:
            simulate = Simulation(model=model, n_agents=14, cooperation_ratio=ratio, seed=seed, n_rounds=30, memory_on=memory_on)
            simulate.run()
