import random

from agents import Agent
from constants import JOBS, PERSONAS, GOALS, NAMES

def make_population(n, cooperation_ratio, seed):
    if n > len(NAMES):
        raise ValueError(f"n can be at most {len(NAMES)}")
    if not 0 <= cooperation_ratio <= 1:
        raise ValueError("cooperation_ratio must be between 0 and 1")

    rng = random.Random(seed)

    # names, jobs, inventory
    names = rng.sample(NAMES, n)

    goods = list(JOBS.values())
    job_list = list(JOBS)

    jobs = []
    for i in range(n):
        jobs.append(job_list[i % len(job_list)])

    inventories = []
    for i in range(n):
        inv = {}
        for good in goods:
            inv[good] = rng.randint(2, 8)
        inventories.append(inv)

    # cooperative vs competitive
    number_cooperative = round(n * cooperation_ratio)

    archetypes = ["cooperative"] * number_cooperative + ["competitive"] * (n - number_cooperative)

    # building agents
    agents = []
    for i in range(n):
        a = archetypes[i]
        agents.append(Agent(names[i], jobs[i], a, PERSONAS[a], GOALS[a], inventories[i]))
    return agents

if __name__ == "__main__":
    for cooperation_ratio in [0, 0.5, 1]:
        agents = make_population(9, cooperation_ratio, seed=7)
        number_cooperative = 0
        for agent in agents:
            if agent.archetype == "cooperative":
                number_cooperative += 1
            print(agent)
        print(number_cooperative)
        print("------")
