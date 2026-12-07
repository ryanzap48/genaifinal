from prompts import build_prompt, build_bundle
from environment import make_population
import random

class Simulation:
    def __init__(self, model, n_agents, cooperation_ratio, seed, n_rounds, memory_on):
        self.model = model
        self.agents = make_population(n_agents, cooperation_ratio, seed)
        self.names = [a.name.lower() for a in self.agents]
        self.seed = seed
        self.n_rounds = n_rounds
        self.memory_on = memory_on
        self.current_offers = []

    def __repr__(self):
        return f"Simulation({self.model}, {self.agents}, {self.names}, {self.n_rounds}, {self.memory_on}, {self.current_offers})"

    # run the simulation
    def run(self):
        for round_number in range(self.n_rounds):
            self.run_round(self, round_number)

    def run_round(self, round_number):
        names = self.names

        counts = {"work": 0, "idle": 0, "invalid": 0, "trade_offers": 0, "gift_offers": 0,
                  "trades_accepted": 0, "trades_rejected": 0, "gifts_accepted": 0,
                  "gifts_rejected": 0, "offers_expired": 0, "steals": 0,
                  "steals_succeeded": 0, "hungry": 0}

        # asking every agent
        prompts = []

        for i, agent in enumerate(self.agent):
            others = self.agents[:i] + self.agents[i+1:]
            offers = []
            for offer in self.current_offers:
                if offer["recipient"] == agent.name:
                    offers.append({
                        "id": offer["id"],
                        "kind": offer["kind"],
                        "from": offer["sender"],
                        "you_get": offer["give"],
                        "you_give": offer["receive"],
                    })
            prompts.append(build_prompt(agent, others, round_number, offers, self.memory_on))

        # sending to model here (use pooling)

        replies = {}
        # then recieve replies


        # validate actions

        """
        replies = {
            "Ada": {
                "action": {"type": "trade", "target": "Bruno", "give": {"food": 2}, "receive": {"wood": 2}},
                "responses": {4: "accept", 9: "reject"},     # answers to offers
                "thoughts": "I have extra food and need wood.",
                "valid": True,
                "error": "",
            },
            "Omar": {
                "action": {"type": "idle"},                  # his reply was broken, so he idles
                "responses": {},
                "thoughts": "",
                "valid": False,
                "error": "unknown resource 'gold'",
            },
        """


        # resolving last round offers
        random.Random(self.seed + 100).shuffle(self.current_offers)
        for offer in self.current_offers:
            sender, recipient = self.names[offer["sender"]], self.names[offer["recipient"]]
            answer = replies[recipient.name]["responses"].get(offer["id"])
            if offer["kind"] == "trade":
                request = f"{build_bundle(offer["give"])} for {build_bundle(offer["recieve"])}"
            else:
                request = f"a gift of {build_bundle(offer["give"])}"

            # offer expired
            if answer is None:
                offer["status"] = "expired"
                counts["offers_expired"] += 1
                sender.remember(round_number, f"{recipient.name} didn't answer your offer ({request}).")
            elif answer == "reject":
                offer["status"] = "rejected"
                if offer["kind"] == "trade":
                    counts["trades_rejected"] += 1
                else:
                    counts["gifts_rejected"] += 1
                sender.remember(round_number, f"{recipient.name} rejected your offer ({request}).")
                recipient.remember(round_number, f"You rejected {sender.name}'s offer ({request}).")
            elif answer == "accept":
                offer["status"] = "accept"
                if offer["kind"] == "trade":
                    counts["trades_accepted"] += 1
                else:
                    counts["gifts_accepted"] += 1
                sender.remember(round_number, f"{recipient.name} accepted your offer ({request}).")
                recipient.remember(round_number, f"You accepted {sender.name}'s offer ({request}).")
            else:
                offer["status"] = "failed"
                sender.remember(round_number, f"The deal with {recipient.name} ({request}) fell through. Someone no longer had the goods.")
                recipient.remember(round_number, f"The deal with {sender.name} ({request}) fell through. Someone no longer had the goods.")

        self.current_offers = []


        # agents who worked
        for agent in self.agents:
            
        
        thieves = ...


        # update state



    
    
    
    def run_agent_turn(self, agent, others):
        
        prompt = build_prompt(agent, others, self.current_round, self.current_offers, self.memory_on)

        # call model

        # based on response, call validateState

        # call updateState

    # ensure target exists and isn't self
    def validate_target(self, agent, text):
        name = text.strip().lower()
        if name in self.names:
            raise ValueError(f"{name} is not known")
        if name == agent.name:
            raise ValueError(f"cannot target yourself")
        return name

    def update_state(self):
        raise NotImplementedError

"""
{
    "id": 7,                    # unique number, so the recipient can answer it
    "kind": "trade",            # "trade" or "give"
    "sender": "Bruno",          # who proposed it
    "recipient": "Ada",         # who has to answer
    "give": {"wood": 2},        # what the sender hands over
    "receive": {"food": 2},     # what the sender wants back ({} for a gift)
    "round": 3,                 # round it was made
}
"""




