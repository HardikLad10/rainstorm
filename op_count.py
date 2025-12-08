import sys

# Stateful operator
# RainStorm creates a new instance of the Operator class or module scope?
# The `process` function is called.
# To keep state, we can use a module-level variable IF the process is persistent.
# In RainStorm, TaskManager loads operator module ONCE and calls process().
# So module-level dictionary works.

counts = {}

def process(key, value, args):
    # key is grouping key from Stage 1
    global counts
    
    if key not in counts:
        counts[key] = 0
    
    counts[key] += 1
    
    # Output: (Key, Count)
    return [(key, str(counts[key]))]
