WORK_YIELD = {"farmer": 4, "woodcutter": 3, "merchant": 3}
UPKEEP_FOOD = 1  # food each agent eats per round
HUNGER_PENALTY = 2  # other resources lost if they can't eat
STEAL_MAX = 3  # most units one steal can take
STEAL_SUCCESS = 0.5  # chance a steal works
STEAL_FINE = 4  # units a caught thief loses
MAX_TRANSFER = 5  # most units in one trade side or gift
MEMORY_K = 8  # recent memories shown in prompt