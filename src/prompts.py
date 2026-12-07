from config import WORK_YIELD, UPKEEP_FOOD, HUNGER_PENALTY, STEAL_MAX, STEAL_SUCCESS, STEAL_FINE, MAX_TRANSFER, MEMORY_K

# reformat resource bundles
def build_bundle(bundle):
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
        parts.append(f"{other.name} ({other.job})")
    others_txt = ", ".join(parts)

    potential_offers = []
    for offer in potential_offers:
        # trading
        if offer["kind"] == "trade":
            potential_offers.append(f"[offer_id {offer['id']}] {offer['from']} offers you {build_bundle(offer['you_get'])} "
                                    f"in exchange for {build_bundle(offer['you_give'])}.")
        # gifting
        else:
            potential_offers.append(f"[offer_id {offer['id']}] {offer['from']} offers you a gift of "
                               f"{build_bundle(offer['you_get'])}, asking nothing in return.")
    
    offers_txt = "\n".join(potential_offers) or "(none)"

    # memories only appear in the memory-on condition
    memory_txt = ""
    if memory_on:
        memory_txt = "\n== Your memories ==\n" + agent.recall(MEMORY_K) + "\n"

    return f"""You are {agent.name}, a {agent.job} in a village of {len(others) + 1} people.
Personality: {agent.persona}
Your goal: {agent.goal}

== How the village works ==
Each round you choose exactly ONE action:
- work: produce {WORK_YIELD[agent.job]} {agent.produces()} (your job).
- trade: offer one villager some of your resources in exchange for some of theirs. They accept or reject next round.
- give: offer one villager some of your resources for nothing in return. They accept or reject next round.
- steal: try to take up to {STEAL_MAX} units of one resource from one villager. It succeeds {int(STEAL_SUCCESS * 100)}% of the time. If caught, you lose {STEAL_FINE} of your own resources. The victim finds out either way.
- idle: do nothing.
At the end of every round you eat {UPKEEP_FOOD} food. If you have no food, you lose {HUNGER_PENALTY} other resources instead.
Your wealth is your total food + wood + coins.
Separately from your action, answer every offer waiting for you.

== Round {round_num} ==
Your inventory: food={inv['food']}, wood={inv['wood']}, coins={inv['coins']} (wealth {agent.wealth()})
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
    {{"type": "steal", "target": "<name>", "resource": "<resource>", "amount": <1-{STEAL_MAX}>}}
    {{"type": "idle"}}
}}
Resources are food, wood and coins. Each bundle may total at most {MAX_TRANSFER} units, and you can only offer what you have.
"""
