import random

JOBS = {"farmer": "food", "woodcutter": "wood", "merchant": "coins"}

PERSONAS = {
    "cooperative": "Warm and trusting. You believe the village is only as strong as its "
                   "weakest member, and you like helping neighbors who are struggling.",
    "competitive": "Shrewd and ambitious. You look out for yourself first and see the other "
                   "villagers as rivals for scarce resources.",
}

GOALS = {
    "cooperative": "Keep yourself fed and help the village as a whole prosper.",
    "competitive": "Become the wealthiest person in the village, by whatever means work.",
}

NAMES = ["Ada", "Bruno", "Chen", "Dalia", "Emeka", "Freya", "Gus", "Hana", "Ivan",
         "Jalen", "Kira", "Luis", "Maya", "Nikos", "Omar", "Priya", "Quinn", "Rosa",
         "Sven", "Tariq", "Uma", "Viktor", "Wen", "Yara"]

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

    def wealth(self):
        return sum(self.inventory.values())

    def produces(self):
        return JOBS[self.job]

if __name__ == "__main__":
    ada = Agent("Ada", "farmer", "cooperative", "angry", "strong relationships", {"food": 5, "wood": 3, "coins": 4})
    print(ada)
    print(ada.wealth(), ada.produces())