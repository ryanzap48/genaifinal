JOBS = {"farmer": "food", "woodcutter": "wood", "merchant": "coins"}

class Agent:
    def __init__(self, name, job, archetype, persona, goal, inventory):
        self.name = name
        self.job = job
        self.archetype = archetype
        self.persona = persona
        self.goal = goal
        self.inventory = inventory

    def __repr__(self):
        return f"Agent({self.name}, {self.job}, {self.archetype}, {self.inventory})"

if __name__ == "__main__":
    ada = Agent("Ada", "farmer", "cooperative", "angry", "strong relationships", {"food": 5, "wood": 3, "coins": 4})
    print(ada)