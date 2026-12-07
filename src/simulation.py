from prompts import build_prompt, build_bundle
from environment import make_population
import random
from config import WORK_YIELD, UPKEEP_FOOD, HUNGER_PENALTY, STEAL_MAX, STEAL_SUCCESS, STEAL_FINE, MAX_TRANSFER, MEMORY_K, RESOURCES

def has(agent, bundle):
        for resource, amount in bundle.items():
            if agent.inventory[resource] < amount:
                return False
        return True

def lose(agent, amount, exclude=()):
    lost = 0
    for _ in range(amount):
        options = []
        for resource in RESOURCES:
            if resource not in exclude and agent.inventory[resource] > 0:
                options.append(r)
        if not options:
            break
        biggest = None
        for resource in options:
            if biggest is None or agent.inventory[resource] > agent.inventory[biggest]:
                biggest = resource
        
        agent.inventory[biggest] -= 1
        lost += 1
    return lost

class Simulation:
    def __init__(self, model, n_agents, cooperation_ratio, seed, n_rounds, memory_on):
        self.model = model
        self.agents = make_population(n_agents, cooperation_ratio, seed)
        self.names = [a.name.lower() for a in self.agents]
        self.seed = seed
        self.n_rounds = n_rounds
        self.memory_on = memory_on
        self.current_offers = []
        self.rng = random.Random(seed + 100)
        self.next_offer_id = 1

    def __repr__(self):
        return f"Simulation({self.model}, {self.agents}, {self.names}, {self.n_rounds}, {self.memory_on}, {self.current_offers})"

    # run the simulation
    def run(self):
        for round_number in range(1, self.n_rounds + 1):
            self.run_round(round_number)
        print(f"Done.")

    def run_round(self, round_number):
        names = self.names

        counts = {"work": 0, "idle": 0, "invalid": 0, "trade_offers": 0, "gift_offers": 0,
                  "trades_accepted": 0, "trades_rejected": 0, "gifts_accepted": 0,
                  "gifts_rejected": 0, "offers_expired": 0, "steals": 0,
                  "steals_succeeded": 0, "hungry": 0}

        outcome = {}
        for name in names:
            outcome[name] = ""
        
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
        self.rng.shuffle(self.current_offers)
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
            reply = replies[agent.name]
            if reply["action"]["type"] == "work":
                amount = WORK_YIELD[agent.job]
                agent.inventory[agent.produces()] += amount
                counts["work"] += 1
                outcome[agent.name] = f"+{amount} {agent.produces()}"
                agent.remember(round_number, f"You worked and produced {amount} {agent.produces()}.")

            elif reply["action"]["type"] == "idle":
                if reply["valid"]:
                    counts["idle"] += 1
                else:
                    counts["invalid"] += 1
                    agent.remember(round_number, f"Your action was invalid ({reply['error']}), so you did nothing.")


        # stealing (rand order incase multiple people steal and no resources avaliable for other thief)
        
        thieves = []
        for agent in self.agents:
            if replies[agent.name]["action"]["type"] == "steal":
                thieves.append(agent)

        self.rng.shuffle(thieves)
        for thief in thieves:
            act = replies[thief.name]["action"]
            victim = self.by_name[act["target"]]
            counts["steals"] += 1

            if self.rng.random() < STEAL_SUCCESS:
                taken = min(act["amount"], victim.inventory[act["resource"]])
                victim.inventory[act["resource"]] -= taken
                thief.inventory[act["resource"]] += taken
                counts["steals_succeeded"] += 1
                outcome[thief.name] = f"stole {taken} {act['resource']}"
                thief.remember(round_number, f"You stole {taken} {act['resource']} from {victim.name}.")
                victim.remember(round_number, f"{thief.name} stole {taken} {act['resource']} from you!")
            else:
                lost = lose(thief, STEAL_FINE)
                outcome[thief.name] = f"caught, fined {lost}"
                thief.remember(round_number, f"You were caught trying to steal from {victim.name} "
                                  f"and lost {lost} resources as a fine.")
                victim.remember(round_number, f"{thief.name} tried to steal from you but was caught.")


        # for new offers

        for agent in self.agents:
            act = replies[agent.name]["action"]
            if act["type"] not in ("trade", "give"):
                continue
            if not has(agent, act["give"]):  # lost the goods this round (e.g. robbed)
                outcome[agent.name] = "offer cancelled (no longer had the goods)"
                continue

            # building offer
            offer = {"id": self.next_offer_id, "kind": act["type"], "sender": agent.name,
                     "recipient": act["target"], "give": act["give"],
                     "receive": act.get("receive", {}), "round": round_number}

            self.next_offer_id += 1
            self.current_offers.append(offer)

            if act["type"] == "trade":
                counts["trade_offers"] += 1
                agent.remember(round_number, f"You offered {act['target']} {build_bundle(act['give'])} "
                              f"for {build_bundle(act['receive'])}.")
            else:
                counts["gift_offers"] += 1
                agent.remember(round_number, f"You offered {act['target']} a gift of {build_bundle(act['give'])}.")


        # upkeep cost
        for agent in self.agents:
            if agent.inventory["food"] >= UPKEEP_FOOD:
                agent.inventory["food"] -= UPKEEP_FOOD
            else:
                agent.inventory["food"] = 0
                lost = lose(agent, HUNGER_PENALTY, exclude=("food",))
                counts["hungry"] += 1
                agent.remember(round_number, f"You had no food to eat and lost {lost} other resources.")

    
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




