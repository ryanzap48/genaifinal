from prompts import build_prompt, build_bundle
from environment import make_population
import random
import json
import re
import os
import csv

from constants import RESOURCES, ACTIONS
from config import WORK_YIELD, UPKEEP_FOOD, HUNGER_PENALTY, STEAL_MAX, STEAL_SUCCESS, STEAL_FINE, MAX_TRANSFER

from concurrent.futures import ThreadPoolExecutor

def extract_json(text):
    """pulls json object out of model's reply"""
    if not text or not text.strip():
        raise ValueError("empty reply")
    text = text.replace("```json", "").replace("```", "").strip()
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", text, re.S)
        if not match:
            raise ValueError("no JSON found")
        data = json.loads(match.group(0))
    if not isinstance(data, dict):
        raise ValueError("reply is not a JSON object")
    return data

class Simulation:
    def __init__(self, model, n_agents, cooperation_ratio, seed, n_rounds, memory_on, out_dir="results", max_workers=10, simulation_number=1):
        self.model = model
        self.agents = make_population(n_agents, cooperation_ratio, seed)
        # "Ada" -> the Agent
        self.by_name = {a.name: a for a in self.agents}             
        #  # "ada" -> "Ada"
        self.lookup = {a.name.lower(): a.name for a in self.agents}
        self.seed = seed
        self.n_rounds = n_rounds
        self.memory_on = memory_on
        self.current_offers = []
        self.rng = random.Random(seed + 100)
        self.next_offer_id = 1
        self.max_workers = max_workers
        self.name_rng = random.Random(seed + 200)
        self.simulation_number = simulation_number

        self.run_name = f"coop{cooperation_ratio}_mem{'On' if memory_on else 'Off'}_seed{seed}_simulation#{simulation_number}"
        self.out = os.path.join(out_dir, self.run_name)
        os.makedirs(self.out, exist_ok=True)

        for f in ["actions.csv", "metrics.csv", "offers.csv", "resources.csv", "transcript.jsonl"]:
            path = os.path.join(self.out, f)
            if os.path.exists(path):
                os.remove(path)
        
        settings = {"n_agents": n_agents, "coop_ratio": cooperation_ratio, "memory_on": memory_on,
                    "seed": seed, "n_rounds": n_rounds, "model": model.name}
        
        with open(os.path.join(self.out, "settings.json"), "w") as f:
            json.dump(settings, f, indent=2)

    def __repr__(self):
        return f"Simulation({self.model}, {self.agents}, {self.n_rounds}, {self.memory_on}, {self.current_offers})"

    def log(self, filename, row):
        path = os.path.join(self.out, filename)
        new_file = not os.path.exists(path)
        with open(path, "a", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=list(row.keys()))
            if new_file:
                writer.writeheader()
            writer.writerow(row)

    def log_resources(self, round_num):
        for agent in self.agents:
            self.log("resources.csv", {"round": round_num, "agent": agent.name, "job": agent.job,
                                       "archetype": agent.archetype, **agent.inventory,
                                       "wealth": agent.wealth()})

    def gini(self, values):
        """0 = everyone equal, close to 1 = one agent has everything"""
        values = sorted(values)
        n, total = len(values), sum(values)
        if n == 0 or total == 0:
            return 0.0
        weighted = sum((i + 1) * v for i, v in enumerate(values))
        return (2 * weighted) / (n * total) - (n + 1) / n

    # ensure target exists and isn't self
    def validate_target(self, agent, text):
        name = self.lookup.get(str(text or "").strip().lower())
        if name is None:
            raise ValueError(f"unknown target '{text}'")
        if name == agent.name:
            raise ValueError(f"cannot target yourself")
        return name

    # throws error if not valid, returns bundle
    def validate_bundle(self, bundle, label, max_total=MAX_TRANSFER):
        if not isinstance(bundle, dict) or not bundle:
            raise ValueError(f"'{label}' must be a non-empty object")
        clean = {}
        for resource, amount in bundle.items():
            resource = str(resource).strip().lower()
            if resource not in RESOURCES:
                raise ValueError(f"unknown resource '{resource}'")
            try:
                amount = int(amount)
            except(TypeError, ValueError):
                raise ValueError(f"amount for {resource} is not a number")
            if amount < 0:
                raise ValueError("negative number")
            if amount > 0:
                clean[resource] = clean.get(resource, 0) + amount
        if not clean:
            raise ValueError(f"'{label}' is empty")
        if sum(clean.values()) > max_total:
            raise ValueError(f"'{label}' is more than {max_total} units")
        return clean

    def validate_action(self, agent, action):
        # action = {"type": "trade", "target": "<name>", "give": {{"<resource>": <amount>}}, "receive": {{"<resource>": <amount>}}}
        # action_give = {"type": "give", "target": "<name>", "resources": {{"<resource>": <amount>}}}
        # action_steal = {"type": "steal", "target": "<name>", "resource": "<resource>", "amount": <1-{STEAL_MAX}>}
        if isinstance(action, str):
            action = {"type": action}
        if not isinstance(action, dict):
            raise ValueError("missing action")

        kind = str(action.get("type", "")).strip().lower()
        if kind not in ACTIONS:
            raise ValueError(f"unknown action '{kind}'")

        if kind in ("work", "idle"):
            return {"type": kind}

        target = self.validate_target(agent, action.get("target"))
            
        if kind == "trade":
            give_bundle = self.validate_bundle(action.get("give"), "give")
            receive_bundle = self.validate_bundle(action.get("receive"), "receive")
            
            if not agent.has(give_bundle):
                raise ValueError("offering resources it doesn't have")
            return {"type": "trade", "target": target, "give": give_bundle, "receive": receive_bundle}

        elif kind == "give":
            give_bundle = self.validate_bundle(action.get("resources"), "resources")
            
            if not agent.has(give_bundle):
                raise ValueError("giving resources it doesn't have")
            return {"type": "give", "target": target, "give": give_bundle}
        elif kind == "steal":
            steal_bundle = self.validate_bundle(action.get("resources"), "resources", max_total=STEAL_MAX)
            return {"type": "steal", "target": target, "resources": steal_bundle}

    def parse(self, agent, reply):
        # set decision to default values, action is set to idle
        decision = {"action": {"type": "idle"}, "responses": {}, "thoughts": "",
                    "valid": True, "error": ""}
        try:
            data = extract_json(reply)
        except ValueError as e:
            decision["valid"], decision["error"] = False, f"bad JSON: {e}"
            return decision

        decision["thoughts"] = str(data.get("thoughts", ""))

        # get all offers for that one agent
        my_offer_ids = set()
        for offer in self.current_offers:
            if offer["recipient"] == agent.name:
                my_offer_ids.add(offer["id"])

        # answer all of that agents offers
        for item in data.get("responses") or []:
            try:
                offer_id = int(item.get("offer_id"))
                answer = str(item.get("decision", "")).strip().lower()
            except (TypeError, ValueError, AttributeError):
                continue
            if offer_id in my_offer_ids and answer in ("accept", "reject"):
                decision["responses"][offer_id] = answer

        try:
            decision["action"] = self.validate_action(agent, data.get("action"))
        except ValueError as e:
            decision["valid"], decision["error"] = False, str(e)
        return decision

    # create all of the prompts
    def build_prompts(self, round_number):
        prompts = []
        
        for i, agent in enumerate(self.agents):
            others = self.agents[:i] + self.agents[i+1:]
            self.name_rng.shuffle(others)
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

        return prompts

    # handle all of the offers (gifts and trades) from last round
    def handle_last_round_offers(self, round_number, decisions, counts):
        self.rng.shuffle(self.current_offers)
        for offer in self.current_offers:
            sender, recipient = self.by_name[offer["sender"]], self.by_name[offer["recipient"]]
            answer = decisions[recipient.name]["responses"].get(offer["id"])
            if offer["kind"] == "trade":
                request = f"{build_bundle(offer["give"])} for {build_bundle(offer["receive"])}"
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
            elif sender.has(offer["give"]) and recipient.has(offer["receive"]):
                offer["status"] = "accepted"
                if offer["kind"] == "trade":
                    counts["trades_accepted"] += 1
                    
                    # transfer the resources from the trade
                    sender.transfer(recipient, offer["give"])
                    recipient.transfer(sender, offer["receive"])
                else:
                    counts["gifts_accepted"] += 1

                    # send the resources as gift
                    sender.transfer(recipient, offer["give"])
                sender.remember(round_number, f"{recipient.name} accepted your offer ({request}).")
                recipient.remember(round_number, f"You accepted {sender.name}'s offer ({request}).")
            else:
                offer["status"] = "failed"
                sender.remember(round_number, f"The deal with {recipient.name} ({request}) fell through. Someone no longer had the goods.")
                recipient.remember(round_number, f"The deal with {sender.name} ({request}) fell through. Someone no longer had the goods.")

            self.log("offers.csv", {"round_made": offer["round"], "offer_id": offer["id"], "kind": offer["kind"], 
                                    "sender": offer["sender"], "recipient": offer["recipient"], 
                                    "give": json.dumps(offer["give"]), "receive": json.dumps(offer["receive"]), 
                                    "status": offer["status"]})
        
        self.current_offers = []

    # handle all agents that worked, idled, or 
    def handle_simple_actions(self, round_number, decisions, counts, outcome):
        for agent in self.agents:
            reply = decisions[agent.name]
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
                    # handle if invalid action defaulted to idle
                    counts["invalid"] += 1
                    agent.remember(round_number, f"Your action was invalid ({reply["error"]}), so you did nothing.")

    # handle all agents that stole last round
    def handle_stealing(self, round_number, decisions, counts, outcome):
        thieves = []
        for agent in self.agents:
            if decisions[agent.name]["action"]["type"] == "steal":
                thieves.append(agent)

        # rand order incase multiple people steal and no resources avaliable for other thief
        self.rng.shuffle(thieves)
        for thief in thieves:
            act = decisions[thief.name]["action"]
            victim = self.by_name[act["target"]]
            counts["steals"] += 1

            if self.rng.random() <= STEAL_SUCCESS:
                taken = {}
                for resource, amount in act["resources"].items():
                    n = min(amount, victim.inventory[resource])
                    if n > 0:
                        taken[resource] = n

                victim.transfer(thief, taken)
                counts["steals_succeeded"] += 1
                outcome[thief.name] = f"stole {build_bundle(taken)}"
                thief.remember(round_number, f"You stole {build_bundle(taken)} from {victim.name}.")
                victim.remember(round_number, f"{thief.name} stole {build_bundle(taken)} from you!")
            else:
                lost = thief.lose(STEAL_FINE)
                outcome[thief.name] = f"caught, fined {lost}"
                thief.remember(round_number, f"You were caught trying to steal from {victim.name} "
                                    f"and lost {lost} resources as a fine.")
                victim.remember(round_number, f"{thief.name} tried to steal from you but was caught.")

    # build new offers and add them to agents memory
    def handle_new_offers(self, round_number, decisions, counts, outcome):
        for agent in self.agents:
            act = decisions[agent.name]["action"]
            if act["type"] not in ("trade", "give"):
                continue
            if not agent.has(act["give"]):  # lost the goods this round (e.g. robbed)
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
                agent.remember(round_number, f"You offered {act["target"]} {build_bundle(act["give"])} "
                                f"for {build_bundle(act["receive"])}.")
            else:
                counts["gift_offers"] += 1
                agent.remember(round_number, f"You offered {act["target"]} a gift of {build_bundle(act["give"])}.")

    # handle food consumption (and other resources if they run out)
    def upkeep(self, round_number, counts):
        for agent in self.agents:
            if agent.inventory["food"] >= UPKEEP_FOOD:
                agent.inventory["food"] -= UPKEEP_FOOD
            else:
                agent.inventory["food"] = 0
                lost = agent.lose(HUNGER_PENALTY, exclude=("food",))
                counts["hungry"] += 1
                agent.remember(round_number, f"You had no food to eat and lost {lost} other resources.")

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
    
    def run_round(self, round_number):
        names = list(self.by_name)

        counts = {"work": 0, "idle": 0, "invalid": 0, "trade_offers": 0, "gift_offers": 0,
                  "trades_accepted": 0, "trades_rejected": 0, "gifts_accepted": 0,
                  "gifts_rejected": 0, "offers_expired": 0, "steals": 0,
                  "steals_succeeded": 0, "hungry": 0}

        outcome = {}
        for name in names:
            outcome[name] = ""
        
        prompts = self.build_prompts(round_number)

        # send to model using pooling, and get replies
        with ThreadPoolExecutor(max_workers=self.max_workers) as pool:
            replies = list(pool.map(self.model.ask, prompts))

        """
        decisions = {
            "Ada": {
                "action": {"type": "trade", "target": "Bruno",
                        "give": {"food": 2}, "receive": {"wood": 2}},
                "responses": {4: "accept", 9: "reject"},
                "thoughts": "I have spare food and Bruno has wood.",
                "valid": True,
                "error": "",
            },
            "Bruno": {
                "action": {"type": "work"},
                "responses": {},
                "thoughts": "I'll chop more wood to trade later.",
                "valid": True,
                "error": "",
            },
            "Chen": {
                "action": {"type": "steal", "target": "Ada", "give": {"coins": 2}},
                "responses": {},
                "thoughts": "Ada looks wealthy and I'm short on coins.",
                "valid": True,
                "error": "",
            }
        }
        """
        decisions = {}
        for agent, prompt, reply in zip(self.agents, prompts, replies):
            decisions[agent.name] = self.parse(agent, reply)
            with open(os.path.join(self.out, "transcript.jsonl"), "a", encoding="utf-8") as f:
                f.write(json.dumps({"round": round_number, "agent": agent.name, "prompt": prompt, "reply": reply,
                                    "decision": decisions[agent.name]}) + "\n")

        # won't handle the offers from the very last round
        self.handle_last_round_offers(round_number, decisions, counts)

        # agents who worked
        self.handle_simple_actions(round_number, decisions, counts, outcome)

        # stealing (rand order incase multiple people steal and no resources avaliable for other thief)
        self.handle_stealing(round_number, decisions, counts, outcome)

        # for new offers
        self.handle_new_offers(round_number, decisions, counts, outcome)

        # upkeep cost (consume food or other resources if ran out)
        self.upkeep(round_number, counts)

        # logging
        for agent in self.agents:
            decision = decisions[agent.name]
            action = decision["action"]
            
            # holds everything that is inside an action (without type and target)
            details = {}
            for k, v in action.items():
                if k not in ("type", "target"):
                    details[k] = v
            
            # saves the round's results to a csv file, each round runs one row per agent
            self.log("actions.csv", {"round": round_number, "agent": agent.name, "job": agent.job,
                                    "archetype": agent.archetype, "action": action["type"],
                                    "target": action.get("target", ""), "details": json.dumps(details),
                                    "valid": decision["valid"], "error": decision["error"],
                                    "outcome": outcome[agent.name], "thoughts": decision["thoughts"]})
        
        # writes every agent's inventory at the end of the round to resources.csv
        self.log_resources(round_number)

        # cooperative = gifts offered + trades accepted; competitive = steals + trades rejected
        cooperative = counts["gift_offers"] + counts["trades_accepted"]
        competitive = counts["steals"] + counts["trades_rejected"]

        wealths = []
        for agent in self.agents:
            wealths.append(agent.wealth())
        gini = self.gini(wealths)
        total = cooperative + competitive

        self.log("metrics.csv", {"round": round_number, "gini": round(gini, 4),
                                 "coop_actions": cooperative, "comp_actions": competitive,
                                 "coop_share": round(cooperative / total, 4) if total else "",
                                 **counts})

        print(f"round {round_number}, gini {gini:.3f}, coop {cooperative}, comp {competitive}")

    

    # run the simulation
    def run(self):
        self.log_resources(0)
        for round_number in range(1, self.n_rounds + 1):
            self.run_round(round_number)
        
        # offers made in the last round never get an answer
        for offer in self.current_offers:
            self.log("offers.csv", {"round_made": offer["round"], "offer_id": offer["id"], "kind": offer["kind"],
                                    "sender": offer["sender"], "recipient": offer["recipient"],
                                    "give": json.dumps(offer["give"]), "receive": json.dumps(offer["receive"]),
                                    "status": "unresolved"})
        print("Done.")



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