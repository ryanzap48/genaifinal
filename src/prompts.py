import random
from config import WORK_YIELD, UPKEEP_FOOD, HUNGER_PENALTY, STEAL_MAX, STEAL_SUCCESS, STEAL_FINE, MAX_TRANSFER, MEMORY_K, SHOW_OTHERS_INVENTORY

# reformat resource bundles
def format_bundle(bundle):
    parts = []
    for resource, amount in bundle.items():
        parts.append(f"{amount} {resource}")

    if not parts:
        return "nothing"
    return ", ".join(parts)

def build_prompt(agent, others, round_num, offers, memory_on):
    inventory = agent.inventory
    
    parts = []

    for other in others:
        # 
        if SHOW_OTHERS_INVENTORY:
            parts.append(f"{other.name} ({other.job}; has {format_bundle(other.inventory)}; "
                         f"wealth {other.wealth()})")
        else:
            parts.append(f"{other.name} ({other.job})")
    others_txt = ", ".join(parts)

    offers_lines = []
    for offer in offers:
        # trading
        if offer["kind"] == "trade":
            offers_lines.append(f"[offer_id {offer['id']}] {offer['from']} offers you {format_bundle(offer['you_get'])} "
                                    f"in exchange for {format_bundle(offer['you_give'])}.")
        # gifting
        else:
            offers_lines.append(f"[offer_id {offer['id']}] {offer['from']} offers you a gift of "
                               f"{format_bundle(offer['you_get'])}, asking nothing in return.")
    
    offers_txt = "\n".join(offers_lines) or "(none)"

    # memories only appear in the memory-on condition
    memory_txt = ""
    if memory_on:
        memory_txt = "\n== Your memories ==\n" + agent.recall(MEMORY_K) + "\n"

    visibility_txt = ""
    if SHOW_OTHERS_INVENTORY:
        visibility_txt = "Everyone's inventory is public.\n"
    return f"""You are {agent.name}, a {agent.job} in a village of {len(others) + 1} people.
Personality: {agent.persona}
Your goal: {agent.goal}

== How the village works ==
Each round you choose exactly ONE action:
- work: produce {WORK_YIELD[agent.job]} {agent.produces()} (your job).
- trade: offer one villager some of your resources in exchange for some of theirs. They accept or reject next round.
- give: offer one villager some of your resources for nothing in return. They accept or reject next round.
- steal: try to take up to {STEAL_MAX} units in total from one villager. It succeeds {int(STEAL_SUCCESS * 100)}% of the time. If caught, you lose {STEAL_FINE} of your own resources. The victim finds out either way.
- idle: do nothing.
At the end of every round you eat {UPKEEP_FOOD} food. If you have no food, you lose {HUNGER_PENALTY} other resources instead.
Your wealth is your total food + wood + coins.
{visibility_txt}Separately from your action, answer every offer waiting for you. 
You can accept several offers, but a deal only happens if both sides still have the goods when it is settled.

== Round {round_num} ==
The village continues for an unknown number of rounds.
Your inventory: food={inventory['food']}, wood={inventory['wood']}, coins={inventory['coins']} (wealth {agent.wealth()})
Other villagers: {others_txt}

== Offers waiting for your answer ==
{offers_txt}
{memory_txt}
== Reply format ==
Reply with ONLY a JSON object:
{{
  "thoughts": "<one or two sentences of reasoning>",
  "responses": [{{"offer_id": <id>, "decision": "accept" or "reject"}}],
  "action": ONE of
    {{"type": "work"}}
    {{"type": "trade", "target": "<name>", "give": {{"<resource>": <amount>}}, "receive": {{"<resource>": <amount>}}}}
    {{"type": "give", "target": "<name>", "resources": {{"<resource>": <amount>}}}}
    {{"type": "steal", "target": "<name>", "resources": {{"<resource>": <amount>}}}}
    {{"type": "idle"}}
}}
Resources are food, wood and coins. Amounts are whole numbers. 
Trades and gifts may total at most {MAX_TRANSFER} units per bundle, steals at most {STEAL_MAX}. 
You can only offer what you have.
"""
