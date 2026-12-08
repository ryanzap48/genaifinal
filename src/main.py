from model import FakeModel, GeminiModel
from simulation import Simulation

USE_FAKE = True

model = FakeModel(seed=0) if USE_FAKE else GeminiModel("gemini-3.5-flash-lite")

simulate = Simulation(n_agents=6, cooperation_ratio=0.5, memory_on=False, seed=0, n_rounds=5, model=model)

simulate.run()
