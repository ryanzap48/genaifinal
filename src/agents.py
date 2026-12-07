from constants import JOBS

class Agent:
    def __init__(self, name, job, archetype, persona, goal, inventory):
        self.name = name
        self.job = job
        self.archetype = archetype
        self.persona = persona
        self.goal = goal
        self.inventory = inventory
        self.memory = []

    def __repr__(self):
        return f"Agent({self.name}, {self.job}, {self.archetype}, {self.inventory})"

    def wealth(self):
        return sum(self.inventory.values())

    def produces(self):
        return JOBS[self.job]

    def remember(self, round_num, text):
        self.memory.append((round_num, text))

    def recall(self, k):
        recent = self.memory[-k:]
        if not recent:
            return "(You have no memories yet.)"
        lines = []
        for round_num, text in recent:
            lines.append(f"- Round {round_num}: {text}")
        return "\n".join(lines)

if __name__ == "__main__":
    ada = Agent("Ada", "farmer", "cooperative", "angry", "strong relationships", {"food": 5, "wood": 3, "coins": 4})
    print(ada)
    print(ada.wealth(), ada.produces())