"""Write the pilot task file from the cleaned sales table."""
from crebench import data, tasks

if __name__ == "__main__":
    t = tasks.build(data.load_clean())
    tasks.write(t, data.ROOT / "tasks" / "pilot_v0.jsonl")
    print(f"{len(t)} tasks")
