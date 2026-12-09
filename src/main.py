from model import FakeModel, GeminiModel, ClaudeModel
from simulation import Simulation

USE_FAKE = False

model = FakeModel(seed=0) if USE_FAKE else ClaudeModel("claude-haiku-5-5")

seed = 0

for ratio in [0, 0.5, 1]:
    for memory_on in [False, True]:
        simulate = Simulation(model=model, n_agents=20, cooperation_ratio=ratio, seed=seed, n_rounds=30, memory_on=memory_on, simulation_number=6)
        simulate.run()
        print(f"Batch {seed + 1} completed\n")

        seed += 1
