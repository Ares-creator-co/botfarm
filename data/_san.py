import sys
sys.path.insert(0, r"C:\botfarm")
from llm import sanitize

tests = [
    "Write a comment about petrol prices (balanced, uncertain). You are replying in a Reddit thread. Honestly mate no idea where fuel is going next year tbh.",
    "Length: 40-140 characters. decent stuff tbh",
    '"oh aye the gem books, i remember those"',
    "i agree completely agree completely agree completely agree completely with this take here",
]
for t in tests:
    print(repr(sanitize(t)))
