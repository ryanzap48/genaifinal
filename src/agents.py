from constants import JOBS, RESOURCES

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

    def has(self, bundle):
        for resource, amount in bundle.items():
            if self.inventory[resource] < amount:
                return False
        return True

    # find resource they have the most of and deduct from that
    def lose(self, amount, exclude=()):
        lost = 0
        for _ in range(amount):
            options = []
            for resource in RESOURCES:
                if resource not in exclude and self.inventory[resource] > 0:
                    options.append(resource)
            if not options:
                break
            biggest = None
            for resource in options:
                if biggest is None or self.inventory[resource] > self.inventory[biggest]:
                    biggest = resource
            
            self.inventory[biggest] -= 1
            lost += 1
        return lost

    def transfer(self, recipient, bundle):
        for resource, amount in bundle.items():
            self.inventory[resource] -= amount
            recipient.inventory[resource] += amount

    def wealth(self):
        return sum(self.inventory.values())

    def produces(self):
        return JOBS[self.job]

    def remember(self, round_num, text):
        self.memory.append((round_num, text))

    def recall(self, k):
        if k <= 0:
            return "(You have no memories yet.)"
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